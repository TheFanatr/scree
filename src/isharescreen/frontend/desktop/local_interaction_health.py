"""Finite local-view diagnostics. No key identities, coordinates, capture, I/O or input delivery."""
from dataclasses import dataclass
from typing import Literal

EventKind=Literal["poll","frame","pointer","keyboard","hook","focus","blur","focus-unknown","begin","end"]
@dataclass(frozen=True)
class Observation:
    state: str
    display: str
    focus: str
    pointer: str
    keyboard: str

class LocalInteractionHealth:
    def __init__(self):
        self.focused=None
        self.last_poll=None
        self.last_frame=None
        self.last_pointer=None
        self.last_keyboard=None
        self.last_hook=None
        self.started=None
        self.ended=None
        self.last_time=0.0
        self.pointer_observed=False
        self.keyboard_observed=False

    def note(self, kind: EventKind, now: float):
        if not isinstance(now,(int,float)) or not 0<=now<1e12 or now<self.last_time:
            return False
        if kind not in ("poll","frame","pointer","keyboard","hook","focus","blur","focus-unknown","begin","end"):
            return False
        self.last_time=now
        if kind=="focus": self.focused=True
        elif kind=="blur": self.focused=False
        elif kind=="focus-unknown": self.focused=None
        elif kind=="begin":
            if self.started is None or self.ended is not None:
                self.started=now;self.ended=None;self.pointer_observed=False;self.keyboard_observed=False
        elif kind=="end":
            if self.started is not None and self.ended is None: self.ended=now
        else:
            setattr(self,"last_"+kind,now)
            if self.started is not None and self.ended is None:
                if kind=="pointer": self.pointer_observed=True
                if kind=="keyboard": self.keyboard_observed=True
        return True

    def describe(self, now: float):
        if not 0<=now<1e12 or now<self.last_time:
            return Observation("unknown","unknown","unknown","unknown","unknown")
        frame=("recent" if self.last_frame is not None and now-self.last_frame<=2 else "not recently observed")
        focus=("focused" if self.focused is True else "unfocused" if self.focused is False else "unknown")
        pointer=keyboard="not tested"
        if self.started is None:
            state="not testing"
        else:
            pointer="observed locally" if self.pointer_observed else "not observed in test"
            keyboard="observed locally" if self.keyboard_observed else "not observed in test"
            if self.ended is not None: state="test ended"
            elif focus!="focused": state="viewer not focused"
            elif self.last_poll is None or now-self.last_poll>2: state="local event loop not recently observed"
            elif now-self.started<3: state="waiting for local interaction"
            else: state="test active; local observation only"
        return Observation(state,frame,focus,pointer,keyboard)

    def compact(self, now: float, write_observation=None, release_observation=None):
        """Read-only primary-view status, independent of transport delivery."""
        obs=self.describe(now)
        if obs.focus=="unknown":
            focus="focus ?"
        else:
            focus="focused" if obs.focus=="focused" else "unfocused"
        def age(t):
            if t is None or now<t or not 0<=now<1e12:
                return "—"
            elapsed=int(now-t)
            return f"{elapsed}s" if elapsed<60 else "60s+"
        if obs.state=="unknown":
            return "Local UI · unknown"
        write_labels={"not observed":"TX —","locally written":"TX local","write failed":"TX failed; reconnect","write fenced":"TX fenced; reconnect","write in progress":"TX pending","closed":"TX closed"}
        tx="TX unknown"
        if type(write_observation) is tuple and len(write_observation)==2 and type(write_observation[0]) is int and type(write_observation[1]) is str:
            tx=write_labels.get(write_observation[1],"TX unknown")
        release=""
        if (type(release_observation) is tuple and len(release_observation)==3
                and type(release_observation[0]) is int and type(release_observation[1]) is int
                and 0 < release_observation[1] <= release_observation[0]):
            release=f" · key-release locally uncertain {release_observation[1]}"
        return (f"Local UI · {focus} · {tx}{release} · tile {age(self.last_frame)} · "
                f"ptr {age(self.last_pointer)} · GLFW key {age(self.last_keyboard)} · Hook/cleanup {age(self.last_hook)}")