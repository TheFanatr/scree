"""Bounded one-case operator for iSS; no clock-driven reconnect or capture."""
from dataclasses import dataclass
import secrets
import time

PRESETS = {
    "qsv150": ("150 ms / ACK on", 150, True),
    "qsv300": ("300 ms / ACK on", 300, True),
    "qsv300_noack": ("300 ms / ACK off", 300, False),
    "qsv50": ("50 ms / ACK on (stress)", 50, True),
}
SESSION_SECONDS = 600
MAX_CASES = 5

@dataclass
class Operator:
    token: str = ""
    deadline: float = 0
    remaining: int = 0
    bound: int = 0

    def disarm(self):
        self.token = ""
        self.deadline = 0
        self.remaining = 0
        self.bound = 0

    def arm(self, generation, now=None):
        self.token = secrets.token_urlsafe(24)
        self.deadline = (time.monotonic() if now is None else now) + SESSION_SECONDS
        self.remaining = MAX_CASES
        self.bound = generation

    def ready(self, generation, now=None):
        t = time.monotonic() if now is None else now
        return bool(self.token and self.remaining and self.bound == generation and t < self.deadline)

    def select(self, generation, token, case, prior, now=None):
        if not isinstance(token, str) or not token.isascii() or not self.ready(generation, now) or not secrets.compare_digest(self.token, token):
            raise ValueError("Operator is not armed for this connection.")
        if case not in PRESETS:
            raise ValueError("Choose one of the local policy cases.")
        _, queue_ms, ack = PRESETS[case]
        if ack and prior.get("ltr_negotiated") is not True:
            raise ValueError("The existing session did not negotiate LTR.")
        self.remaining -= 1
        self.token = secrets.token_urlsafe(24)
        return dict(action="matrix-policy", queue_ms=queue_ms, ack=ack,
                    revision=prior["revision"])
