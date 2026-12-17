"""Synchronize the active Rift workspaces, LG wings, and SketchyBar."""

import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys
import time

LG = MACBOOK = None
WINGS = Path(__file__).resolve().parents[2] / "rift/wings.json"
STATE = Path.home() / ".local/state/dotfiles"
LABELS = {"bsp": "BSP", "stack": "STACK", "master_stack": "MASTER",
          "scrolling": "SCROLL", "traditional": "TILE", "floating": "FLOAT"}


def query(*args):
    return json.loads(subprocess.check_output(args))


def execute(*args):
    subprocess.run(["rift-cli", "execute", *args], check=True)


def bar(*args):
    subprocess.run(["sketchybar", *args], check=True)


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


def sync(action):
    global LG, MACBOOK
    screens = query("rift-cli", "query", "displays")
    LG = next((d["uuid"] for d in screens if d.get("name") == "LG ULTRAWIDE"), None)
    MACBOOK = next((d["uuid"] for d in screens if d.get("name", "").startswith("Built-in")), None)
    event = os.environ.get("SENDER")
    refresh = event != "rift_changed" or action is not None or not (STATE / "rift-native").exists()
    if refresh:
        displays = query("sketchybar", "--query", "displays")
        main = next(d for d in displays if d["frame"]["x"] == d["frame"]["y"] == 0)
    workspaces = query("rift-cli", "query", "workspaces")
    active = [w for w in workspaces if w["is_active"]]
    focus = next((w for w in active if w["is_focused"]), None)
    lg = next((w for w in active if w["display_uuid"] == LG), None)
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
        bar("--bar", f'display={main["arrangement-id"]}')

    mode = focus["layout_mode"]
    label = LABELS.get(mode, mode.upper())
    if centered and focus == lg:
        label = "WING " + label
    bar("--set", "rift.layout", f"label={label}")


if __name__ == "__main__":
    STATE.mkdir(parents=True, exist_ok=True)
    action = sys.argv[1] if len(sys.argv) > 1 else None
    # Workspace events can arrive while a shortcut is changing layouts.
    with (STATE / "rift-layout.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            sync(action)
        except (ValueError, StopIteration, subprocess.CalledProcessError) as error:
            print(error, file=sys.stderr)
            if action:
                (STATE / "rift-shortcut.log").write_text(f"{time.ctime()} {action}: {error}\n")
                bar("--set", "rift.layout", "label=RETRY")
