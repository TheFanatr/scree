"""Local executable dispatch and optional system-browser app window."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys


def session_command() -> list[str]:
    """Frozen executables route --host through their own existing CLI entry."""
    if '__compiled__' in globals():
        # Nuitka onefile uses a temporary python.exe in sys.executable.
        # argv[0] is the outer single-file launcher, including child dispatch.
        return [os.path.abspath(sys.argv[0])]
    if getattr(sys, 'frozen', False):
        return [sys.executable]
    return [sys.executable, '-m', 'isharescreen.cli']


def find_app_browser() -> str | None:
    for name in ('google-chrome', 'chromium', 'chromium-browser', 'msedge'):
        executable = shutil.which(name)
        if executable:
            return executable
    candidates = []
    if sys.platform == 'darwin':
        candidates = [Path('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'),
                      Path('/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge')]
    elif sys.platform == 'win32':
        for key in ('PROGRAMFILES', 'PROGRAMFILES(X86)', 'LOCALAPPDATA'):
            root = os.environ.get(key)
            if root:
                candidates += [Path(root) / 'Microsoft/Edge/Application/msedge.exe',
                               Path(root) / 'Google/Chrome/Application/chrome.exe']
    return next((str(p) for p in candidates if p.is_file()), None)


def open_app_window(url: str) -> bool:
    executable = find_app_browser()
    if executable is None:
        return False
    env = dict(os.environ)
    if getattr(sys, 'frozen', False) and sys.platform.startswith('linux'):
        # A system browser must not inherit the frozen Python library path.
        original = env.pop('LD_LIBRARY_PATH_ORIG', None)
        if original is None:
            env.pop('LD_LIBRARY_PATH', None)
        else:
            env['LD_LIBRARY_PATH'] = original
    try:
        subprocess.Popen([executable, '--app=' + url, '--new-window'], env=env)
    except OSError:
        return False
    return True
