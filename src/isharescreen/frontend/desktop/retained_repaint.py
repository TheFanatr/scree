"""Coalesced native refresh demand for the manual GLFW render loop.

No network, session changes or input ownership. Draw requests remain pending
when a surface cannot paint. A request is acknowledged only by its own draw
callback's submission, not by a force_draw return or physical scan-out claim.
"""
class RetainedRepaint:
    def __init__(self):
        self.requested = 0
        self.submitted = 0
        self.last_attempt = float("-inf")

    def request(self):
        self.requested += 1

    def due(self, *, has_frame, drawable, now):
        return (has_frame and drawable and self.requested != self.submitted
                and now - self.last_attempt >= 0.05)

    def attempt(self, now):
        self.last_attempt = now
        return self.requested

    def acknowledge_submission(self, revision):
        # Requests arriving from within the draw callback are not lost.
        if self.submitted <= revision <= self.requested:
            self.submitted = revision


def bind_refresh_and_focus(glfw, win, repaint, focus_callback, note=lambda *_: None):
    """Retain rendercanvas's refresh/focus scheduling, then latch manual demand."""
    prior_refresh = None
    def refresh(w):
        repaint.request()
        note("window_refresh")
        if prior_refresh is not None:
            prior_refresh(w)
    prior_refresh = glfw.set_window_refresh_callback(win, refresh)
    prior_focus = None
    def focus(w, focused):
        repaint.request()
        note("window_focus", int(bool(focused)))
        try:
            if prior_focus is not None:
                prior_focus(w, focused)
        finally:
            focus_callback(w, focused)
    prior_focus = glfw.set_window_focus_callback(win, focus)
    prior_iconify = None
    def iconify(w, hidden):
        repaint.request()
        note("window_iconify", int(bool(hidden)))
        if prior_iconify is not None:
            prior_iconify(w, hidden)
    prior_iconify = glfw.set_window_iconify_callback(win, iconify)


def drawable(glfw, win):
    w,h = glfw.get_framebuffer_size(win)
    return w > 0 and h > 0 and bool(glfw.get_window_attrib(win,glfw.VISIBLE)) and not glfw.get_window_attrib(win,glfw.ICONIFIED)
