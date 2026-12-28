"""Synchronize Rift workspaces, wing tiles, and bar indicators."""

import ctypes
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

WINGS = Path(__file__).resolve().parents[2] / "rift/wings.json"
STATE = Path.home() / ".local/state/dotfiles"
STABLEBAR = Path("/Applications/StableBar.app/Contents/MacOS/StableBar")
DISPLAY_CONFIG = Path.home() / ".config/stablebar/dotfiles-displays.json"
CG = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
CG.CGMainDisplayID.restype = ctypes.c_uint32
LABELS = {"bsp": "BSP", "stack": "STACK", "master_stack": "MASTER",
          "scrolling": "SCROLL", "traditional": "TILE", "floating": "FLOAT"}


def slider_max(width, linked):
    return width // 4 if linked else width // 2


def layout_widget(label, focus, centered, width, sides, linked):
    choices = [
        ("bsp", "BSP", "⌥ /", "rectangle.split.2x2"),
        ("stack", "Stack", "⌥ ,", "square.stack"),
        ("master_stack", "Master Stack", "⌥ \\", "sidebar.left"),
        ("scrolling", "Scrolling", "⌥ .", "rectangle.portrait.on.rectangle.portrait"),
        ("floating", "Floating", "⌥ Space", "macwindow.on.rectangle"),
        ("traditional", "Tile", "", "rectangle.split.3x1"),
    ]
    rows = []
    for action, title, shortcut, symbol in choices:
        selected = action == focus["layout_mode"]
        rows.append({
            "title": title, "symbol": symbol, "selected": "yes" if selected else "no",
            "detail": shortcut,
            "onClick": f'"$HOME/.config/sketchybar/plugins/rift-gap.sh" {action}',
        })
    left, right = sides["left"], sides["right"]
    center = width - left - right
    fields = {"workspace": "Workspace " + focus["name"],
              "enabled": str(centered).lower(), "linked": str(linked).lower()}
    values = {}
    maximum = slider_max(width, linked)
    for key, points in (("left", left), ("right", right)):
        fields[key + "Label"] = f"{points} pt"
        values[key] = min(1, points / max(1, maximum))
    # Equal-width cells show the actual split, including display-specific caps.
    a, b = (round(36 * n / width) for n in (left, right))
    fields["preview"] = "▮" * a + "▯" * (36 - a - b) + "▮" * b
    fields["split"] = "   /   ".join(f"{n / width:.0%}" for n in (left, center, right))
    fields["center"] = f"Center  ·  {center} pt"
    return {"text": label, "lists": {"layouts": rows}, "fields": fields, "values": values}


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


def bar_running():
    return subprocess.run(["/usr/bin/pgrep", "-x", "sketchybar"],
                          stdout=subprocess.DEVNULL).returncode == 0


def bar(*args):
    try:
        command("sketchybar", *args)
    except (OSError, subprocess.SubprocessError):
        pass  # A bar restart must not interrupt layout changes.


def display_config(kinds, main):
    # StableBar styles whole screen kinds, never individual monitors of the same kind.
    # Never collapse a kind shared with the primary display.
    secondary = set(kinds.values()) - {kinds[main]} if main in kinds else set()
    hidden = {"height": 1, "offset": -32, "followsWallpaper": False, "background": "#00000000"}
    return {"screens": {kind: {"bar": hidden} for kind in sorted(secondary)}}


def sync_bar_displays(displays, main):
    if not DISPLAY_CONFIG.parent.is_dir():
        return
    kinds = {}
    for display in displays:
        screen = display["screen_id"]
        size = display["frame"]["size"]
        kinds[screen] = ("laptop" if CG.CGDisplayIsBuiltin(screen) else
                         "vertical" if size["height"] > size["width"] else "monitor")
    content = json.dumps(display_config(kinds, main), indent=2) + "\n"
    if DISPLAY_CONFIG.exists() and DISPLAY_CONFIG.read_text() == content:
        return
    tmp = DISPLAY_CONFIG.with_suffix(".tmp")
    tmp.write_text(content)
    tmp.replace(DISPLAY_CONFIG)


def margins(displays):
    # Rift's usable frames exclude the menu bar, so their origin needn't be (0, 0).
    main = CG.CGMainDisplayID()
    gaps = {}
    for display in displays:
        uuid = display["uuid"]
        top = 30 if display["screen_id"] == main and not CG.CGDisplayIsBuiltin(main) else 0
        gaps[uuid] = {"outer": dict(top=top, bottom=0, left=0, right=0)}
    return gaps


def wing_widths(settings, saved, name, uuid, width):
    custom = settings.get("workspaces", {}).get(name, {})
    local = saved.get(uuid, {}).get(name, {})
    sides = {key: local.get(key, custom.get(key, settings[key])) for key in ("left", "right")}
    if any(type(v) is not int or v < 0 for v in sides.values()):
        raise ValueError("Wing widths must be non-negative integers")
    limit = width // 2
    total = sum(sides.values())
    if total > limit:
        left = round(limit * sides["left"] / total)
        sides = {"left": left, "right": limit - left}
    return sides, local.get("linked", sides["left"] == sides["right"])


def update_widths(action, value, settings, saved, focus, width):
    name, uuid = focus["name"], focus["display_uuid"]
    sides, linked = wing_widths(settings, saved, name, uuid, width)
    local = saved.setdefault(uuid, {})
    if action == "reset-widths":
        local.pop(name, None)
        return
    if action == "link-widths":
        if value not in ("true", "false"):
            raise ValueError("Expected a link switch value")
        linked = value == "true"
        if linked:
            size = sum(sides.values()) // 2
            sides = {"left": size, "right": size}
    else:
        fraction = float(value)
        if not 0 <= fraction <= 1:
            raise ValueError("Invalid slider value")
        side = action.removeprefix("width-")
        other = "right" if side == "left" else "left"
        limit = width // 2
        size = round(fraction * slider_max(width, linked))
        sides[side] = size
        sides[other] = size if linked else min(sides[other], limit - size)
    local[name] = {**sides, "linked": linked}


def wing_margins(displays, gaps, workspaces, settings, saved):
    overrides = {}
    for workspace in workspaces:
        if not marker(workspace).exists():
            continue
        name = workspace["name"]
        # Precompute every destination so moving a workspace needs no second resize.
        for display in displays:
            uuid = display["uuid"]
            width = int(display["frame"]["size"]["width"])
            sides, _ = wing_widths(settings, saved, name, uuid, width)
            overrides.setdefault(uuid, {})[name] = {**gaps[uuid]["outer"], **sides}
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


def apply_margins(gaps, wings, focus, workspaces, action):
    current = query("rift-cli", "execute", "config", "get")["settings"]["layout"]["gaps"]
    if action in ("left", "right"):
        if "workspace_tiles" not in current:
            raise ValueError("Restart the tiled Rift Wings build")
        if not wings.get(focus["display_uuid"], {}).get(focus["name"], {}).get(action):
            raise ValueError("Wing width is zero")
        assign_tile(focus, action)
    if "workspace_tiles" in current:
        tiles = {}
        for workspace in workspaces:
            if marker(workspace).exists():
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
        if current["workspace_outer"] != wings:
            execute("config", "set", "settings.layout.gaps.workspace_outer", json.dumps(wings))
    else:
        # Stock 0.9.1 fallback while installing or rolling back the local build.
        native.unlink(missing_ok=True)
        for workspace in workspaces:
            uuid = workspace["display_uuid"]
            if workspace["is_active"] and workspace["name"] in wings.get(uuid, {}):
                gaps[uuid]["outer"] = wings[uuid][workspace["name"]]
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
    refresh = refresh or not (STATE / "rift-native").exists()
    workspaces = query("rift-cli", "query", "workspaces")
    active = [w for w in workspaces if w["is_active"]]
    focus = next((w for w in active if w["is_focused"]), None)
    sync_border(focus, refresh)
    if not focus:
        return
    if previous is not None:
        # Restored windows can arrive after the first snapshot. Reconcile their
        # pins immediately, without reapplying gaps on focus or ordering changes.
        membership = frozenset((ws["name"], w["id"]["pid"], w["id"]["idx"])
                               for ws in workspaces for w in ws["windows"])
        refresh = refresh or previous.get("_membership") != membership
    if action == "set-wings":
        desired = os.environ.get("VALUE")
        if desired not in ("true", "false"):
            raise ValueError("Expected a Wings switch value")
        if marker(focus).exists() != (desired == "true"):
            action = "toggle-center"

    legacy = STATE / "lg-centered"
    if legacy.exists():
        displays = query("rift-cli", "query", "displays")
        lg = next((d["uuid"] for d in displays if d.get("name") == "LG ULTRAWIDE"), None)
        workspace = next((w for w in active if w["display_uuid"] == lg), None)
        if workspace:
            marker(workspace).touch()
            legacy.unlink()
    if action in LABELS:
        execute("workspace", "set-layout", action, "--workspace-id", str(focus["index"]))
        focus["layout_mode"] = action
    elif action in ("toggle-center", "left", "right"):
        if action == "toggle-center" and marker(focus).exists():
            marker(focus).unlink()
        else:
            marker(focus).touch()

    centered = marker(focus).exists()
    uuid = focus["display_uuid"]
    if refresh or previous is None or uuid not in previous.get("_widths", {}):
        displays = query("rift-cli", "query", "displays")
        if not displays:
            return
        widths = {d["uuid"]: int(d["frame"]["size"]["width"]) for d in displays}
        if uuid not in widths or widths[uuid] <= 0:
            raise ValueError("Waiting for the focused display")
        if previous is not None:
            previous["_widths"] = widths
        width = widths[uuid]
    else:
        width = previous["_widths"][uuid]
    settings = json.loads(WINGS.read_text())
    path = STATE / "rift-widths.json"
    saved = json.loads(path.read_text()) if path.exists() else {}
    editing = action in ("width-left", "width-right", "link-widths", "reset-widths")
    if editing:
        update_widths(action, os.environ.get("VALUE", ""), settings, saved, focus, width)
    if refresh:
        if previous is not None:
            main = CG.CGMainDisplayID()
            sync_bar_displays(displays, main)
            previous["_displays"] = (main, len(displays))
        gaps = margins(displays)
        wings = wing_margins(displays, gaps, workspaces, settings, saved)
        apply_margins(gaps, wings, focus, workspaces, action)
        if previous is not None:
            previous["_membership"] = membership
        if editing:
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(saved) + "\n")
            tmp.replace(path)

    mode = focus["layout_mode"]
    label = LABELS.get(mode, mode.upper())
    if centered:
        label = "WING " + label
    # The observer also receives signals after direct shortcuts. Publish only
    # changes, keeping the current value available when StableBar relaunches.
    sides, linked = wing_widths(settings, saved, focus["name"], uuid, width)
    key = (label, focus["name"], uuid, width, sides, linked)
    if previous is not None and previous.get("_stable_layout") != key and STABLEBAR.is_file():
        widget = layout_widget(label, focus, centered, width, sides, linked)
        tmp = STATE / "rift-layout.tmp"
        tmp.write_text(json.dumps(widget, ensure_ascii=False) + "\n")
        tmp.replace(STATE / "rift-layout")
        try:
            command(str(STABLEBAR), "--trigger", "dotfiles_rift_layout", timeout=1)
            previous["_stable_layout"] = key
        except (OSError, subprocess.SubprocessError) as error:
            print(error, file=sys.stderr)
    if not bar_running():
        return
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
                if bar_running():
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
        count = ctypes.c_uint32()
        CG.CGGetActiveDisplayList(0, None, ctypes.byref(count))
        refresh = (signal.SIGURG in events or time.monotonic() >= deadline or stamp != modified
                   or previous.get("_displays") != (CG.CGMainDisplayID(), count.value))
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
