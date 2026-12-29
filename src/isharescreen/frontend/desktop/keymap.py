"""Translation tables: glfw input codes → wire-format codes.

GLFW reports physical keys (`GLFW_KEY_*`) and platform mouse buttons.
The host's RFB handler expects X11 keysyms for keys (`0xff08` =
Backspace, etc.) and Apple's non-standard pointer-button bitmask for
mouse (bit 1 = right, bit 2 = middle — see `protocol.rfb.BTN_*`).

Key events are split between two callbacks:
  * `set_key_callback`  — reports physical key + modifiers; we use it
                          for special keys (arrows, function, modifiers)
  * `set_char_callback` — reports the typed Unicode codepoint with the
                          user's current keyboard layout already
                          applied; we use it for printable characters
                          so AZERTY / Dvorak / Shift behave correctly.
"""
from __future__ import annotations

import glfw

from ...proxy.protocol.rfb import BTN_LEFT, BTN_MIDDLE, BTN_RIGHT


# Physical glfw key code → X11 keysym. Only special / non-printable
# keys belong here; printable ASCII is routed through char_callback so
# the user's keyboard layout is honoured.
GLFW_KEY_TO_X11: dict[int, int] = {
    glfw.KEY_ESCAPE:        0xff1b,
    glfw.KEY_TAB:           0xff09,
    glfw.KEY_BACKSPACE:     0xff08,
    glfw.KEY_ENTER:         0xff0d,
    glfw.KEY_DELETE:        0xffff,
    glfw.KEY_INSERT:        0xff63,
    glfw.KEY_HOME:          0xff50,
    glfw.KEY_END:           0xff57,
    glfw.KEY_PAGE_UP:       0xff55,
    glfw.KEY_PAGE_DOWN:     0xff56,
    glfw.KEY_LEFT:          0xff51,
    glfw.KEY_UP:            0xff52,
    glfw.KEY_RIGHT:         0xff53,
    glfw.KEY_DOWN:          0xff54,
    glfw.KEY_LEFT_SHIFT:    0xffe1,
    glfw.KEY_RIGHT_SHIFT:   0xffe2,
    glfw.KEY_LEFT_CONTROL:  0xffe3,
    glfw.KEY_RIGHT_CONTROL: 0xffe4,
    glfw.KEY_LEFT_ALT:      0xffe9,
    glfw.KEY_RIGHT_ALT:     0xffea,
    glfw.KEY_LEFT_SUPER:    0xffeb,
    glfw.KEY_RIGHT_SUPER:   0xffec,
    glfw.KEY_CAPS_LOCK:     0xffe5,
    glfw.KEY_F1: 0xffbe, glfw.KEY_F2: 0xffbf, glfw.KEY_F3: 0xffc0,
    glfw.KEY_F4: 0xffc1, glfw.KEY_F5: 0xffc2, glfw.KEY_F6: 0xffc3,
    glfw.KEY_F7: 0xffc4, glfw.KEY_F8: 0xffc5, glfw.KEY_F9: 0xffc6,
    glfw.KEY_F10: 0xffc7, glfw.KEY_F11: 0xffc8, glfw.KEY_F12: 0xffc9,
    # Space is intentionally NOT here — letting `on_key` send it would
    # duplicate every spacebar press because `on_char` also fires for
    # the space character. The modifier-held branch in `on_key`
    # synthesises space when a modifier is down (Ctrl+Space, etc),
    # since `on_char` doesn't fire under a modifier.
}


def glfw_button_to_rfb_bit(glfw_button: int) -> int:
    """Translate a glfw mouse-button code to Apple's RFB pointer-mask
    bit. Returns 0 for unsupported buttons (extras 4 + 5)."""
    if glfw_button == glfw.MOUSE_BUTTON_LEFT:
        return BTN_LEFT
    if glfw_button == glfw.MOUSE_BUTTON_RIGHT:
        return BTN_RIGHT
    if glfw_button == glfw.MOUSE_BUTTON_MIDDLE:
        return BTN_MIDDLE
    return 0


class GlfwKeyEdges:
    """Balance only physical presses forwarded by this viewer.

    GLFW modifiers reflect the *current* event, not the originating press.
    Keep the original wire keysym for repeat/up; never forward a synthetic
    focus-loss key-up twice. Character input remains layout-driven.
    """
    def __init__(self, ctrl_as_cmd: bool = False):
        self.ctrl_as_cmd = ctrl_as_cmd
        self.held: dict[int, int] = {}

    def event(self, send, key, action, mods):
        if action == glfw.RELEASE:
            ks = self.held.pop(key, 0)
            if ks and ks not in self.held.values():
                send(False, ks)
            return
        if action not in (glfw.PRESS, glfw.REPEAT):
            return
        ks = self.held.get(key, 0)
        if not ks:
            if action == glfw.REPEAT:
                return
            if self.ctrl_as_cmd and key in (glfw.KEY_LEFT_CONTROL, glfw.KEY_RIGHT_CONTROL):
                ks = 0xffeb if key == glfw.KEY_LEFT_CONTROL else 0xffec
            else:
                ks = GLFW_KEY_TO_X11.get(key, 0)
            if not ks and mods & (glfw.MOD_CONTROL | glfw.MOD_SUPER | glfw.MOD_ALT):
                if glfw.KEY_A <= key <= glfw.KEY_Z:
                    ks = ord("a") + key - glfw.KEY_A
                elif glfw.KEY_0 <= key <= glfw.KEY_9:
                    ks = ord("0") + key - glfw.KEY_0
                elif key == glfw.KEY_SPACE:
                    ks = ord(" ")
            if not ks:
                return
            self.held[key] = ks
        send(True, ks)

    def release(self, send):
        """Release our own forwarded keys in reverse order on focus loss/close."""
        held = tuple(dict.fromkeys(reversed(tuple(self.held.values()))))
        self.held.clear()
        # A failed/uncertain socket write is not a remote acknowledgement.
        # InputController already records it; do not retransmit encrypted bytes.
        for ks in held:
            send(False, ks)


__all__ = ["GLFW_KEY_TO_X11", "glfw_button_to_rfb_bit", "GlfwKeyEdges"]
