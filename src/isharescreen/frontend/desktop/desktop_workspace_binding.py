# SPDX-License-Identifier: AGPL-3.0-or-later
"""Opt-in display-only bridge from an existing desktop renderer owner.

No connection creation, capture, input forwarding or remote actions.
The ordinary desktop remains the only interactive viewer.
"""
from .native_workspace_host import WorkspaceHost, show
from .workspace_owner_set import WorkspaceOwnerSet


class DesktopWorkspaceBinding:
    def __init__(self, adapter, device, source, crop, *, visible=True):
        frames = source.current
        if not frames.has_frame:
            raise ValueError("No decoded presentation")
        self.source = source
        self.crops = {"full": None}
        if crop is not None:
            self.crops["primary"] = crop
        slots = tuple((k, "Full canvas" if k == "full" else "Primary view") for k in self.crops)
        self.host = WorkspaceHost(adapter, device, visible=False, readonly=True, slots=slots)
        try:
            if self.host.surface.format != frames.renderer._surface_format:
                raise ValueError("Native presentation format mismatch")
            self.owner_set = WorkspaceOwnerSet(self.host, (("desktop", source, self.crops),))
            if visible:
                show(self.host.hwnd, 5)
        except BaseException:
            self.host.close()
            raise

    def poll(self):
        return self.host.poll()

    def update(self, crop):
        return self.owner_set.update("desktop", {k: None if k == "full" else crop
                                                for k in self.crops})

    def close(self):
        self.host.close()

