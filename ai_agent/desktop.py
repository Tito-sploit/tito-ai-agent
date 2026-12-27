"""Desktop control on an X11 session: list windows, focus one, tile windows.

Only fixed wmctrl and xdotool calls are made here, never a shell, so a
command string cannot inject extra commands.
"""
import os
import subprocess

LAYOUTS = {"full": 1, "halves": 2, "quads": 4}


def _run(argv):
    return subprocess.run(argv, capture_output=True, text=True, timeout=15)


def _session_problem():
    if not os.environ.get("DISPLAY"):
        return "no DISPLAY set: the service unit needs Environment=DISPLAY=:0"
    if os.environ.get("XDG_SESSION_TYPE") == "wayland":
        return "Wayland session: these tools need an X11 session"
    return None


def list_windows():
    windows = []
    for line in _run(["wmctrl", "-l"]).stdout.splitlines():
        parts = line.split(None, 3)  # id, desktop, host, title
        if len(parts) == 4:
            windows.append({"id": parts[0], "title": parts[3]})
    return windows


def find(name):
    name = name.lower()
    for window in list_windows():
        if name in window["title"].lower():
            return window
    return None


def screen_size():
    width, height = _run(["xdotool", "getdisplaygeometry"]).stdout.split()
    return int(width), int(height)


def layout_rects(layout, count, width, height):
    """Return one (x, y, w, h) rectangle per window, or None if the layout doesn't fit."""
    if layout not in LAYOUTS or count < 1 or count > LAYOUTS[layout]:
        return None
    half_w, half_h = width // 2, height // 2
    if layout == "full":
        return [(0, 0, width, height)]
    if layout == "halves":
        return [(0, 0, half_w, height), (half_w, 0, width - half_w, height)][:count]
    cells = [(0, 0), (half_w, 0), (0, half_h), (half_w, half_h)]
    return [(x, y, half_w if x == 0 else width - half_w,
             half_h if y == 0 else height - half_h) for x, y in cells][:count]


def _place(window_id, x, y, w, h):
    _run(["wmctrl", "-i", "-r", window_id, "-b", "remove,maximized_vert,maximized_horz"])
    _run(["wmctrl", "-i", "-r", window_id, "-e", f"0,{x},{y},{w},{h}"])


def tile(args):
    if len(args) < 2:
        return {"error": "usage: desktop tile full|halves|quads <window name>..."}
    layout, names = args[0], args[1:]
    windows = []
    for name in names:
        window = find(name)
        if window is None:
            return {"error": f"no open window matches '{name}'"}
        windows.append(window)
    width, height = screen_size()
    rects = layout_rects(layout, len(windows), width, height)
    if rects is None:
        return {"error": f"layout '{layout}' does not fit {len(windows)} windows"}
    for window, (x, y, w, h) in zip(windows, rects):
        _place(window["id"], x, y, w, h)
    return {"layout": layout, "tiled": [w["title"] for w in windows]}


def dispatch(args):
    """Entry point for `desktop ...` commands. Returns a result dict."""
    problem = _session_problem()
    if problem:
        return {"error": problem}
    if not args:
        return {"error": "usage: desktop list | focus <name> | tile <layout> <name>..."}
    action, rest = args[0], args[1:]
    try:
        if action == "list":
            return {"windows": [w["title"] for w in list_windows()]}
        if action == "focus" and rest:
            window = find(rest[0])
            if window is None:
                return {"error": f"no open window matches '{rest[0]}'"}
            _run(["wmctrl", "-i", "-a", window["id"]])
            return {"focused": window["title"]}
        if action == "tile":
            return tile(rest)
        return {"error": f"unknown desktop action: {action}"}
    except FileNotFoundError as exc:
        return {"error": f"missing tool {exc.filename}: sudo apt install -y wmctrl xdotool"}
