"""Small helpers for diagnostic episodes; no I/O, clocks supplied by owner."""
from dataclasses import dataclass


@dataclass
class DrainEvidence:
    """A burst of actual work, not queue-size samples taken after a purge."""
    since: float | None = None
    peak: int = 0
    completed: int = 0
    episodes: int = 0

    def pending(self, now: float, depth: int) -> None:
        if self.since is None and depth >= 2:
            self.since = now
        if self.since is not None:
            self.peak = max(self.peak, depth)

    def finish(self, now: float, outcome: str, discarded: int = 0):
        if self.since is None:
            return None
        self.episodes += 1
        result = (self.episodes, outcome, (now-self.since)*1000,
                  self.peak, self.completed, discarded)
        self.since = None
        self.peak = self.completed = 0
        return result


@dataclass
class VideoSilenceProbe:
    """Only a known broken video chain authorizes a probe during silence.

    TCP freshness is positive evidence, not absence of a disconnect callback.
    Callers own wire emission and reconnection; this emits one intent per
    episode and does not claim a wire write or encoder reply.
    """
    phase: str = "observing"
    sent_at: float | None = None
    generation: int | None = None
    started_at: float | None = None

    def tick(self, now: float, video_at: float, tcp_at: float,
             generation: int | None) -> str:
        if generation is None:
            self.phase = "observing"
            self.sent_at = self.started_at = self.generation = None
            return self.phase
        # Another decoder generation alone is not proof that another
        # video episode started. Raw packets after this episode began
        # (or explicit decoder recovery above) re-arm it.
        if self.started_at is not None and video_at > self.started_at:
            self.phase = "observing"
            self.sent_at = self.started_at = None
        self.generation = generation
        if not video_at or now - video_at < 1.5:
            self.phase = 'observing'
            return self.phase
        if not tcp_at or now - tcp_at > 5:
            self.phase = "control-unconfirmed"
            return self.phase
        if self.sent_at is not None:
            self.phase = ("reconnect-needed" if now - self.sent_at >= 1
                          else "waiting-for-video")
            return self.phase
        if self.started_at is None:
            self.started_at = now
            self.phase = "probe"
        elif now - self.started_at >= 1:
            self.phase = "probe-unavailable"
        else:
            self.phase = "probe"
        return self.phase

    def mark_sent(self, now: float) -> None:
        self.sent_at = now
        self.phase = "waiting-for-video"
