# SPDX-License-Identifier: AGPL-3.0-or-later
"""Owner-scoped bindings for the native local presentation workspace.

An owner supplies already-decoded PresentationSource objects. This does not
create a session, send input, or attach a remote process.
"""
from .presentation_frames import PresentationSource


class WorkspaceOwnerSet:
    def __init__(self, host, owners):
        # owners: sequence of (owner identity, PresentationSource, {slot: crop})
        if host.sources or host.view_reopener is not None:
            raise ValueError("Workspace already bound")
        self.host = host
        self.owners = {}
        self.slots = {}
        renderers = set()
        for key, source, crops in owners:
            if not isinstance(key, str) or not key or key in self.owners or not isinstance(source, PresentationSource):
                raise ValueError("Invalid or duplicate owner")
            if any(item[0] is source for item in self.owners.values()):
                raise ValueError("Source already owned")
            frames = source.current
            if not frames.has_frame or id(frames.renderer) in renderers or not crops:
                raise ValueError("Unavailable or conflicting presentation")
            for slot, crop in crops.items():
                if slot not in host.labels or slot in self.slots:
                    raise ValueError("Invalid or conflicting slot")
                host._validate_crop(crop, frames.renderer)
                self.slots[slot] = key
            if frames.renderer._surface_format != host.surface.format:
                raise ValueError("Incompatible presentation format")
            renderers.add(id(frames.renderer))
            self.owners[key] = (source, frames, dict(crops), frames.revision)
        if set(self.slots) != set(host.labels):
            raise ValueError("Incomplete workspace ownership")
        for source, frames, crops, revision in self.owners.values():
            for slot, crop in crops.items():
                host.put_source(slot, source, crop=crop)
        host.view_reopener = self.reopen

    def reopen(self, slot):
        key = self.slots.get(slot)
        if key is None or not self.host.hwnd or slot in self.host.sources:
            return False
        source, frames, crops, _ = self.owners[key]
        if source.current is not frames or not frames.has_frame:
            return False
        crop = crops[slot]
        if slot == "primary" and crop is None:
            return False
        self.host.put_source(slot, source, crop=crop)
        return True

    def update(self, key, crops):
        if not self.host.hwnd:
            return False
        source, old_frames, old_crops, revision = self.owners[key]
        if set(crops) != set(old_crops):
            raise ValueError("Owner slot scope changed")
        frames = source.current
        if not frames.has_frame:
            if frames is not old_frames and self.host.active in old_crops:
                self.host.redraw()
            return True
        if any(other != key and (entry[1].renderer is frames.renderer or
               entry[0].current.renderer is frames.renderer)
               for other, entry in self.owners.items()):
            raise ValueError("Renderer already owned")
        if frames.renderer._surface_format != self.host.surface.format:
            raise ValueError("Incompatible presentation format")
        for crop in crops.values():
            self.host._validate_crop(crop, frames.renderer)
        opened = {slot: crops[slot] for slot in old_crops if slot in self.host.sources}
        for slot, crop in opened.items():
            if slot == "primary" and crop is None:
                raise ValueError("Primary view scope no longer available")
            self.host._validate_crop(crop, frames.renderer)
        if frames is not old_frames:
            if opened:
                self.host.rebind_source(source, old_frames.ticket, opened)
        else:
            if any(opened[slot] != old_crops[slot] for slot in opened):
                raise ValueError("Open view scope changed")
            active = self.host.active
            if frames.revision != revision and active in opened:
                self.host.refresh_presentation(active, self.host.presentation_ticket(active))
        self.owners[key] = (source, frames, dict(crops), frames.revision)
        return True

