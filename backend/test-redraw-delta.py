# SPDX-License-Identifier: AGPL-3.0-or-later
import sys, pathlib, json, inspect
import isharescreen
expected=pathlib.Path(sys.argv[1]).resolve()
assert pathlib.Path(isharescreen.__file__).resolve().is_relative_to(expected)
from isharescreen.frontend.desktop.native_workspace_host import WorkspaceHost
from isharescreen.frontend.desktop.generated_workspace_shell import main
original=WorkspaceHost.redraw
trace=[]
def observe(self):
    frame=inspect.currentframe().f_back
    trace.append({"active":self.active,"caller":frame.f_code.co_name,"module":pathlib.Path(frame.f_code.co_filename).name})
    return original(self)
WorkspaceHost.redraw=observe
assert main(test=True)==0
print(json.dumps({"trace":trace,"blank_update_paints":sum(x["active"] is None and x["caller"]=="update" for x in trace),"total_paints":len(trace),"active_paints":sum(x["active"] is not None for x in trace)}))

