"""Bounded observation of recent authenticated receiver stream identities.
No packet contents, credentials, wire changes, or active-session changes.
"""
from collections import OrderedDict, deque

class RecentStreamEvidence:
    def __init__(self, *, horizon: float, minimum: int, capacity: int=64):
        if horizon <= 0 or minimum < 1 or capacity < 1:
            raise ValueError("invalid bounded history")
        self.horizon, self.minimum, self.capacity = horizon, minimum, capacity
        self._rows = OrderedDict()

    def observe(self, identity: int, now: float) -> None:
        entries = self._rows.pop(identity, deque(maxlen=self.minimum))
        entries.append(now)
        self._rows[identity] = entries
        while len(self._rows) > self.capacity:
            self._rows.popitem(last=False)

    def qualifies(self, identity: int, now: float) -> bool:
        history = self._rows.get(identity)
        return bool(history and len(history) == self.minimum and 0 <= now-history[0] <= self.horizon)

    def discard(self, identities) -> None:
        for identity in identities:
            self._rows.pop(identity, None)
