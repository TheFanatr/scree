"""Browser connect form + live diagnostics dashboard — stdlib only.

A small local web server that is the iss control surface:

1. serves the connect form (native text selection / copy-paste in the browser);
2. on submit, launches the iss session with a ``--control-socket`` and keeps
   running;
3. turns the tab into a live dashboard — structured stat panels (stream /
   network / loss / queues / per-tile), fed by iss's ``ControlServer`` snapshot
   stream, plus a selectable log — all streamed to the browser over SSE.

The video opens separately (a native window for ``--frontend desktop``, or
iss's own browser tab for ``--frontend browser``). Zero extra dependencies.
"""
from __future__ import annotations

import http.server
import json
import os
import queue
import re
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from collections import deque
from urllib.parse import parse_qs

try:
    from isharescreen.tui.storage import load_last
except Exception:  # pragma: no cover
    load_last = None  # type: ignore[assignment]

# ── shared state, streamed to any connected dashboard tab ──────────────
_LOG: "deque[str]" = deque(maxlen=1000)
_LATEST: dict = {}          # most recent snapshot (for tabs opened mid-session)
_HELLO: dict = {}           # static session header
_STATE = {"host": "", "frontend": "", "status": "idle", "pid": 0}
_LOCK = threading.Lock()
_SUBSCRIBERS: "list[_DiagnosticSubscriber]" = []
_SUBSCRIBERS_LOCK = threading.Lock()
_PROC = None                # current iss subprocess (Reconnect / new replaces it)
_CTRL_SOCK = None           # connected control socket, for sending commands (fir)
_LAST: dict = {}            # last form values, for Reconnect
_LAUNCH_N = 0               # per-launch counter → unique control-socket path
_BRIDGE_PORT = 0            # each GUI child binds its own loopback bridge pair
_VIDEO_URL = None           # browser-frontend video page URL → the Open-video button
_GUI_PORT = 0               # this server's port, for the iss → GUI choice callback
_CHOICE_EVENT = threading.Event()   # set when the user answers the session modal
_CHOICE_RESULT = "share"            # "alt" | "share" — the user's last answer


class _DiagnosticSubscriber:
    """Bounded live presentation only; never delay the session producer."""
    MAX_EVENTS = 512
    MAX_BYTES = 1024 * 1024
    TELEMETRY = frozenset(("log", "snapshot", "event"))

    def __init__(self):
        self.cv = threading.Condition()
        self.items = deque()
        self.bytes = 0
        self.omitted = 0

    def _drop(self, i):
        _, _, cost = self.items[i]
        del self.items[i]
        self.bytes -= cost
        self.omitted = min(2**31 - 1, self.omitted + 1)

    def offer(self, kind, payload):
        # Account for encoded transport bytes, not just event count.
        cost = len(json.dumps(payload, ensure_ascii=True).encode("ascii")) + 64
        with self.cv:
            if cost > self.MAX_BYTES:
                self.omitted = min(2**31 - 1, self.omitted + 1)
                self.cv.notify()
                return
            while len(self.items) >= self.MAX_EVENTS or self.bytes + cost > self.MAX_BYTES:
                victim = next((i for i, item in enumerate(self.items)
                               if item[0] in self.TELEMETRY), None)
                # Retain pending session choice and status events ahead of telemetry.
                if victim is None and kind not in self.TELEMETRY:
                    victim = next((i for i, item in enumerate(self.items)
                                   if item[0] == kind), None)
                if victim is None:
                    self.omitted = min(2**31 - 1, self.omitted + 1)
                    self.cv.notify()
                    return
                self._drop(victim)
            self.items.append((kind, payload, cost))
            self.bytes += cost
            self.cv.notify()

    def get(self, timeout=10):
        with self.cv:
            if not self.cv.wait_for(lambda: self.omitted or self.items, timeout):
                return None
            if self.omitted:
                count, self.omitted = self.omitted, 0
                return ("diagnostics_gap", {"omitted": count})
            kind, payload, cost = self.items.popleft()
            self.bytes -= cost
            return kind, payload


def _emit(kind: str, payload) -> None:
    if kind == "log":
        # This is the live projection; disk diagnostics are not modified.
        if len(payload) > 4096:
            payload = payload[:4060] + " … [display clipped]"
        with _LOCK:
            _LOG.append(payload)
    elif kind == "snapshot":
        with _LOCK:
            _LATEST.clear(); _LATEST.update(payload)
    elif kind == "hello":
        with _LOCK:
            _HELLO.clear(); _HELLO.update(payload)
    with _SUBSCRIBERS_LOCK:
        subscribers = tuple(_SUBSCRIBERS)
    for q in subscribers:
        q.offer(kind, payload)


def _control_reader(sock_path: str, proc, run_dir) -> None:
    """Connect to iss's control socket, relay its newline-delimited JSON
    (hello / snapshot / event) to the dashboard, and keep the socket open so
    the dashboard can send commands (force-IDR). Retries until iss binds."""
    global _CTRL_SOCK
    s = None
    for _ in range(120):  # ~60s of 0.5s retries while iss handshakes
        try:
            if sys.platform == "win32":
                # On Windows iss's ControlServer binds AF_INET on 127.0.0.1 and
                # writes the chosen port to a "<path>.port" sidecar (control.py).
                with open(sock_path + ".port") as pf:
                    port = int(pf.read().strip())
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                s.connect(("127.0.0.1", port))
            else:
                s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                s.connect(sock_path)
            break
        except (OSError, ValueError):
            try:
                if s is not None:
                    s.close()
            except Exception:
                pass
            s = None
            time.sleep(0.5)
    if s is None:
        _emit("log", "[gui] could not reach iss control socket for stats")
        return
    if _PROC is not proc:
        s.close()
        return
    _CTRL_SOCK = s
    buf = b""
    try:
        while True:
            chunk = s.recv(16384)
            if not chunk:
                break
            if _PROC is not proc:
                break
            buf += chunk
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                if not line.strip():
                    continue
                try:
                    msg = json.loads(line)
                except Exception:
                    continue
                t = msg.get("type")
                if t == "snapshot":
                    stats = msg.get("data", {})
                    if isinstance(stats.get("matrix_policy"), dict):
                        stats["matrix_local_seen"] = time.monotonic()
                    _emit("snapshot", stats)
                    _consider_video_retry(proc, stats)
                elif t == "hello":
                    hello = msg.get("session", {})
                    if _PROC is proc:
                        _emit("hello", hello)
                        _negotiated_receipt(run_dir, hello)
                elif t == "event":
                    _emit("event", {k: v for k, v in msg.items() if k != "type"})
    except OSError:
        pass
    finally:
        if _CTRL_SOCK is s:
            _CTRL_SOCK = None
        try:
            s.close()
        except Exception:
            pass


def _send_command(cmd: dict) -> bool:
    """Send a JSON control command (e.g. force-IDR) to the running session."""
    s = _CTRL_SOCK
    if s is None:
        _emit("log", "[gui] no control connection — is a session running?")
        return False
    try:
        s.sendall((json.dumps(cmd) + "\n").encode())
        _emit("log", f"[gui] sent: {cmd.get('action')}")
        return True
    except OSError as e:
        _emit("log", f"[gui] command failed: {e}")
        return False


def _set_session_choice(choice: str) -> None:
    """Record the user's share/alt answer and wake the blocked /session-choice
    request — which is what iss is parked on over HTTP."""
    global _CHOICE_RESULT
    _CHOICE_RESULT = "alt" if choice == "alt" else "share"
    _CHOICE_EVENT.set()


def _native_view_notice(event: str, generation: int, url: str = "-") -> None:
    # This line is produced by the exact dashboard child, never by HTML.
    # The native parent scopes it to that child plus a monotonic launch.
    if os.environ.get("ISS_NATIVE_WORKSPACE") == "1" and generation > 0:
        print(f"iShareScreen native-viewer 1 {generation} {event} {url}", flush=True)


def _kill_current() -> None:
    """Terminate the current session, if any (Reconnect / new connection).

    Waits for the child to actually exit so its bridge port (and control
    socket) is released before a relaunch — otherwise a fresh launch races
    the old process and fails to bind with 'address already in use'. Escalates
    to SIGKILL if it doesn't stop promptly (a WebTransport bridge whose viewer
    never connected — e.g. a failed Safari attempt — otherwise lingers)."""
    global _PROC, _VIDEO_URL
    with _LOCK:
        _VIDEO_URL = None
        p, _PROC = _PROC, None
        if p is not None:
            _native_view_notice("clear", _LAUNCH_N)
    if p is not None and p.poll() is None:
        try:
            p.terminate()
            p.wait(timeout=3)
        except Exception:
            try:
                p.kill()
                p.wait(timeout=2)
            except Exception:
                pass


def _owned_video_url(proc, line: str, nonce=None):
    """Only an exact current child may announce its generated loopback URL."""
    global _VIDEO_URL
    url = r"(http://127\.0\.0\.1:([1-9][0-9]{0,4})/)"
    if nonce is not None:
        match = re.fullmatch("iShareScreen owned-bridge " + re.escape(nonce) + " " + url, line)
    else:
        match = re.search(r"open this URL in Chrome/Edge/Firefox: " + url + r"\Z", line)
    if match is None or int(match[2]) > 65535:
        return False
    with _LOCK:
        if _PROC is not proc:
            return False
        if _VIDEO_URL is not None:
            return False
        _VIDEO_URL = match[1]
        _emit("video_url", {"url": _VIDEO_URL})
        _native_view_notice("ready", _LAUNCH_N, _VIDEO_URL)
        return True

def _owned_hosted_surface(proc, line: str, nonce: str, token: str, generation: int) -> bool:
    # Ready only from the current owned producer's exact nonce/token/generation
    # and only once. Renderer will emit this after an actual GPU present.
    if line != f"iShareScreen hosted-surface 1 {generation} {nonce} {token} ready":
        return False
    with _LOCK:
        if _PROC is not proc or _LAUNCH_N != generation or getattr(proc, "_iss_hosted_ready", False):
            return False
        proc._iss_hosted_ready = True
        _native_view_notice("hosted-ready", generation, token)
        return True

def _owned_hosted_input(proc, line: str, nonce: str, token: str, generation: int) -> bool:
    prefix=f"iShareScreen hosted-input 1 {generation} {nonce} {token} "
    if not line.startswith(prefix):return False
    pid_str=line[len(prefix):]
    if not re.fullmatch(r"[1-9][0-9]{0,9}",pid_str) or int(pid_str)>2**32-1:return False
    with _LOCK:
        if _PROC is not proc or _LAUNCH_N!=generation or not getattr(proc,"_iss_hosted_ready",False) or getattr(proc,"_iss_hosted_input",False):
            return False
        proc._iss_hosted_input=True
        # Native parent separately verifies actual process lineage, executable
        # and client PID. No local input authority from the notice alone.
        if os.environ.get("ISS_NATIVE_WORKSPACE")=="1":
            print(f"iShareScreen native-input 1 {generation} {token} {pid_str}",flush=True)
        return True

def _reconnect() -> None:
    """Drop the current session and relaunch with the last form values."""
    if not _LAST:
        _emit("log", "[gui] nothing to reconnect to yet")
        return
    _emit("log", "[gui] reconnecting…")
    _launch(dict(_LAST))


def _browser_is_safari(ua: str) -> bool:
    """True for desktop/iOS Safari from its User-Agent. Safari's UA
    contains 'Safari' + 'Version/', but so does Chrome/Edge/etc. — they
    additionally carry their own token, so exclude those."""
    u = ua.lower()
    if "safari" not in u:
        return False
    return not any(t in u for t in
                   ("chrome", "chromium", "crios", "edg", "fxios", "android", "opr"))


from .matrix import LaunchMatrix, fieldset
from .matrix_operator import Operator, PRESETS
from pathlib import Path
from html import escape as _escape_operator
import secrets

_OPERATOR = Operator()
_LAUNCH_LOCK = threading.RLock()
_ARM_NONCE = secrets.token_urlsafe(24)
_MATRIX_SECRET = ""
_ACTIVE_RUN_DIR = None

def _negotiated_receipt(run_dir, hello):
    canvas = hello.get("canvas", {})
    if not isinstance(canvas, dict):
        return
    receipt = {"schema": 1, "canvas": {k: canvas[k] for k in ("w", "h", "tiles")
                if type(canvas.get(k)) is int}}
    for k in ("decoder", "iss_version", "wire_codec"):
        if isinstance(hello.get(k), str):
            receipt[k] = hello[k][:80]
    try:
        with (Path(run_dir) / "negotiated.json").open("x", encoding="utf-8") as out:
            json.dump(receipt, out, indent=2)
    except FileExistsError:
        pass
    except OSError:
        _emit("log", "[matrix] could not save negotiated receipt")

def _confirmed_video_silence(stats):
    evidence = stats.get("video_recovery", {})
    return (isinstance(evidence, dict) and evidence.get("phase") == "reconnect-needed"
            and evidence.get("probe_sent") is True
            and type(evidence.get("tcp_age_ms")) in (int, float)
            and 0 <= evidence["tcp_age_ms"] <= 5000)


def _consider_video_retry(proc, stats):
    # This runs on the local stats reader. Don't wait for a child exit or
    # reauthenticate on it, and don't retry a matrix run or a retry itself.
    if (proc is not _PROC or not getattr(proc, "_iss_can_retry_video", False)
            or not _confirmed_video_silence(stats)):
        return
    proc._iss_can_retry_video = False

    def retry():
        with _LAUNCH_LOCK:
            with _LOCK:
                still_silent = _confirmed_video_silence(_LATEST)
            if (proc is not _PROC or proc.poll() is not None or not still_silent
                    or _OPERATOR.ready(_LAUNCH_N)):
                return
            _emit("log", "[gui] video still silent after refresh, with control alive; reconnecting once")
            values = dict(_LAST)
            values.pop("matrix_record", None)
            try:
                _launch_owned(values, auto_retry=True)
            except (OSError, RuntimeError):
                _emit("log", "[gui] automatic reconnect did not complete; use Reconnect to try again")

    threading.Thread(target=retry, daemon=True).start()


def _matrix_live_policy():
    with _LOCK:
        policy = _LATEST.get("matrix_policy")
        age = _LATEST.get("last_publish_age_s")
        ts = _LATEST.get("matrix_local_seen")
    if (not isinstance(policy, dict) or type(policy.get("revision")) is not int
            or type(age) not in (int,float) or not 0 <= age <= 3
            or type(ts) not in (int,float) or not 0 <= time.monotonic() - ts <= 3):
        return None
    return policy


def _operator_ready():
    with _LOCK:
        expected = _HELLO.get("canvas", {}).get("tiles", 0)
        tiles = _LATEST.get("tiles", [])
        published = isinstance(tiles, list) and any(
            isinstance(tile, dict) and tile.get("frames", 0) > 0 for tile in tiles)
    return (_PROC is not None and _PROC.poll() is None and _CTRL_SOCK is not None
            and _LAST.get("frontend") == "desktop" and expected > 0 and published)

def _operator_page():
    with _LAUNCH_LOCK:
        ready = _operator_ready()
        policy = _matrix_live_policy()
        armed = _OPERATOR.ready(_LAUNCH_N)
        options = "".join(f'<option value="{key}">{_escape_operator(case[0])}</option>'
                          for key,case in PRESETS.items())
        buttons = (f"""<form method="post" action="/matrix">
         <input type="hidden" name="key" value="{_ARM_NONCE}">
         <button name="op" value="arm">Arm up to five tests for 10 minutes</button>
        </form>""" if ready and not armed else "")
        if armed and ready:
            if policy is not None:
                buttons += f"""<form method="post" action="/matrix">
                 <input type="hidden" name="key" value="{_OPERATOR.token}">
                 <label>Case <select name="case">{options}</select></label>
                 <button name="op" value="run">Apply policy to current viewer</button>
                </form>"""
            buttons += f"""<form method="post" action="/matrix">
             <input type="hidden" name="key" value="{_OPERATOR.token}">
             <button name="op" value="live-record">Record current viewer now (20 s)</button>
             <button name="op" value="live-stop">Stop recording</button>
            </form>"""
        if armed:
            buttons += f"""<form method="post" action="/matrix">
             <input type="hidden" name="key" value="{_ARM_NONCE}">
             <button name="op" value="stop">Disarm</button>
            </form>"""
        status = (f"Armed; {_OPERATOR.remaining} cases left." if armed else "Disarmed.")
        if policy is not None:
            status += (" Applied: " + str(int(policy["queue_ms"])) + " ms, ACK "
                       + ("on" if policy["ack"] else "off") + ", revision "
                       + str(policy["revision"]) + ".")
        elif ready:
            status += " Live policy needs an experimental Quick Sync session with fresh video."
        else:
            status += " Waiting for live viewer stats and confirmed video."
        return (f"""<!doctype html><meta charset="utf-8"><title>iSS matrix operator</title>
         {_HEAD}<body style="padding:24px"><a href="/dashboard">Back to diagnostics</a>
         <h1>Matrix operator</h1><p>{status}</p>
         <p>Only local queue age and LTR feedback change. This keeps the same viewer, decoder, and Mac session.
         Refresh to confirm the new policy revision. Codec changes are outside this panel.</p>{buttons}</body>""").encode()

def _operator_action(values):
    with _LAUNCH_LOCK:
        op, key = values.get("op"), values.get("key", "")
        if op in ("arm", "stop") and not secrets.compare_digest(key, _ARM_NONCE):
            raise ValueError("Invalid operator form. Refresh the matrix page.")
        if op == "stop":
            if _ACTIVE_RUN_DIR is not None and (_ACTIVE_RUN_DIR / "live-clip.request").is_file():
                try:
                    (_ACTIVE_RUN_DIR / "live-clip.stop").touch(exist_ok=True)
                except OSError:
                    pass
            _OPERATOR.disarm()
            return
        if not _operator_ready():
            raise ValueError("Wait for confirmed video in the native viewer.")
        if op == "arm":
            _OPERATOR.arm(_LAUNCH_N)
            return
        if op in ("live-record", "live-stop"):
            if (not _OPERATOR.ready(_LAUNCH_N)
                    or not secrets.compare_digest(key, _OPERATOR.token)
                    or _ACTIVE_RUN_DIR is None):
                raise ValueError("Operator is not armed for this connection.")
            start = _ACTIVE_RUN_DIR / "live-clip.request"
            if op == "live-stop" and not start.is_file():
                raise ValueError("No live clip requested.")
            marker = start if op == "live-record" else (_ACTIVE_RUN_DIR / "live-clip.stop")
            try:
                with marker.open("x", encoding="utf-8") as f:
                    json.dump({"schema": 1, "requested_wall_s": time.time()}, f)
            except FileExistsError:
                raise ValueError("Only one live clip per connection; see this run's diagnostics.")
            return
        if op != "run":
            raise ValueError("Unknown matrix operation.")
        policy = _matrix_live_policy()
        if policy is None or not _MATRIX_SECRET:
            raise ValueError("Live policy requires a current experimental Quick Sync decoder.")
        selected = _OPERATOR.select(_LAUNCH_N, key, values.get("case"), policy)
        selected["local_key"] = _MATRIX_SECRET
        if not _send_command(selected):
            raise ValueError("Viewer did not accept the policy command.")



def _local_view_args(values: dict, *, windows: bool | None = None) -> list[str]:
    """Explicit owner option for a read-only local display, never a new session."""
    requested = values.get("local_view_workspace", "")
    if not requested:
        return []
    if requested != "on":
        raise ValueError("Invalid local views option.")
    if windows is None:
        windows = os.name == "nt"
    if not windows or values.get("frontend", "browser") != "desktop":
        raise ValueError("Local views require the Windows desktop viewer.")
    return ["--local-view-workspace"]


def _launch(values: dict) -> None:
    with _LAUNCH_LOCK:
        _OPERATOR.disarm()
        _launch_owned(values)

def _launch_owned(values: dict, *, case=None, auto_retry=False) -> None:
    global _PROC, _LAST, _LAUNCH_N, _CTRL_SOCK, _ACTIVE_RUN_DIR, _MATRIX_SECRET
    host = values.get("host", "").strip()
    user = values.get("user", "").strip()
    password = values.get("password", "")
    if not (host and user and password):
        _emit("log", "[gui] host, user, and password are all required")
        _STATE["status"] = "idle"
        _emit("status", dict(_STATE))
        return
    try:
        values = _normalize_viewer_choice(values)
        profile = LaunchMatrix.parse(values)
        local_view_args = _local_view_args(values)
        from . import hosted_capability
        hosted = hosted_capability.select(values, os.environ)
    except ValueError as exc:
        _emit("log", f"[test matrix] {exc}")
        return
    previous = _PROC
    _kill_current()            # Reconnect / new connection replaces the old one
    if previous is not None and previous.poll() is None:
        with _LOCK:
            _PROC = previous
        raise RuntimeError("Previous viewer did not exit")
    _ACTIVE_RUN_DIR = None
    with _LOCK:
        _HELLO.clear()
        _LATEST.clear()
    _CTRL_SOCK = None
    _LAST = dict(values)
    frontend = values.get("frontend", "browser")
    _STATE.update(host=host, frontend=frontend, status="connecting")
    _emit("status", dict(_STATE))

    _LAUNCH_N += 1
    _native_view_notice("pending", _LAUNCH_N)
    launch_generation = _LAUNCH_N
    if hosted is not None:
        _native_view_notice("hosted-pending", launch_generation, hosted.token)
    sock_path = os.path.join(
        os.path.expanduser("~/.iss"), f"gui-{os.getpid()}-{_LAUNCH_N}.sock")
    # Separate from stable app state. Unique directory per connection/attempt family.
    from pathlib import Path
    from tempfile import mkdtemp
    from isharescreen.tui.storage import _state_dir
    run_root = _state_dir() / "MatrixDiagnostics"
    run_root.mkdir(parents=True, exist_ok=True)
    if run_root.is_symlink():
        _emit("log", "[test matrix] Diagnostic folder is redirected.")
        return
    run_dir = mkdtemp(prefix="iss-", dir=str(run_root))
    log_path = str(Path(run_dir) / "session.log")
    from isharescreen.launcher import session_command
    cmd = session_command() + [
        "--host", host, "-u", user, "--password-stdin",
        "--frontend", frontend, "--control-socket", sock_path,
        "--log-file", log_path,
    ] + local_view_args
    if frontend == "browser":
        cmd += ["--bridge-port", str(_BRIDGE_PORT)]
    # Resolution = the encoded BACKING (bandwidth); Display scale = UI size.
    # For a fixed resolution we advertise logical points = backing ÷ scale, so
    # the host encodes exactly the chosen backing while drawing the UI at
    # `scale`. For "Auto" (track-window) the scale rides --hidpi.
    advertise = values.get("advertise", "").strip()
    scale = values.get("scale", "2.0").strip() or "2.0"
    if advertise and advertise.lower() != "auto":
        try:
            bw, bh = (int(x) for x in advertise.lower().split("x", 1))
            s = float(scale)
            lw = max(2, int(round(bw / s / 2)) * 2)   # even logical dims
            lh = max(2, int(round(bh / s / 2)) * 2)
            cmd += ["--advertise", f"{lw}x{lh}@{scale}"]
        except (ValueError, ZeroDivisionError):
            cmd += ["--advertise", advertise]
    else:
        cmd += ["--hidpi", scale]
    decoder = values.get("decoder", "auto").strip()
    if decoder and decoder != "auto":
        cmd += ["--decoder", decoder]        # explicit pin — session honours it
    elif profile.wire_codec == "auto" and frontend == "desktop" and "ISS_VIDEO_CODEC" not in os.environ:
        # "Auto" on the desktop frontend: the GUI already probed hardware at
        # startup, so pin the DECODER here → the session skips its decoder-build
        # probe (and "hevc444 probe: unavailable" log noise) at stream start.
        # Only pass --codec for AVC: that matches what the cli already forces on
        # a non-HEVC box (where the probe noise actually is), and it lets the
        # session skip resolve_codec too. For HEVC we deliberately do NOT pass
        # --codec — forcing it would change the media offer from the default
        # "both"-bank (byte-identical to Apple's) to a single-HEVC bank
        # (offers.py DANGER note); the session resolves the codec itself
        # (cheap on a HEVC-capable box). Skipped if the user set ISS_VIDEO_CODEC.
        try:
            from isharescreen.proxy.media.registry import resolve_codec, select
            codec = resolve_codec("auto")
            spec = select(codec)
            if spec is not None:
                cmd += ["--decoder", spec.name]
                if codec == "avc":
                    cmd += ["--codec", "avc"]
        except Exception:
            pass  # fall back to the session's own auto resolution
    if values.get("curtain") != "on":
        cmd.append("--no-curtain")
    if values.get("audio") != "on":
        cmd.append("--no-audio")
    if values.get("safari") == "on" and frontend == "browser":
        cmd.append("--trust-cert-for-safari")

    env = hosted_capability.clean_child_env(os.environ)
    hosted_nonce = hosted.child_env(env, launch_generation) if hosted is not None else None
    env.pop("ISS_NATIVE_VIEWER_NONCE", None)
    native_nonce = None
    if frontend == "browser" and env.get("ISS_NATIVE_WORKSPACE") == "1":
        native_nonce = secrets.token_hex(16)
        env["ISS_NATIVE_VIEWER_NONCE"] = native_nonce
    profile.apply(cmd, env)
    _MATRIX_SECRET = secrets.token_urlsafe(32)
    env["ISS_MATRIX_LOCAL_KEY"] = _MATRIX_SECRET
    env.pop("ISS_STARTUP_CAPTURE_DIR", None)
    if profile.capture:
        env["ISS_STARTUP_CAPTURE_DIR"] = run_dir
    env.pop("ISS_VIEWER_LIVE_DIR", None)
    if frontend == "desktop":
        env["ISS_VIEWER_LIVE_DIR"] = run_dir
    env.pop("ISS_VIEWER_RECORD_DIR", None)
    if profile.record and frontend == "desktop":
        env["ISS_VIEWER_RECORD_DIR"] = run_dir
    # Reconnect may reuse the stream settings but never silently re-arm recording.
    if _LAST is not None:
        _LAST.pop("matrix_record", None)
    from dataclasses import asdict
    requested = asdict(profile)
    requested.update(schema=1, operator_case=case, automatic_video_retry=auto_retry, lab_version="0.1.0.10",
        effective_codec=profile.wire_codec, frontend=frontend,
        local_views_requested=bool(local_view_args),
        audio=values.get("audio")=="on", curtain=values.get("curtain")=="on")
    with (Path(run_dir) / "configuration.json").open("x", encoding="utf-8") as receipt:
        json.dump(requested, receipt, indent=2)
    _emit("log", "[test matrix] offer=" + profile.wire_codec +
          " tiles=" + profile.tiles + " resolution=" + profile.advertise +
          " scale=" + profile.scale + " decoder=" + profile.decoder +
          " QSV experiment=" + ("on" if profile.qsv_recovery else "off") +
          " queue_timeout_ms=" + str(profile.qsv_queue_ms) +
          " ltr_ack=" + ("on" if profile.qsv_ack else "off"))
    if _GUI_PORT:
        # iss POSTs here (blocking) to ask share-vs-alt when a different user is
        # at the console; the /session-choice handler answers from the modal.
        env["ISS_SESSION_CHOICE_URL"] = f"http://127.0.0.1:{_GUI_PORT}/session-choice"
    proc = subprocess.Popen(
        cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, env=env,
        start_new_session=True, bufsize=1, text=True,
    )
    proc._iss_can_retry_video = (frontend == "desktop" and profile.qsv_recovery
                                  and case is None and not auto_retry)
    with _LOCK:
        _PROC = proc
    _ACTIVE_RUN_DIR = Path(run_dir)
    _STATE["pid"] = proc.pid
    assert proc.stdin is not None
    proc.stdin.write(password + "\n")
    proc.stdin.flush()
    proc.stdin.close()
    if frontend == "desktop" and hosted is None:
        _native_view_notice("external", _LAUNCH_N)
    _STATE["status"] = "running"
    _emit("status", dict(_STATE))

    threading.Thread(target=_control_reader, args=(sock_path, proc, run_dir), daemon=True).start()

    def _pump() -> None:
        global _VIDEO_URL
        assert proc.stdout is not None
        for line in proc.stdout:
            line = line.rstrip("\n")
            if line.startswith("iShareScreen hosted-surface "):
                if hosted is not None and hosted_nonce is not None:
                    _owned_hosted_surface(proc, line, hosted_nonce, hosted.token, launch_generation)
                continue
            if line.startswith("iShareScreen hosted-input "):
                if hosted is not None and hosted_nonce is not None:
                    _owned_hosted_input(proc,line,hosted_nonce,hosted.token,launch_generation)
                continue
            if line.startswith("iShareScreen owned-bridge "):
                if native_nonce is not None:
                    _owned_video_url(proc, line, native_nonce)
                continue
            _emit("log", line)
            if frontend == "browser" and native_nonce is None:
                _owned_video_url(proc, line)
        try:
            proc.wait(timeout=5)
        except Exception:
            pass
        with _LOCK:
            if _PROC is proc:
                _STATE["status"] = "ended"
                _native_view_notice("clear", _LAUNCH_N)
                _emit("status", dict(_STATE))
        try:
            with (Path(run_dir) / "exit.json").open("x", encoding="utf-8") as f:
                rc = proc.returncode
                json.dump({"schema": 1, "exit_code": rc,
                           "win32_exit_hex": f"{rc & 0xffffffff:08x}" if sys.platform == "win32"
                           and rc is not None else None}, f)
        except OSError:
            pass
        _emit("log", f"[gui] iss process exited ({proc.returncode})")

    threading.Thread(target=_pump, daemon=True).start()


# ── HTML ───────────────────────────────────────────────────────────────
_HEAD = """<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<style> :root { color-scheme: dark; } * { box-sizing: border-box; }
 body { margin:0; background:#16171a; color:#e8e8ea; font:15px -apple-system,"Segoe UI",system-ui,sans-serif; } </style>"""

_FORM = '<!doctype html><html><head><title>iShareScreen — Connect</title>__HEAD__\n<style>\n body { min-height:100vh; display:grid; place-items:start center; padding:10px; }\n .workspace { width:min(100%, 780px); margin:auto; display:grid; gap:8px; }\n .workspace-header { display:flex; align-items:center; gap:10px; border-bottom:1px solid #383a43; padding:0 0 7px; }\n .brand { display:grid; place-items:center; width:30px; height:30px; border:1px solid #526273; color:#9fc7df; background:#26323c; border-radius:4px; font-size:13px; }\n .workspace-header h1 { margin:0; } .workspace-header {flex-wrap:wrap;} .workspace-header .page-nav {margin-left:auto;}  .page-nav {display:flex;gap:4px;align-items:center;flex-wrap:wrap;} .page-nav a,.page-nav [aria-current] {padding:4px 8px;border:1px solid #3a414d;border-radius:4px;font-size:12px;text-decoration:none;color:#c6ccd8;} .page-nav [aria-current] {background:#283442;color:#bcdcff;border-color:#526f93;font-weight:600;} .page-nav a:focus-visible {outline:2px solid #8fb8ff;outline-offset:2px;} \n .workspace-header small { color:#acb0bd; display:block; margin-top:2px; font-size:12px; }\n .layout { display:grid; grid-template-columns: minmax(170px,.7fr) minmax(0,1.7fr); gap:14px; }\n .rail { border:1px solid #353941; background:#1e2025; padding:15px; align-self:start; border-radius:4px; }\n .rail b { display:block; font-size:13px; } .rail p { color:#b8bcc7; font-size:12px; line-height:1.45; }\n .form-head { color:#c8c9d0; font-size:13px; font-weight:600; margin:0 0 8px; }\n details { margin-top:10px; border-top:1px solid #393b45; padding-top:10px; color:#c8c9d0; }\n summary { cursor:pointer; font-size:13px; padding:5px 0; }\n summary:focus-visible,button:focus-visible { outline:2px solid #8fb8ff; outline-offset:2px; }\n .secondary { font-size:12px; color:#aeb5c2; line-height:1.4; margin:4px 0 6px; }\n @media(max-width:620px) { body{ padding:8px; } .layout{display:flex;flex-direction:column;} .rail{order:2;padding:10px;} .rail p{margin:4px 0;} .card{padding:10px;} .workspace{gap:8px;} }\n\n .card { width:100%; min-width:0; background:#1e2025; border:1px solid #353941; border-radius:4px; padding:12px; box-shadow:none; }\n h1 { margin:0 0 2px; font-size:19px; } .sub { margin:0 0 20px; color:#9aa0a6; font-size:13px; }\n label { display:block; margin:0 0 3px; color:#c7c9cf; font-size:12px; }\n input[type=text],input[type=password],select { width:100%; margin:0 0 7px; padding:6px 8px; font-size:14px; color:#e8e8ea; background:#2b2d31; border:1px solid #3a3d42; border-radius:4px; outline:none; }\n input:focus,select:focus { border-color:#4f8cff; }\n [hidden] { display:none !important; }\n .row { display:flex; gap:10px; align-items:center; margin:2px 0 5px; } .row input { width:auto; margin:0; }\n button { width:100%; margin-top:5px; padding:8px; font-size:15px; font-weight:600; color:#fff; background:#4f8cff; border:1px solid #6497e8; border-radius:4px; cursor:pointer; } button:hover { background:#5f97ff; }\n</style></head><body>\n <main class="workspace">\n <header class="workspace-header"><span class="brand" aria-hidden="true">iS</span><div><h1>iShareScreen</h1><small>Connect · current local viewer</small></div><nav class="page-nav" aria-label="Workspace views"><span aria-current="page">Connect</span><a href="/dashboard">Diagnostics</a></nav></header>\n <div class="layout"><aside class="rail" aria-label="Connection context"><b>Connection</b><p>Choose your Mac, account and viewer. This build hosts one connection in this dashboard.</p><p>Saved credentials stay separate from diagnostics.</p></aside>\n <form class="card" method="post" action="/connect" onsubmit="return prepVideo()">\n  <h2 class="form-head">New connection</h2>\n  <label for="connect-host">Host</label><input id="connect-host" type="text" name="host" placeholder="Mac hostname or IP" value="__HOST__" autofocus>\n  <label for="connect-user">Account</label><input id="connect-user" type="text" name="user" placeholder="macOS account" value="__USER__">\n  <label for="connect-frontend">Viewer</label>\n  <select id="connect-frontend" name="frontend"><option value="browser" __BROWSER_SEL__>Browser · embedded WebTransport</option><option value="desktop" __DESKTOP_SEL__>Native · separate window</option>__HOSTED_VIEW_OPTION__</select>\n  __HOSTED_VIEW_HELP__\n  __LOCAL_VIEW_OPTION__\n  <label for="connect-password">Password</label><input id="connect-password" type="password" name="password" placeholder="password">\n  <div class="row"><input type="checkbox" name="audio" id="audio" checked><label for="audio" style="margin:0">Audio</label></div>\n  <div class="row"><input type="checkbox" name="curtain" id="curtain" checked><label for="curtain" style="margin:0">Curtain (private virtual display)</label></div>\n  <button type="submit">Connect</button>\n  <p class="secondary">Starting a new connection replaces the current session in this build.</p>\n  <details><summary>Advanced stream settings</summary>__LAUNCH_MATRIX__</details>\n </form></div></main>\n <script>\n // Open the video tab DURING the Connect click (a real user gesture, so no\n // popup-block) — but the URL doesn\'t exist yet, so point it at a local\n // "Connecting…" page that polls for the real URL and redirects itself. Only\n // for the browser frontend; the desktop frontend has no video page.\n function prepVideo(){ try{ var f=document.querySelector(\'[name=frontend]\');\n   if(f&&f.value===\'browser\') window.open(\'/video-wait\',\'_blank\'); }catch(e){} return true; }\n function syncLocalViews(){var f=document.getElementById("connect-frontend"), c=document.getElementById("local-view-workspace"); if(c){c.disabled=f.value!=="desktop"; if(c.disabled)c.checked=false; c.parentElement.hidden=c.disabled; const help=document.getElementById("local-view-help"); if(help)help.hidden=c.disabled;}}\n document.getElementById("connect-frontend").addEventListener("change",syncLocalViews); syncLocalViews();\n </script></body></html>'

_VIDEO_WAIT = """<!doctype html><html><head><meta charset="utf-8"><title>Connecting…</title>
<style>body{background:#16171a;color:#c7c9cf;font:15px -apple-system,system-ui,sans-serif;display:flex;height:100vh;margin:0;align-items:center;justify-content:center;flex-direction:column;gap:16px}.s{width:34px;height:34px;border:3px solid #2c2e33;border-top-color:#4f8cff;border-radius:50%;animation:r .8s linear infinite}@keyframes r{to{transform:rotate(360deg)}}</style></head>
<body><div class="s"></div><div>Connecting to the stream…</div>
<script>(function p(){fetch('/video-url',{cache:'no-store'}).then(r=>r.json()).then(d=>{if(d&&d.url){location.replace(d.url);}else{setTimeout(p,400);}}).catch(function(){setTimeout(p,700);});})();</script>
</body></html>"""

_DASH = '<!doctype html><html><head><title>iShareScreen — Diagnostics</title>__HEAD__\n<style>\n body { display:flex; flex-direction:column; min-height:100vh; height:auto; }\n .top { flex-wrap:wrap; row-gap:6px; }\n .top .meta { min-width:0; overflow-wrap:anywhere; } .top .meta:empty { display:none; }\n .top .grow { min-width:0; }\n .page-nav {display:flex;gap:4px;align-items:center;flex-wrap:wrap;} .page-nav a,.page-nav [aria-current] {padding:6px 10px;border:1px solid #3a414d;border-radius:4px;font-size:12px;text-decoration:none;color:#c6ccd8;} .page-nav [aria-current] {background:#283442;color:#bcdcff;border-color:#526f93;font-weight:600;} .page-nav a:focus-visible {outline:2px solid #8fb8ff;outline-offset:2px;}  .lab-link { display:inline-flex; align-items:center; gap:5px; }\n .lab-link summary { cursor:pointer; color:#bac2d0; font-size:12px; }\n .lab-link summary:focus-visible,.btn:focus-visible,a.new:focus-visible { outline:2px solid #8fb8ff; outline-offset:2px; }\n @media(max-width:620px) {\n  .top { padding:9px 10px!important; }\n  .top .meta { font-size:11px; flex:1 1 125px; }\n  .top .grow { display:none; }\n  .top .btn,.top a.new { min-height:32px; padding:6px 8px; }\n  .cards { grid-template-columns:minmax(0,1fr)!important; padding:8px 10px!important; gap:7px!important; }\n  .kv { gap:6px; } .kv b { text-align:right; overflow-wrap:anywhere; }\n  .tiles { padding:0 10px!important; } .logwrap { padding:8px 10px!important; }\n  .modalbox { width:calc(100% - 24px)!important; max-width:430px; }\n }\n\n .top { display:flex; gap:12px; align-items:center; padding:10px 16px; background:#1e1f22; border-bottom:1px solid #2c2e33; }\n .top b { font-size:15px; } .dot { width:9px; height:9px; border-radius:50%; background:#666; }\n .dot.running{background:#4ec97a;} .dot.connecting{background:#e0b341;} .dot.ended,.dot.idle{background:#e06c75;}\n .meta { color:#9aa0a6; font-size:13px; } .grow { flex:1; }\n a.new { color:#9aa0a6; text-decoration:none; font-size:13px; } a.new:hover { color:#e8e8ea; }\n .btn { background:#2b2d31; color:#e8e8ea; border:1px solid #3a3d42; border-radius:4px; padding:5px 11px; font-size:13px; cursor:pointer; }\n .btn:hover { background:#34373c; border-color:#4f8cff; }\n .kv span, .card h3, .loghdr span, [data-tip] { cursor:help; }\n /* Styled hover tooltip (native title is delayed + unstyled + width-capped, and\n    long troubleshooting text renders badly there). Shows instantly on the whole\n    row; .card/.cards have no overflow so it isn\'t clipped. */\n [data-tip] { position:relative; }\n [data-tip]:hover::after {\n   content:attr(data-tip); position:absolute; left:0; top:calc(100% + 5px); z-index:30;\n   width:max-content; max-width:270px; background:#0f1113; color:#dfe1e4;\n   border:1px solid #3a3d42; border-radius:8px; padding:8px 10px;\n   font-size:12px; line-height:1.45; font-weight:400; white-space:normal; text-align:left;\n   box-shadow:0 8px 22px rgba(0,0,0,.6); pointer-events:none; }\n .cards { display:grid; grid-template-columns:repeat(auto-fit,minmax(190px,1fr)); gap:12px; padding:14px 16px 4px; }\n .card { background:#1e1f22; border:1px solid #2c2e33; border-radius:4px; padding:12px 14px; }\n .card h3 { margin:0 0 8px; font-size:12px; text-transform:uppercase; letter-spacing:.05em; color:#9aa0a6; }\n .kv { display:flex; justify-content:space-between; padding:3px 0; font-size:13.5px; }\n .kv span { color:#9aa0a6; } .kv b { font-variant-numeric:tabular-nums; }\n .tiles { padding:0 16px; } .tilegrid { display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr)); gap:10px; }\n .tile { background:#1e1f22; border:1px solid #2c2e33; border-radius:10px; padding:9px 11px; font-size:13px; }\n .tile .t { color:#9aa0a6; font-size:11px; } .bar { height:5px; border-radius:3px; background:#2b2d31; margin-top:6px; overflow:hidden; }\n .bar > i { display:block; height:100%; background:#4ec97a; } .bar.loss > i { background:#e06c75; }\n .logwrap { flex:1; display:flex; flex-direction:column; min-height:120px; padding:8px 16px 14px; }\n .loghdr { font-size:12px; text-transform:uppercase; letter-spacing:.05em; color:#9aa0a6; margin:6px 0; }\n #log { flex:1; margin:0; padding:10px 12px; overflow:auto; white-space:pre-wrap; word-break:break-word; background:#0f1012; border:1px solid #2c2e33; border-radius:10px; font:12px ui-monospace,SFMono-Regular,Menlo,monospace; }\n .lvl-ERROR{color:#ff7b72;} .lvl-WARN{color:#e0b341;} .lvl-DEBUG{color:#7f848e;}\n #modal { position:fixed; inset:0; background:#000a; display:none; align-items:center; justify-content:center; z-index:20; }\n #modal.show { display:flex; }\n .modalbox { width:430px; background:#1e1f22; border:1px solid #2c2e33; border-radius:14px; padding:22px 24px; box-shadow:0 16px 50px #000a; }\n .modalbox h2 { margin:0 0 8px; font-size:18px; } .modalbox p { color:#c7c9cf; font-size:14px; line-height:1.45; margin:0 0 18px; }\n .modalbtns { display:flex; gap:10px; justify-content:flex-end; }\n .btn.primary { background:#4f8cff; color:#fff; border-color:#4f8cff; } .btn.primary:hover { background:#5f97ff; }\n</style></head><body>\n <div class="top"><span class="dot idle" id="dot"></span><b>iShareScreen</b><nav class="page-nav" aria-label="Workspace views"><a href="/new">Connect</a><span aria-current="page">Diagnostics</span></nav>\n  <span class="meta" id="host" title="The Mac you\'re connected to, the frontend in use, and the iss process ID."></span><span class="grow"></span>\n  <span class="meta" id="uptime" title="How long this session has been connected."></span><span class="meta" id="decoder" title="Active decoder + hardware path (also shown in the Stream card)."></span>\n  <button class="btn" onclick="act(\'fir\')" title="Request a fresh keyframe (IDR) on every tile. Use for visibly frozen, gray or garbled content. Zero tile FPS alone is not a reason to request a keyframe.">Force IDR</button>\n  <button class="btn" onclick="act(\'trace_mark\')" title="Mark corruption without requesting IDR; available in the opt-in metadata timeline candidate.">Mark corruption</button>\n  <button class="btn" onclick="act(\'reconnect\')" title="Drop and re-establish the session with the same settings. Use after a stall the stream can\'t recover from on its own.">Reconnect</button>\n  <a id="videobtn" class="btn primary" style="display:none;text-decoration:none" target="_blank" rel="noopener" title="Open the live video stream in a new tab — in this same browser.">▶ Open video</a>\n  <details class="lab-link"><summary>Lab</summary><a class="new" href="/matrix">Matrix operator</a></details>\n  </div>\n <div class="cards">\n  <div class="card"><h3 title="What\'s being streamed and how it\'s decoded.">Stream</h3>\n   <div class="kv" data-tip="Session lifecycle: connecting → running → ended. Stuck on \'connecting\' → check the host address / username / password, or a firewall blocking TCP 5900. \'ended\' unexpectedly → see the log below.">\n     <span>Status</span><b id="s_status">—</b></div>\n   <div class="kv" data-tip="Video watchdog status is separate from whether the connection process is alive.">\n     <span>Video recovery</span><b id="s_recovery">—</b></div>\n   <div class="kv" data-tip="Host\'s encoded canvas size and tile count (WIDTH×HEIGHT · N tiles). The screen is split into independently-decoded tiles, so packet loss in one only corrupts that region. On the desktop frontend, resize the window to renegotiate this (dynamic resolution).">\n     <span>Canvas</span><b id="s_canvas">—</b></div>\n   <div class="kv" data-tip="Number of independently-encoded tiles (usually 4). Per-tile metrics report decoder output and observed packet loss, not image quality. Idle tiles can legitimately show zero FPS.">\n     <span>Tiles</span><b id="s_tiles">—</b></div>\n   <div class="kv" data-tip="Active decoder + hardware path. videotoolbox (Mac) / d3d11va / qsv / nvdec = GPU, low latency. \'software\' = CPU decode: higher latency + CPU, lower fps — usually means the codec (e.g. HEVC 4:4:4) has no HW decoder on this machine; try --codec avc. \'n/a\' on browser sessions (the browser decodes via WebCodecs).">\n     <span>Decoder</span><b id="s_dec">—</b></div></div>\n  <div class="card"><h3 title="Inbound and outbound packet activity.">Network in</h3>\n   <div class="kv" data-tip="Inbound video packet rate / bitrate. Drops to near zero on a static screen — that is NORMAL, not a stall. Sustained 0 while the screen is actively changing = a real stall: try Force IDR, then Reconnect.">\n     <span>Video</span><b id="n_vid">—</b></div>\n   <div class="kv" data-tip="Inbound system-audio stream (AAC-ELD-SBR) from the host. With audio enabled, macOS screen-share sends this continuously — ~100 pps / ~21 kbps even in silence (no silence suppression / DTX), so a constant idle rate here is NORMAL, not a leak. --no-audio turns it off at the SOURCE (the offer gates the host\'s audio transmitter below its tier floor): the rate drops to ~0.4 kbps (2 pps residual), not just muting local playback.">\n     <span>Audio</span><b id="n_audio">—</b></div>\n   <div class="kv" data-tip="Inbound RTCP feedback (sender reports) from the host — a few pps, muxed on the audio socket. Near-zero is fine.">\n     <span>RTCP</span><b id="n_rtcp">—</b></div>\n   <div class="kv" data-tip="RFB control packets over TCP: cursor shape, clipboard sync, and input acknowledgements. Low and bursty.">\n     <span>TCP</span><b id="n_tcp">—</b></div>\n   <div class="kv" data-tip="Packets iss sends back (NACKs / RTCP / input). Staying at 0 usually means a one-way network path or a firewall blocking the return — input and loss-recovery won\'t work. Check that outbound UDP to the host isn\'t blocked.">\n     <span>Uplink</span><b id="n_tx">—</b></div></div>\n  <div class="card"><h3 title="Packet loss and stream-health signals.">Loss &amp; health</h3>\n   <div class="kv" data-tip="RTP packets detected lost (sequence-number gaps). A few is fine; climbing steadily on an active screen = a lossy link (Wi-Fi interference, congestion). If it\'s paired with UDP-queue drops, raise the OS receive buffer (net.core.rmem_max on Linux).">\n     <span>Loss total</span><b id="h_loss">—</b></div>\n   <div class="kv" data-tip="Lost packets on SSRCs not mapped to a tile. Non-zero during a gray-out means the host is publishing extra SSRC groups iss isn\'t tracking yet — usually self-heals within a second or two.">\n     <span>Unmapped</span><b id="h_unmap">—</b></div>\n   <div class="kv" data-tip="Time since the host last delivered a frame. Large while the screen is idle is NORMAL. Large while the screen is actively changing = a stall — Force IDR, or Reconnect if it persists. (An idle remote whose display has slept also looks like this — move the mouse.)">\n     <span>Last publish</span><b id="h_pub">—</b></div>\n   <div class="kv" data-tip="Number of RTP SSRC groups (quality tiers) the host is streaming — typically 1–3. Rapid churn here during gray-outs means the host is re-grouping streams mid-session.">\n     <span>SSRC groups</span><b id="h_ssrc">—</b></div></div>\n  <div class="card"><h3 title="Internal buffers — growth here means iss can\'t keep up.">Queues</h3>\n   <div class="kv" data-tip="Video receive-queue depth / capacity + drop count. Depth should sit near 0; sustained drops mean iss can\'t drain UDP fast enough — raise the OS receive buffer (net.core.rmem_max on Linux, to ~33 MB).">\n     <span>UDP video</span><b id="q_vid">—</b></div>\n   <div class="kv" data-tip="Audio/RTCP receive-queue depth / capacity + drops. Same remedy as UDP video if it drops.">\n     <span>UDP ctrl</span><b id="q_ctrl">—</b></div>\n   <div class="kv" data-tip="Frames waiting to be decoded. Growing = the decoder can\'t keep up (common with software decode — switch to a HW decoder or lower the resolution). \'n/a\' on browser sessions.">\n     <span>Decode q</span><b id="q_dec">—</b></div>\n   <div class="kv" data-tip="Time from a complete frame arriving to it being decoded. Sub-millisecond on a GPU decoder; high or growing = a decode bottleneck (software decode, or an overloaded GPU).">\n     <span>Decode lat</span><b id="q_lat">—</b></div></div>\n </div>\n <div class="tiles"><p class="meta" id="tile_note" role="status">Awaiting tile metrics.</p><div class="tilegrid" id="tiles"></div></div>\n <div class="logwrap"><div class="loghdr">Log <span class="meta">— drag to select &amp; copy</span></div><pre id="log"></pre></div>\n <div id="modal"><div class="modalbox">\n   <h2>Another user is at the console</h2>\n   <p><span id="modaluser">Someone is signed in at this Mac.</span> Share their existing session, or sign in as your own user on a separate display (alt-session)?</p>\n   <div class="modalbtns"><button class="btn" onclick="choose(\'share\')">Share their session</button><button class="btn primary" onclick="choose(\'alt\')">Sign in separately</button></div>\n </div></div>\n<script>\n const $ = id => document.getElementById(id);\n function act(a){ fetch(\'/action\',{method:\'POST\',headers:{\'Content-Type\':\'application/x-www-form-urlencoded\'},body:\'action=\'+a}); }\n function choose(c){ fetch(\'/action\',{method:\'POST\',headers:{\'Content-Type\':\'application/x-www-form-urlencoded\'},body:\'action=session_choice&choice=\'+c}); document.getElementById(\'modal\').classList.remove(\'show\'); }\n const set = (id,v) => { const e=$(id); if(e) e.textContent = (v==null||v===\'\')?\'—\':v; };\n const upt = s => { s=Math.floor(s||0); const h=Math.floor(s/3600),m=Math.floor(s%3600/60),x=s%60; return (h?h+\'h \':\'\')+(h||m?m+\'m \':\'\')+x+\'s\'; };\n const qf = q => q ? `${q.depth}/${q.cap}` + (q.drop?` ⓧ${q.drop}`:\'\') : \'—\';\n let expectedTiles=null, lastTileMetrics=null, lastTileAt=null, tileSessionState=\'idle\';\n const nonneg=v=>typeof v===\'number\'&&Number.isFinite(v)&&v>=0;\n function tileSummary(t){\n   const fps=t&&nonneg(t.fps)?t.fps:null;\n   const frames=t&&Number.isSafeInteger(t.frames)&&t.frames>=0?t.frames:null;\n   const loss=t&&nonneg(t.loss_s)?t.loss_s:null;\n   let label=\'Metrics unavailable\';\n   if(fps!==null&&frames!==null){\n     if(frames===0&&fps>0)label=\'Metrics inconsistent\';\n     else if(frames===0)label=\'No decoded frame recorded\';\n     else if(fps>0)label=\'Recent decoder output\';\n     else label=\'Quiet · prior decoded output (may be idle)\';\n   }\n   return {fps,frames,loss,label};\n }\n function tiles(ts,reason){\n   const host=$(\'tiles\');if(!host)return;\n   const valid=Array.isArray(ts)&&ts.length<=64;\n   const count=expectedTiles??(valid?ts.length:0);\n   const shown=valid?ts.length:0;\n   set(\'s_tiles\',expectedTiles===null?(valid?shown:\'—\'):(valid?shown+\'/\'+expectedTiles:\'— / \'+expectedTiles));\n   if(!valid||!shown||reason){\n     host.replaceChildren();\n     set(\'tile_note\',reason||\'Awaiting tile metrics. No image-validity conclusion.\');\n     return;\n   }\n   const summary=Array.from({length:Math.max(count,shown)},(_,i)=>tileSummary(ts[i]));\n   const maxf=Math.max(1,...summary.map(t=>t.fps??0));\n   const make=(tag,cl,text)=>{const el=document.createElement(tag);if(cl)el.className=cl;if(text!==undefined)el.textContent=text;return el;};\n   const cards=summary.map((t,i)=>{\n     const row=make(\'div\',\'tile\'),heading=make(\'div\',\'t\',\'Tile \'+i);\n     const rate=make(\'div\',\'\',t.fps===null?\'FPS unavailable\':t.fps.toFixed(1)+\' decoder fps\');\n     const state=make(\'div\',\'\',t.label),loss=make(\'div\',\'meta\',t.loss===null?\'Loss unavailable\':t.loss+\' packets lost (sample)\');\n     const bar=make(\'div\',\'bar\'),fill=make(\'i\');fill.style.width=Math.min(100,(t.fps??0)/maxf*100)+\'%\';bar.append(fill);\n     row.append(heading,rate,state,loss,bar);return row;\n   });\n   host.replaceChildren(...cards);\n   set(\'tile_note\',(count!==shown?\'Tile count differs from expected. \':\'\')+\'Decoder output only; zero FPS can be normal on idle content. Pixel validity is not measured.\');\n }\n const es = new EventSource(\'/events\');\n es.addEventListener(\'status\', e => { const s=JSON.parse(e.data);\n   $(\'dot\').className=\'dot \'+(s.status||\'idle\'); set(\'s_status\', s.status);\n   set(\'host\', (s.host||\'\') + (s.frontend?\' · \'+s.frontend:\'\') + (s.pid?\'  (pid \'+s.pid+\')\':\'\'));\n   tileSessionState=s.status||\'idle\';\n   if([\'connecting\',\'ended\',\'idle\'].includes(tileSessionState)){expectedTiles=null;lastTileMetrics=null;lastTileAt=null;tiles(null,\'Awaiting current session tile metrics.\');} });\n es.addEventListener(\'hello\', e => { const h=JSON.parse(e.data);\n   if(h.canvas) set(\'s_canvas\', h.canvas.w+\'×\'+h.canvas.h + (h.canvas.tiles?\'  ·  \'+h.canvas.tiles+\' tiles\':\'\'));\n   if(h.decoder){ set(\'decoder\', h.decoder); set(\'s_dec\', h.decoder); }\n   const n=h.canvas?.tiles; expectedTiles=Number.isSafeInteger(n)&&n>0&&n<=64?n:null;lastTileMetrics=null;lastTileAt=null;tiles(null,\'Awaiting current canvas tile metrics.\'); });\n es.addEventListener(\'snapshot\', e => { const d=JSON.parse(e.data), rx=d.rx||{}, uq=d.udp_q||{};\n   const pub = d.last_publish_age_s;\n   const recovery = (d.video_recovery || {}).phase;\n   set(\'s_recovery\', recovery || \'—\');\n   set(\'uptime\', upt(d.uptime_s));\n   set(\'decoder\', d.decoder); set(\'s_dec\', d.decoder);\n   // Tile count and status are projected together from the same snapshot below.\n   set(\'n_vid\', `${rx.video_pps||0} pps · ${rx.video_mbps||0} Mbps`);\n   set(\'n_audio\', `${rx.audio_pps||0} pps · ${rx.audio_kbps||0} kbps`);\n   set(\'n_rtcp\', `${rx.rtcp_pps||0} pps · ${rx.rtcp_kbps||0} kbps`);\n   set(\'n_tcp\', `${rx.tcp_pps||0} pps`); set(\'n_tx\', `${(d.tx||{}).pps||0} pps`);\n   set(\'h_loss\', d.loss_total); set(\'h_unmap\', d.loss_unmapped);\n   set(\'h_pub\', (pub!=null && pub>=0) ? pub+\'s ago\' : \'—\'); set(\'h_ssrc\', d.ssrc_groups);\n   set(\'q_vid\', qf(uq.video)); set(\'q_ctrl\', qf(uq.ctrl));\n   set(\'q_dec\', qf(d.decode_q));\n   set(\'q_lat\', d.decode_latency_ms!=null?d.decode_latency_ms+\' ms\':\'—\');\n   if(![\'ended\',\'idle\'].includes(tileSessionState)){lastTileMetrics=d.tiles;lastTileAt=performance.now();tiles(lastTileMetrics);} });\n es.addEventListener(\'error\',()=>{lastTileMetrics=null;lastTileAt=null;tiles(null,\'Tile metrics unavailable: diagnostics connection interrupted.\');});\n setInterval(()=>{if(lastTileAt!==null&&performance.now()-lastTileAt>6000){lastTileAt=null;lastTileMetrics=null;tiles(null,\'Tile metrics stale: no recent diagnostic snapshot.\');}},1000);\n const logEl=$(\'log\');\n const MAX_LOG_ROWS=600, MAX_LOG_CHARS=256*1024;\n let logChars=0, omittedRows=0, omittedEvents=0;\n const logHint=document.createElement(\'div\');logHint.id=\'log-retention\';logHint.className=\'meta\';\n logEl.before(logHint);\n function retainedNotice(){\n   logHint.textContent=\'Live display: recent \'+logEl.childElementCount+\' lines\'+\n     (omittedRows?\' · \'+omittedRows+\' older display lines omitted\':\'\')+\n     (omittedEvents?\' · \'+omittedEvents+\' delivery events omitted by slow view\':\'\')+\n     \'. Saved diagnostic files are unchanged.\';\n }\n es.addEventListener(\'open\',()=>{logEl.replaceChildren();logChars=0;omittedRows=0;omittedEvents=0;retainedNotice();});\n es.addEventListener(\'diagnostics_gap\',e=>{const d=JSON.parse(e.data);if(Number.isSafeInteger(d.omitted)&&d.omitted>0)omittedEvents=Math.min(Number.MAX_SAFE_INTEGER,omittedEvents+d.omitted);retainedNotice();});\n retainedNotice();\n es.addEventListener(\'log\', e => { const line=JSON.parse(e.data);\n   const atBottom = logEl.scrollHeight-logEl.scrollTop-logEl.clientHeight < 40;\n   const lvl = line.includes(\' ERROR \')?\'lvl-ERROR\':line.includes(\' WARNING \')?\'lvl-WARN\':line.includes(\' DEBUG \')?\'lvl-DEBUG\':\'\';\n   const s=document.createElement(\'span\'); s.className=lvl;\n   s.textContent=line.slice(0,4096)+\'\\n\';\n   logEl.appendChild(s);logChars+=s.textContent.length;\n   while(logEl.childElementCount>MAX_LOG_ROWS||logChars>MAX_LOG_CHARS){\n     const first=logEl.firstElementChild;logChars-=first.textContent.length;first.remove();omittedRows=Math.min(Number.MAX_SAFE_INTEGER,omittedRows+1);\n   }\n   retainedNotice();\n   if(atBottom) logEl.scrollTop=logEl.scrollHeight; });\n es.addEventListener(\'video_url\', e => { try{ const u=(JSON.parse(e.data)||{}).url; const b=document.getElementById(\'videobtn\'); if(u&&b){ b.href=u; b.style.display=\'\'; } }catch(_){} });\n es.addEventListener(\'session_choice\', e => { let u=\'\'; try{ u=(JSON.parse(e.data)||{}).console_user||\'\'; }catch(_){}\n   document.getElementById(\'modaluser\').textContent = u ? (u+\' is signed in at this Mac.\') : \'Someone is signed in at this Mac.\';\n   document.getElementById(\'modal\').classList.add(\'show\'); });\n</script></body></html>'


# Friendly labels for the registry's decoder specs. The dropdown only lists
# decoders SUPPORTED ON THIS CLIENT PLATFORM (via the registry), so e.g.
# VideoToolbox never shows on Windows/Linux and Intel QSV never shows on macOS.
_DECODER_LABELS = {
    "vt-hevc444":       "HEVC — VideoToolbox (Mac GPU)",
    "libav-hevc444":    "HEVC — Generic GPU (d3d11va / vaapi / cuda)",
    "qsv-hevc444":      "HEVC — Intel Quick Sync",
    "libav-hevc444-sw": "HEVC — Software (CPU)",
    "libav-avc420":     "H.264",
}


# Hardware-probe state. `_warm_decoder_probe` runs the real availability probe
# ONCE at iss startup (background), so (a) the dropdown lists only decoders that
# actually work here, not just platform-appropriate ones, and (b) the session
# doesn't re-probe at stream start (which logged "hevc444 probe: unavailable"
# noise). The form render waits for the probe (normally already done by the
# time the browser connects), so even the first page load is filtered to the
# hardware that's really present.
_PROBE_DONE = threading.Event()


def _warm_decoder_probe() -> None:
    """Probe decoder hardware once at startup and cache it (hwcaps caches
    per-process). Best-effort — failures just leave the platform filter."""
    try:
        from isharescreen.proxy.media.registry import all_specs, resolve_codec
        resolve_codec("auto")                     # warms the codec / HEVC-444 probe
        for s in all_specs():
            if s.supported_here():
                try:
                    s.available()                 # warms this decoder's probe
                except Exception:
                    pass
    except Exception:
        pass
    finally:
        _PROBE_DONE.set()


def _spec_offerable(s, probe_ready: bool) -> bool:
    """Show a decoder if it's supported on this platform, and — once the startup
    probe has completed — actually available (real hardware present)."""
    if not s.supported_here():
        return False
    if not probe_ready:
        return True   # probe still running: fall back to the platform filter
    try:
        return bool(s.available())
    except Exception:
        return True   # probe error → don't hide it


def _decoder_options_html() -> str:
    """<option>s for the decoder dropdown, filtered to decoders available on
    THIS machine. Waits for the startup hardware probe so the FIRST page load
    already shows the correctly filtered list (the probe runs while the
    browser is still launching, so this wait is normally instant). Only if the
    probe is somehow still running after the cap do we fall back to the
    platform filter rather than hang the form."""
    import html as _h
    opts = ['<option value="auto" selected>Auto (best available)</option>']
    probe_ready = _PROBE_DONE.wait(timeout=5.0)
    try:
        from isharescreen.proxy.media.registry import all_specs
        for s in all_specs():
            if not _spec_offerable(s, probe_ready):
                continue
            label = _DECODER_LABELS.get(s.name, f"{s.codec.upper()} — {s.name}")
            opts.append(f'<option value="{_h.escape(s.name, quote=True)}">'
                        f'{_h.escape(label)}</option>')
    except Exception:
        pass  # registry unavailable → just offer Auto
    return "\n   ".join(opts)


def _normalize_viewer_choice(values):
    out=dict(values)
    if out.get("frontend")=="hosted":
        out["frontend"]="desktop";out["hosted_surface"]="on"
    return out

def _hosted_offer():
    from . import hosted_capability
    try:return hosted_capability.select({"hosted_surface":"on","frontend":"desktop"},os.environ) is not None
    except (ValueError,OSError):return False

def _local_view_option(frontend: str) -> str:
    if os.name != "nt":
        return ""
    disabled = "" if frontend == "desktop" else " disabled"
    return ('<div class="row"><input type="checkbox" name="local_view_workspace" '
            'id="local-view-workspace"' + disabled + ' aria-describedby="local-view-help">'
            '<label for="local-view-workspace" style="margin:0">Read-only local views (preview)</label></div>'
            '<p id="local-view-help" class="secondary">An additional local display; interaction stays in the desktop viewer.</p>')


def _form_page() -> bytes:
    host = user = ""
    frontend = "browser"
    values = _LAST or {}
    pin = None
    issue = False
    native_scope = bool(os.environ.get("ISS_WORKSPACE_SETTINGS_DIR"))
    if native_scope:
        try:
            from .workspace_settings import configured
            store = configured()
            if store is not None:
                pin, values = store.read()
                host = values.get("host", "")
                user = values.get("user", "")
                frontend = values.get("frontend", "browser")
        except (OSError, ValueError):
            values = {}
            issue = True
    elif load_last is not None:
        try:
            last = load_last()
        except Exception:
            last = None
        if last is not None:
            host = getattr(last, "host", "") or ""
            user = getattr(last, "user", "") or ""
            frontend = getattr(last, "frontend", "browser") or "browser"
    import html as _html
    offer=_hosted_offer()
    selected_hosted=offer and frontend=="desktop" and values.get("hosted_surface")=="on"
    if offer:
        hosted_option='<option value="hosted"'+(' selected' if selected_hosted else '')+'>Native · in-app viewer (preview)</option>'
        hosted_help='<p class="secondary">Video and input stay in this workspace’s Viewer tab. Separate window remains available.</p>'
    else:
        hosted_option=""
        hosted_help=('<p class="secondary" role="status">Saved in-app viewer unavailable in this host; select a supported viewer for this connection.</p>' if values.get("hosted_surface")=="on" else "")
    local_view = _local_view_option("hosted" if selected_hosted else frontend)
    if native_scope and frontend == "desktop" and not selected_hosted and values.get("local_view_workspace") == "on":
        local_view = local_view.replace('id="local-view-workspace"','id="local-view-workspace" checked')
    html = (_FORM
            .replace("__HEAD__", _HEAD)
            .replace("window.open('/video-wait','_blank')",
                     "void 0" if os.environ.get("ISS_NATIVE_WORKSPACE") == "1"
                     else "window.open('/video-wait','_blank')")
            .replace("__HOST__", _html.escape(host, quote=True))
            .replace("__USER__", _html.escape(user, quote=True))
            .replace("__BROWSER_SEL__", "selected" if frontend == "browser" else "")
            .replace("__DESKTOP_SEL__", "selected" if frontend == "desktop" and not selected_hosted else "")
            .replace("__HOSTED_VIEW_OPTION__",hosted_option)
            .replace("__HOSTED_VIEW_HELP__",hosted_help)
            .replace("__LOCAL_VIEW_OPTION__", local_view)
            .replace("__LAUNCH_MATRIX__", fieldset(values, _decoder_options_html())))
    if native_scope:
        if values:
            for key in ("audio", "curtain"):
                if values.get(key) != "on":
                    html = html.replace(f'name="{key}" id="{key}" checked',f'name="{key}" id="{key}"')
        marker='<h2 class="form-head">New connection</h2>'
        if pin is not None:
            html=html.replace(marker,marker+'<input type="hidden" name="workspace_pin" value="'+_html.escape(pin,quote=True)+'"><p class="secondary">Connection settings are saved to this workspace on Connect. Passwords are not saved.</p>')
        elif issue:
            html=html.replace(marker,marker+'<p class="secondary" role="status">Saved workspace settings unavailable. Existing settings will not be overwritten.</p>')
    return html.encode()


def _persist_workspace(values: dict) -> None:
    expected=values.pop("workspace_pin", None)
    if not os.environ.get("ISS_WORKSPACE_SETTINGS_DIR"):
        return
    try:
        if values.get("hosted_surface")=="on" and not _hosted_offer():
            raise ValueError("Hosted viewer lease unavailable")
        if expected is None:
            raise ValueError("no valid workspace revision")
        if not values.get("password"):
            return
        from .workspace_settings import configured
        store=configured()
        if store is not None:
            store.save(expected, values)
    except (OSError, ValueError):
        _emit("log", "[gui] Workspace settings not saved; refresh the form or check local settings. Connection can continue.")


def _dash_page() -> bytes:
    return _DASH.replace("__HEAD__", _HEAD).encode()


# ── server ─────────────────────────────────────────────────────────────
class _Handler(http.server.BaseHTTPRequestHandler):
    def _html(self, body: bytes, status: int = 200) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _local_request(self) -> bool:
        """Reject requests not addressed to our own localhost origin — guards the
        control endpoints against DNS-rebinding / cross-site driving."""
        hosts = {f"127.0.0.1:{_GUI_PORT}", f"localhost:{_GUI_PORT}"}
        if self.headers.get("Host", "") not in hosts:
            return False
        origin = self.headers.get("Origin")
        return not origin or origin in {f"http://{h}" for h in hosts}

    def do_GET(self) -> None:  # noqa: N802
        if not self._local_request():
            self._html(b"forbidden", 403); return
        if self.path in ("/", "/index.html"):
            self._html(_form_page() if _STATE["status"] == "idle" else _dash_page())
        elif self.path == "/new":
            self._html(_form_page())
        elif self.path == "/matrix":
            self._html(_operator_page())
        elif self.path == "/dashboard":
            self._html(_dash_page())
        elif self.path == "/events":
            self._sse()
        elif self.path == "/video-wait":
            self._html(_VIDEO_WAIT.encode("utf-8"))
        elif self.path == "/video-url":
            self._html(json.dumps({"url": _VIDEO_URL}).encode())
        else:
            self._html(b"not found", 404)

    def do_POST(self) -> None:  # noqa: N802
        if not self._local_request():
            self._html(b"forbidden", 403); return
        length = int(self.headers.get("Content-Length", 0))
        if self.path == "/matrix" and not 0 < length <= 4096:
            self._html(b"invalid matrix request", 400)
            return
        raw = self.rfile.read(length).decode("utf-8") if length else ""
        values = {k: v[0] for k, v in parse_qs(raw).items()}
        if self.path == "/matrix":
            wanted = f"http://{self.headers.get('Host', '')}"
            if self.headers.get("Origin") != wanted:
                self._html(b"matrix commands must be submitted from the local app", 403)
                return
            try:
                _operator_action(values)
            except ValueError as exc:
                self._html((_escape_operator(str(exc)) + ' <a href="/matrix">Back</a>').encode(), 409)
            except (OSError, RuntimeError):
                self._html(b"Matrix launch did not complete. Check diagnostics.", 500)
            else:
                self.send_response(303)
                self.send_header("Location", "/matrix")
                self.send_header("Content-Length", "0")
                self.end_headers()
            return
        if self.path == "/action":
            action = values.get("action")
            if action == "fir":
                _send_command({"action": "fir"})
            elif action == "trace_mark":
                _send_command({"action": "trace_mark"})
            elif action == "reconnect":
                threading.Thread(target=_reconnect, daemon=True).start()
            elif action == "session_choice":
                _set_session_choice(values.get("choice", "share"))
            self._html(b"ok")
            return
        if self.path == "/session-choice":
            # iss (the child) blocks here until the user answers the modal.
            console_user = values.get("console_user", "")
            _CHOICE_EVENT.clear()
            _emit("session_choice", {"console_user": console_user})
            got = _CHOICE_EVENT.wait(timeout=50)
            self._html((_CHOICE_RESULT if got else "share").encode())
            return
        try:
            LaunchMatrix.parse(values)
            _local_view_args(values)
        except ValueError as exc:
            from html import escape
            self._html(("<html><p>"+escape(str(exc))+"</p><a href='/new'>Back to test settings</a></html>").encode(),400)
            return
        values=_normalize_viewer_choice(values)
        _persist_workspace(values)
        global _VIDEO_URL
        _VIDEO_URL = None   # clear the prior session's URL so the waiting tab waits for THIS one
        # The video page auto-opens in the SAME browser as this connect form,
        # so the connect request's User-Agent tells us whether the viewer is
        # Safari — which needs the cert keychain-trusted (WebKit has no
        # serverCertificateHashes). Auto-enable it; the install is idempotent
        # (no prompt once trusted), so no checkbox is needed.
        if _browser_is_safari(self.headers.get("User-Agent", "")):
            values.setdefault("safari", "on")
        threading.Thread(target=_launch, args=(values,), daemon=True).start()
        self._html(_dash_page())

    def _sse(self) -> None:
        q = _DiagnosticSubscriber()
        with _LOCK:
            with _SUBSCRIBERS_LOCK:
                busy = len(_SUBSCRIBERS) >= 8
                if not busy:
                    backlog = list(_LOG)
                    state, hello, latest = dict(_STATE), dict(_HELLO), dict(_LATEST)
                    video_url = _VIDEO_URL
                    _SUBSCRIBERS.append(q)
        if busy:
            self._html(b"Diagnostics subscribers busy; retry later.", 503)
            return
        try:
            self.connection.settimeout(5.0)
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "keep-alive")
            self.end_headers()
            self._event("status", state)
            if hello:
                self._event("hello", hello)
            if latest:
                self._event("snapshot", latest)
            if video_url:
                self._event("video_url", {"url": video_url})
            for line in backlog:
                self._event("log", line)
            while True:
                item = q.get(timeout=10)
                if item is None:
                    # Detect disconnected idle clients instead of retaining them forever.
                    self.wfile.write(b": keepalive\n\n")
                    self.wfile.flush()
                    continue
                self._event(*item)
        except (OSError, ValueError):
            pass
        finally:
            with _SUBSCRIBERS_LOCK:
                try:
                    _SUBSCRIBERS.remove(q)
                except ValueError:
                    pass
            self.close_connection = True

    def _event(self, kind: str, payload) -> None:
        self.wfile.write(f"event: {kind}\ndata: {json.dumps(payload)}\n\n".encode())
        self.wfile.flush()

    def log_message(self, *_a) -> None:  # quiet
        pass


def main(*, app_window: bool = False, open_browser: bool = True) -> int:
    global _GUI_PORT
    # Probe decoder hardware once, now, in the background — so the connect form's
    # dropdown reflects real availability and the session doesn't re-probe at
    # stream start (the "hevc444 probe: unavailable" log noise).
    threading.Thread(target=_warm_decoder_probe, daemon=True).start()
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    _GUI_PORT = server.server_address[1]
    url = f"http://127.0.0.1:{_GUI_PORT}/"
    print(f"iShareScreen → {url}", flush=True)
    if open_browser:
        from isharescreen.launcher import open_app_window
        if not app_window or not open_app_window(url):
            webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        _kill_current()
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

