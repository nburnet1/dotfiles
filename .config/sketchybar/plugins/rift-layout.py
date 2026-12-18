"""Synchronize the active Rift workspaces, LG wings, and SketchyBar."""

import fcntl
import json
import os
from pathlib import Path
import select
import shutil
import signal
import subprocess
import sys
import time

LG = MACBOOK = None
WINGS = Path(__file__).resolve().parents[2] / "rift/wings.json"
STATE = Path.home() / ".local/state/dotfiles"
LABELS = {"bsp": "BSP", "stack": "STACK", "master_stack": "MASTER",
          "scrolling": "SCROLL", "traditional": "TILE", "floating": "FLOAT"}


def command(*args, timeout=3, **kwargs):
    # macOS Python 3.9 needs a resolved path and close_fds=False to use
    # posix_spawn instead of forking the signal-driven observer. Python's
    # wakeup pipe and layout lock are non-inheritable by default.
    executable = shutil.which(args[0])
    if not executable:
        raise FileNotFoundError(args[0])
    return subprocess.run([executable, *args[1:]], close_fds=False, check=True,
                          timeout=timeout, **kwargs)


def query(*args):
    output = command(*args, stdout=subprocess.PIPE).stdout
    if not output.strip():
        raise ValueError(f"No response from {' '.join(args)}")
    return json.loads(output)


def execute(*args):
    command("rift-cli", "execute", *args)


def bar(*args):
    command("sketchybar", *args)


def margins(displays, main):
    gaps = {}
    for display in displays:
        uuid = display["UUID"]
        top = 30 if display == main and uuid != MACBOOK else 0
        gaps[uuid] = {"outer": dict(top=top, bottom=0, left=0, right=0)}
    return gaps


def wing_margins(displays, gaps, workspaces):
    display = next((d for d in displays if d["UUID"] == LG), None)
    if not display:
        return {}
    settings = json.loads(WINGS.read_text())
    overrides = {}
    for workspace in workspaces:
        if not marker(workspace).exists():
            continue
        name = workspace["name"]
        custom = settings.get("workspaces", {}).get(name, {})
        widths = {key: custom.get(key, settings[key]) for key in ("left", "right")}
        if any(type(v) is not int or v < 0 for v in widths.values()):
            raise ValueError("Wing widths must be non-negative integers")
        if sum(widths.values()) >= display["frame"]["w"]:
            raise ValueError("Wings must leave room for the center")
        overrides[name] = {**gaps[LG]["outer"], **widths}
    return overrides


def marker(workspace):
    return STATE / ("rift-wing-" + str(workspace["index"]))


def column_members(workspace):
    # Old markers were empty. Only retain IDs still owned by this workspace.
    path = marker(workspace)
    saved = json.loads(path.read_text() or "{}") if path.exists() else {}
    live = [w["id"] for w in workspace["windows"]]
    return {side: [wid for wid in saved.get(side, []) if wid in live]
            for side in ("left", "right")}


def assign_tile(workspace, side):
    window = focused_window(workspace)
    if not window:
        raise ValueError("No focused window")
    wid = window["id"]
    columns = column_members(workspace)
    # A second press on the same side returns the tile to its center slot.
    returning = wid in columns[side] and not window["is_floating"]
    for members in columns.values():
        if wid in members:
            members.remove(wid)
    if not returning:
        columns[side].append(wid)
    if window["is_floating"]:
        # Migrate a previously floated wing window back into Rift's tile tree.
        active = next(w for w in query("rift-cli", "query", "workspaces") if w["is_focused"])
        current = focused_window(active)
        if not current or current["id"] != wid or not current["is_floating"]:
            raise ValueError("Focus or floating state changed")
        execute("window", "toggle-float")
    marker(workspace).write_text(json.dumps(columns))


def apply_margins(gaps, wings, lg, workspaces, action):
    current = query("rift-cli", "execute", "config", "get")["settings"]["layout"]["gaps"]
    if action in ("left", "right"):
        if "workspace_tiles" not in current:
            raise ValueError("Restart the tiled Rift Wings build")
        if not wings[lg["name"]][action]:
            raise ValueError("Wing width is zero")
        assign_tile(lg, action)
    if "workspace_tiles" in current:
        tiles = {}
        for workspace in workspaces:
            if workspace["name"] in wings:
                columns = column_members(workspace)
                if any(columns.values()):
                    tiles[workspace["name"]] = columns
        if current["workspace_tiles"] != tiles:
            execute("config", "set", "settings.layout.gaps.workspace_tiles", json.dumps(tiles))
    native = STATE / "rift-native"
    if "workspace_outer" in current:
        if not native.exists():
            native.touch()
        # Send every workspace at once. No config writes on workspace switches.
        desired = {LG: wings} if wings else {}
        if current["workspace_outer"] != desired:
            execute("config", "set", "settings.layout.gaps.workspace_outer", json.dumps(desired))
    else:
        # Stock 0.9.1 fallback while installing or rolling back the local build.
        native.unlink(missing_ok=True)
        if lg and lg["name"] in wings:
            gaps[LG]["outer"] = wings[lg["name"]]
    if {k: {"outer": v["outer"]} for k, v in current.get("per_display", {}).items()} != gaps:
        execute("config", "set", "settings.layout.gaps.per_display", json.dumps(gaps))


def focused_window(workspace):
    return next((w for w in workspace["windows"] if w["is_focused"]), None)


def sync_border(focus, refresh):
    state = STATE / "rift-border"
    desired = "enable" if focus and len(focus["windows"]) > 1 else "disable"
    try:
        if state.exists() and state.read_text() == desired:
            if not refresh or desired == "enable":
                return
            # A theme reload or service restart restores the default (enabled).
            config = command("riftborders", "config", stdout=subprocess.PIPE,
                             text=True, stderr=subprocess.DEVNULL, timeout=1).stdout
            if "enabled: false" in config:
                return
        command("riftborders", desired, timeout=1,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        state.write_text(desired)
    except (OSError, subprocess.SubprocessError):
        # Borders are optional; keep layout shortcuts working without the service.
        pass


def workspace_updates(workspaces, focus, label, previous, icons):
    # Use the existing generated shell lookup once per batch of unfamiliar apps.
    rows = {ws["name"]: (ws == focus, tuple(w["app_name"] for w in ws["windows"]
                                            if w.get("app_name"))[:3]) for ws in workspaces}
    missing = sorted({app for _, names in rows.values() for app in names if app not in icons})
    if missing:
        lookup = Path(__file__).with_name("icon_map.sh")
        result = command("/bin/bash", str(lookup), *missing, stdout=subprocess.PIPE, text=True).stdout
        icons.update(zip(missing, result.rstrip("\n").split(" ")))
    args = []
    for name, (selected, names) in rows.items():
        if previous.get(name) == rows[name]:
            continue
        args.extend(["--set", f"space.{name}"])
        if not names and not selected:
            args.append("drawing=off")
            continue
        flag = "on" if selected else "off"
        bg = os.environ["WORKSPACE_ACTIVE_BG"] if selected else "0x00000000"
        edge = bg if selected else os.environ["SUBTLE_COLOR"]
        args.extend(["drawing=on", f"icon.highlight={flag}", f"label.highlight={flag}",
                     "label=" + "".join(icons.get(app, "") for app in names),
                     "background.drawing=on", f"background.color={bg}",
                     f"background.border_color={edge}", f"background.border_width={2 if selected else 1}"])
    if previous.get("_layout") != label:
        args.extend(["--set", "rift.layout", f"label={label}"])
    if args:
        bar(*args)
        previous.update(rows, _layout=label)


def sync(action, refresh=True, previous=None, icons=None):
    global LG, MACBOOK
    screens = query("rift-cli", "query", "displays")
    LG = next((d["uuid"] for d in screens if d.get("name") == "LG ULTRAWIDE"), None)
    MACBOOK = next((d["uuid"] for d in screens if d.get("name", "").startswith("Built-in")), None)
    refresh = refresh or not (STATE / "rift-native").exists()
    if refresh:
        displays = query("sketchybar", "--query", "displays")
        main = next(d for d in displays if d["frame"]["x"] == d["frame"]["y"] == 0)
    workspaces = query("rift-cli", "query", "workspaces")
    active = [w for w in workspaces if w["is_active"]]
    focus = next((w for w in active if w["is_focused"]), None)
    lg = next((w for w in active if w["display_uuid"] == LG), None)
    sync_border(focus, refresh)
    if not focus:
        return

    legacy = STATE / "lg-centered"
    if legacy.exists() and lg:
        marker(lg).touch()
        legacy.unlink()
    if action in LABELS:
        execute("workspace", "set-layout", action, "--workspace-id", str(focus["index"]))
        marker(focus).unlink(missing_ok=True)
        focus["layout_mode"] = action
    elif action in ("toggle-center", "left", "right"):
        if focus != lg:
            bar("--set", "rift.layout", "label=LG ONLY")
            return
        if action == "toggle-center" and marker(lg).exists():
            marker(lg).unlink()
        else:
            marker(lg).touch()

    centered = lg is not None and marker(lg).exists()
    if refresh:
        gaps = margins(displays, main)
        wings = wing_margins(displays, gaps, workspaces)
        apply_margins(gaps, wings, lg, workspaces, action)

    mode = focus["layout_mode"]
    label = LABELS.get(mode, mode.upper())
    if centered and focus == lg:
        label = "WING " + label
    if previous is not None:
        workspace_updates(workspaces, focus, label, previous, icons)
    else:
        bar("--set", "rift.layout", f"label={label}")


def run(action, **kwargs):
    # Workspace events can arrive while a shortcut is changing layouts.
    with (STATE / "rift-layout.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            sync(action, **kwargs)
            return True
        except (ValueError, StopIteration, OSError, subprocess.SubprocessError) as error:
            print(error, file=sys.stderr)
            if action:
                (STATE / "rift-shortcut.log").write_text(f"{time.ctime()} {action}: {error}\n")
                bar("--set", "rift.layout", "label=RETRY")
            return False


def watch():
    # Coalesce bursts of workspace/window/layout events without delaying shortcuts.
    reader, writer = os.pipe()
    os.set_blocking(writer, False)
    signal.set_wakeup_fd(writer, warn_on_full_buffer=False)
    # Both signals are harmless before Python has installed its handlers.
    for sig in (signal.SIGWINCH, signal.SIGURG):
        signal.signal(sig, lambda *_: None)
    previous, icons = {}, {}
    deadline = 0
    modified = None
    while True:
        delay = min(5, max(0, deadline - time.monotonic()))
        ready, _, _ = select.select([reader], [], [], delay)
        events = os.read(reader, 65536) if ready else b""
        try:
            stamp = WINGS.stat().st_mtime_ns
        except OSError:
            stamp = None
        refresh = signal.SIGURG in events or time.monotonic() >= deadline or stamp != modified
        if not events and not refresh:
            continue
        if signal.SIGURG in events:
            # Bar reloads and display changes can recreate items with empty labels.
            previous.clear()
        if run(None, refresh=refresh, previous=previous, icons=icons):
            if refresh:
                modified = stamp
                deadline = time.monotonic() + 30
        else:
            deadline = time.monotonic() + 3


if __name__ == "__main__":
    STATE.mkdir(parents=True, exist_ok=True)
    action = sys.argv[1] if len(sys.argv) > 1 else None
    if action == "--watch":
        watch()
    elif run(action) and action:
        try:
            command("launchctl", "kill", "SIGWINCH", f"gui/{os.getuid()}/local.dotfiles.bar.rift",
                    stderr=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError):
            pass  # Direct shortcuts also work without the observer installed.
