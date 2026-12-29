"""Windows Nuitka-onefile lifecycle guard; never terminates another process."""
from __future__ import annotations

import atexit
import os
import sys
import threading

_guard = None
_guard_lock = threading.Lock()


class _WindowsAPI:
    def __init__(self):
        import ctypes as c
        from ctypes import wintypes as w
        self.c = c
        self.w = w
        self.k = c.WinDLL('kernel32', use_last_error=True)
        signatures = {
            'OpenProcess': ([w.DWORD, w.BOOL, w.DWORD], w.HANDLE),
            'QueryFullProcessImageNameW': ([w.HANDLE, w.DWORD, w.LPWSTR, c.POINTER(w.DWORD)], w.BOOL),
            'GetProcessTimes': ([w.HANDLE, c.POINTER(w.FILETIME), c.POINTER(w.FILETIME), c.POINTER(w.FILETIME), c.POINTER(w.FILETIME)], w.BOOL),
            'GetCurrentProcess': ([], w.HANDLE),
            'WaitForSingleObject': ([w.HANDLE, w.DWORD], w.DWORD),
            'CloseHandle': ([w.HANDLE], w.BOOL),
        }
        for name, (args, result) in signatures.items():
            function = getattr(self.k, name)
            function.argtypes = args
            function.restype = result

    def open(self, pid):
        # SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION, no termination rights.
        handle = self.k.OpenProcess(0x100000 | 0x1000, False, pid)
        if not handle:
            raise self.c.WinError(self.c.get_last_error())
        return handle

    def image(self, handle):
        size = self.w.DWORD(32768)
        buffer = self.c.create_unicode_buffer(size.value)
        if not self.k.QueryFullProcessImageNameW(handle, 0, buffer, self.c.byref(size)):
            raise self.c.WinError(self.c.get_last_error())
        return buffer.value

    def created(self, handle):
        values = [self.w.FILETIME() for _ in range(4)]
        if not self.k.GetProcessTimes(handle, *(self.c.byref(v) for v in values)):
            raise self.c.WinError(self.c.get_last_error())
        return (values[0].dwHighDateTime << 32) | values[0].dwLowDateTime

    def current_created(self):
        return self.created(self.k.GetCurrentProcess())

    def wait(self, handle, milliseconds):
        return self.k.WaitForSingleObject(handle, milliseconds)

    def close(self, handle):
        self.k.CloseHandle(handle)


def _verified_handle(api, raw_pid, expected_executable):
    """Fail closed on missing identity, access errors, and stale/reused PID data."""
    if not isinstance(raw_pid, str) or not raw_pid.isascii() or not raw_pid.isdecimal():
        return None
    try:
        pid = int(raw_pid)
    except ValueError:
        return None
    if pid <= 0 or pid > 0xffffffff or pid == os.getpid() or not expected_executable:
        return None
    handle = None
    try:
        handle = api.open(pid)
        # A handle pins the process object, not merely its reusable PID. The
        # timestamp check also rejects reuse after this child was created.
        if api.created(handle) > api.current_created():
            return None
        if not os.path.samefile(api.image(handle), os.path.abspath(expected_executable)):
            return None
        verified, handle = handle, None
        return verified
    except (OSError, ValueError):
        return None
    finally:
        if handle is not None:
            api.close(handle)


def _watch(api, handle, stopping, exit_process):
    try:
        while not stopping.is_set():
            status = api.wait(handle, 250)
            if status == 0:  # WAIT_OBJECT_0: the verified parent has exited.
                if not stopping.is_set():
                    exit_process(1)  # production uses os._exit: this process only
                return
            if status != 258:  # WAIT_TIMEOUT; failures must not imply parent death
                return
    finally:
        api.close(handle)


class _Guard:
    def __init__(self, api, handle):
        try:
            self.stopping = threading.Event()
            self.thread = threading.Thread(target=_watch,
                args=(api, handle, self.stopping, os._exit),
                name='nuitka-parent-watchdog', daemon=True)
            self.thread.start()
        except BaseException:
            api.close(handle)
            raise

    def stop(self):
        self.stopping.set()
        # The waiter owns/ closes the handle, avoiding close-during-wait races.
        if self.thread is not threading.current_thread():
            self.thread.join(timeout=1)


def install_parent_death_watchdog() -> bool:
    """Monitor a verified Windows onefile supervisor, or refuse startup.

    False means inapplicable (source, PyInstaller, non-Windows, non-onefile).
    A compiled Windows onefile application must not continue without verified
    monitoring. Verification failures abort only this process, never the PID
    named in metadata. This begins after Nuitka's own bootstrap validation.
    """
    global _guard
    if sys.platform != 'win32' or not getattr(globals().get('__compiled__'), 'onefile', False):
        return False
    with _guard_lock:
        if _guard is not None:
            return True
        api = None
        handle = None
        guard = None
        try:
            api = _WindowsAPI()
            handle = _verified_handle(api, os.environ.get('NUITKA_ONEFILE_PARENT'),
                                      sys.argv[0] if sys.argv else '')
            if handle is None:
                raise SystemExit('iShareScreen startup refused: cannot verify onefile supervisor')
            # A verified but already-dead supervisor must not permit app startup.
            if api.wait(handle, 0) != 258:  # WAIT_TIMEOUT means still running
                raise SystemExit('iShareScreen startup refused: onefile supervisor is not live')
            owned_handle, handle = handle, None
            # _Guard owns the handle from this point, including constructor failure.
            guard = _Guard(api, owned_handle)
            atexit.register(guard.stop)
            _guard = guard
            return True
        except Exception as error:
            if guard is not None:
                guard.stop()
            raise SystemExit('iShareScreen startup refused: supervisor monitoring unavailable') from error
        finally:
            if handle is not None:
                api.close(handle)