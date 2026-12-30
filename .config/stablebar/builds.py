"""StableBar development summary. Read atomic snapshots from IDEA and zsh."""
import fcntl
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import re
import select
import shlex
import socket
import subprocess
import sys
import tempfile
from statistics import median
import time
import uuid
import xml.etree.ElementTree as ET

ROOT = Path.home() / ".local/state/dotfiles/builds"
ICONS = {"running": "clock", "passed": "checkmark.circle.fill", "failed": "xmark.circle.fill",
         "empty": "questionmark.circle", "stopped": "stop.circle"}
COLORS = {"running": "accent", "passed": "buildSuccess", "failed": "critical",
          "empty": "warning", "stopped": "textMuted", "idle": "textMuted"}
OPEN = "/usr/bin/open -a 'IntelliJ IDEA'"
IDEA = "/Applications/IntelliJ IDEA.app/Contents/MacOS/idea"
RECENT = Path.home() / "Library/Application Support/JetBrains/IntelliJIdea2026.3/options/recentProjects.xml"
IDEA_HISTORY = Path.home() / "Library/Caches/JetBrains/IntelliJIdea2026.3/testHistory"
PROJECTS = Path.home() / ".config/stablebar/auto-test-projects"
WORKER = Path.home() / ".local/share/dotfiles/gradle-runner"
BRIDGE = ROOT.parent / "idea/control.sock"
TEST_TOOLS = ("IDEA tests", "Gradle XML", "Affected tests", "All tests", "Pinned tests", "Retry failures")


def detail_command(key):
    return shlex.join(["/usr/bin/python3", "-B", str(Path(__file__).resolve()), "--details", key])


def select_detail(key):
    selection = ROOT / "selected"
    if key == "back":
        selection.unlink(missing_ok=True)
    elif key.startswith("warnings:"):
        run = key.split(":", 1)[1]
        if not re.fullmatch(r"[0-9]+-[0-9a-f.-]+", run) or not (ROOT / (run + ".json")).is_file():
            return
        toggle = ROOT / "expanded-warnings"
        if toggle.exists() and toggle.read_text() == run:
            toggle.unlink(missing_ok=True)
        else:
            toggle.write_text(run)
    elif (re.fullmatch(r"[0-9]+(?:-[0-9a-f.-]+)?(?::\d+)?", key)
          and (ROOT / (key.partition(":")[0] + ".json")).is_file()):
        selection.write_text(key)
    else:
        return
    signal_dashboard()


def run_action(run):
    if run["result"] == "failed" and run.get("_key"):
        return detail_command(run["_key"])
    return open_idea(run)


def identity(info):
    return info.st_ino, info.st_mtime_ns, info.st_size


@lru_cache(maxsize=2)
def idea_report(path, revision):
    return tuple(test for test in ET.parse(path).iter("test") if test.get("status") in ("failed", "error"))


def idea_failure(run, index):
    """Read the matching IDEA test's failure, never the whole process console."""
    locations = run.get("locations", [])
    if not run.get("path") or index >= len(locations) or not locations[index]:
        return "", ""
    # IDEA keys testHistory directories by the Java String hash of the project path.
    key = 0
    for unit in memoryview(run["path"].encode("utf-16-le")).cast("H"):
        key = (31 * key + unit) & 0xffffffff
    directory = IDEA_HISTORY / f"{key:x}"
    stamp = time.strftime("%Y.%m.%d at %Hh %Mm %Ss", time.localtime(run["start"]))
    matches = []
    for report in directory.glob(f"* - {stamp}.xml"):
        try:
            stat = report.stat()
            if abs(stat.st_mtime - run["end"]) > 3 or stat.st_size > 8 * 1024 * 1024:
                continue
            for test in idea_report(report, identity(stat)):
                if test.get("locationUrl") == locations[index]:
                    matches.append(test)
        except (ET.ParseError, OSError, ValueError):
            continue
    if len(matches) != 1:
        return "", ""
    test = matches[0]
    trace = "\n".join((node.text or "")[:32768] for node in test.findall("output[@type='stderr']"))
    diff = test.find("diff")
    message = ""
    if diff is not None and "expected" in diff.attrib and "actual" in diff.attrib:
        message = f'Expected: {diff.get("expected")[:90]} · Actual: {diff.get("actual")[:90]}'
    return trace, message


def failure_summary(run, text, name, index=0):
    """Keep each test's stack separate from Gradle's own task exception."""
    prefix, _, output = text.partition("Gradle output (last 48 KiB)")
    header, _, stack = prefix.partition("\n\n")
    comparison = ""
    if name and not text and run["tool"] == "IDEA tests" and run["result"] == "failed":
        cls = name.partition(".")[0]
        trace, comparison = idea_failure(run, index)
    elif name:
        # The Tooling API supplies detailed messages; Gradle's short console
        # trace often retains deeper causes and source lines after truncation.
        # Discovery errors can have no class or parentheses (.initializationError).
        # Match the actual event labels, including parameterized display names.
        labels = "|".join(re.escape(n) for n in run.get("failures", []) or [name])
        blocks = re.split(r"(?m)^(?=(?:[\w$]+\.)*(?:" + labels + r")$|:\S+$)", stack)
        stack = next((b for b in blocks if b.partition("\n")[0] == name
                      or b.partition("\n")[0].endswith("." + name)), "")
        cls, _, method = name.partition(".")
        console = next((b for b in output.split("\n\n")
                        if (not cls or b.strip().startswith(cls + " > ")) and " > " + method + " FAILED" in b), "")
        trace = stack + "\n" + console
    else:
        trace = output or text
    causes, messages, frames = [], [], []
    for line in trace.splitlines():
        line = line.strip()
        error = re.match(r'(?:Cause: |Caused by: |Exception in thread "[^"]+" )?(?:[\w$]+\.)*'
                         r'([\w$]*(?:Exception|Error|Failure))(?::\s*(.*)| at .*)?$', line)
        if error:
            if error[1] not in causes:
                causes.append(error[1])
            if error[2]:
                messages.append(error[2])
        frame = re.search(r'(?: at |\()([\w$-]+\.(?:java|kt):\d+)\)?$', line)
        if frame and frame[1] not in frames:
            frames.append(frame[1])
    compiler = re.search(r"(?m)^.*?([^/\n]+\.java:\d+): error: (.+)", trace)
    if compiler and not name:
        return "Compilation error", compiler[2], [compiler[1]], []
    fallback = next((s for s in header.splitlines() if not s.startswith(("Tasks:", "Failed task:", "Build ·", "Tests ·"))), "")
    message = messages[-1] if messages else comparison or (("No exception message recorded." if name else fallback)
                                             or run.get("detail") or "No diagnostic recorded.")
    if message.startswith("Could not prepare statement [") and "; SQL statement:" in message:
        message = message.partition("[")[2]
    message = message.partition("; SQL statement:")[0]
    if run.get("path"):
        message = message.replace(run["path"] + "/", "")
    if name:
        filename = cls.split("$")[0] + "."
        frames = [f for f in frames if f.startswith(filename)]
    else:
        frames = []
    title = causes.pop() if causes else ("Test failure" if name else
        "Compilation failed" if run["tool"] == "IDEA auto-compile" else
        "Build failed" if run["tool"].startswith("IDEA ") else "Gradle failure")
    if title in ("NoClassDefFoundError", "ClassNotFoundException") and re.fullmatch(r"[\w.$/]+", message):
        target = re.search(r"ClassSelector \[className = '([\w.$]+)'", trace)
        context = " while discovering " + target[1].split(".")[-1] if target else ""
        message = "Could not load " + message.replace("/", ".") + context + "."
    return title, message[:220] + ("…" if len(message) > 220 else ""), frames[:2], causes[-4:]


def failure_source(run, index, frames):
    locations = run.get("locations", [])
    location = locations[index] if index < len(locations) else ""
    xml_frames = run.get("frames", [])
    frame = frames[0] if frames else xml_frames[index] if index < len(xml_frames) else ""
    return open_idea(run, location, frame), frame


def theme_tokens():
    try:
        return json.loads((Path.home() / ".config/stablebar/dotfiles-theme.json").read_text())["tokens"]
    except (OSError, ValueError, KeyError):
        return {}


def render_log(selection):
    key, _, index = selection.partition(":")
    if not re.fullmatch(r"[0-9]+(?:-[0-9a-f.-]+)?", key) or not index.isdecimal():
        raise ValueError("Invalid run")
    run = json.loads((ROOT / (key + ".json")).read_text())
    text = (ROOT / (key + ".txt")).read_text(errors="replace")
    row = summary(run, time.time())
    cases = []
    for i, name in enumerate(run.get("failures") or [""]):
        title, message, frames, causes = failure_summary(run, text, name, i)
        cases.append(dict(name=name.lstrip(".") or run.get("failedTask") or "Build failure",
                          title=title, message=message, causes=causes, frames=frames))
    data = dict(project=run["project"], tool=row["tool"], time=row["time"], duration=row["duration"],
                task=run.get("failedTask"), cases=cases, selected=int(index), log=text, colors=theme_tokens())
    template = Path(__file__).with_name("build-log.html").read_text()
    # Keep arbitrary compiler output inert, including embedded HTML and closing script tags.
    page = template.replace("/*RUN_DATA*/", json.dumps(data).replace("<", "\\u003c"))
    target = ROOT / (key + ".html")
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=ROOT, delete=False) as tmp:
        tmp.write(page)
    os.replace(tmp.name, target)
    return target


def failure_panel(runs, fields, lists, now):
    selection = ROOT / "selected"
    try:
        if now - selection.stat().st_mtime > 120:
            return
        key, _, index = selection.read_text().partition(":")
    except OSError:
        return
    run = next((r for r in runs if r.get("_key") == key and r["result"] == "failed"), None)
    if not run or (index and not re.fullmatch(r"\d{1,4}", index)):
        return
    names = run.get("failures", [])
    i = int(index or 0)
    if i >= max(len(names), 1):
        return
    name = names[i] if names else ""
    row = summary(run, now)
    fields["failureTitle"] = f'{row["tool"]} · {row["time"]}'
    fields["back"] = detail_command("back")
    fields["context"] = "  ·  ".join(part for part in (run["project"], run.get("failedTask"), row["duration"])
                                     if part and part != "—")
    fields["case"] = "JUnit initialization" if name == ".initializationError" else name.lstrip(".")
    fields["failureHeading"] = ""
    if len(names) > 1:
        fields["position"] = f"{i + 1} / {len(names)}"
        fields["previous"] = detail_command(f"{key}:{(i - 1) % len(names)}")
        fields["next"] = detail_command(f"{key}:{(i + 1) % len(names)}")
    log = ROOT / (key + ".txt")
    try:
        text = log.read_text(errors="replace").strip()
        fields["openLog"] = shlex.join(["/usr/bin/python3", "-B", str(Path(__file__).resolve()),
                                        "--log", f"{key}:{i}"])
    except OSError:
        text = ""
    fields["history"] = ""
    if not names and any(not issue["warning"] for issue in run.get("issues", [])):
        compiler_panel(run, fields, lists, detailed=True)
        return
    title, message, frames, causes = failure_summary(run, text, name, i)
    fields["exception"] = title
    fields["diagnostic"] = message
    fields["source"], fields["frame"] = failure_source(run, i, frames)
    fields["traceHeading"] = "Exception chain" if causes else ""
    lists["trace"] = [{"cause": cause} for cause in causes + [title]] if causes else []


def bridge(action, path=None, target=None, cursor=0, *, frame=None, started=0):
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(0.85)
        client.connect(str(BRIDGE))
        request = dict(action=action, path=path, target=target, cursor=cursor)
        if action == "debug-test":
            request.update(frame=frame, started=started)
        client.sendall((json.dumps(request) + "\n").encode())
        with client.makefile("r", encoding="utf-8") as stream:
            return json.load(stream)


def idea_project(action="status", path=None, *, execution=None):
    """Use the actual focused frame. XML is a fallback for older plugin versions."""
    if BRIDGE.exists():
        try:
            status = bridge(action, path)
            if not status or not status["trusted"]:
                return None
            if execution is not None and "execution" in status:
                execution.update(status["execution"], available=True)
            return status["activated"] / 1000, status["path"], status["name"], status["autoBuild"]
        except (ConnectionRefusedError, FileNotFoundError):
            pass
        except (OSError, ValueError, KeyError):
            return None
    if action != "status":
        return None
    try:
        opened = []
        for entry in ET.parse(RECENT).iter("entry"):
            info = entry.find("./value/RecentProjectMetaInfo[@opened='true']")
            if info is None:
                continue
            options = {o.get("name"): o.get("value") for o in info.findall("option")}
            path = Path(entry.attrib["key"].replace("$USER_HOME$", str(Path.home())))
            if path.is_absolute() and path.is_dir():
                opened.append((int(options.get("activationTimestamp") or 0) / 1000,
                               str(path), options.get("customProjectName") or path.name))
        return max(opened, default=None)
    except (ET.ParseError, OSError, KeyError, ValueError):
        return None


def debug_target(run, index):
    keys = run.get("failureKeys", [])
    if index < len(keys) and keys[index]:
        return keys[index]
    locations = run.get("locations", [])
    location = locations[index] if index < len(locations) else ""
    match = re.fullmatch(r"java:test://([\w.$]+)(?:/(\w+)(?:\(.*\))?)?", location)
    if not match:
        return ""
    method = match[2] or run["failures"][index].partition(".")[2].removesuffix("()")
    return f"|{match[1]}.{method}" if re.fullmatch(r"\w+", method) else ""


def auto_control(fields, styles, key, enabled, *, paused=False):
    if enabled is None:
        label, color = "—", "idle"
    elif paused:
        label, color = "Idle", "empty"
    elif enabled:
        label, color = "On", "passed"
    else:
        label, color = "Off", "idle"
    fields[key], styles[key] = label, styles[color]


def app_controls(path, command, info, fields, styles, *, row=False):
    def action(verb, token):
        return shlex.join(command + ["--execution", ("row-" if row else "") + verb, path, token])

    fields["configName"] = info["name"]
    fields["appState"] = info["state"]
    if info["busy"]:
        symbol, color = "hourglass", "empty"
    elif info["running"]:
        symbol, color = ("ladybug.fill", "running") if info["state"] == "Debugging" else ("play.circle.fill", "passed")
    elif info["state"] in ("Ready", "Stopped", "Exited 0"):
        symbol, color = "stop.circle", "idle"
    else:
        symbol, color = "exclamationmark.circle.fill", "failed"
    fields["appIcon"], styles["app"] = symbol, styles[color]
    if "autoRestart" in info:
        enabled = info["autoRestart"]
        watching = enabled and info.get("watching", info["state"] == "Running")
        auto_control(fields, styles, "autoRestart", enabled, paused=enabled and not watching)
        if not info["busy"]:
            # Older bridges cannot arm a stopped app until its next manual run.
            disable = watching or (enabled and ("watching" not in info or info["state"] == "Debugging"))
            fields["toggleRestart"] = action("disable-auto" if disable else "enable-auto", info["token"])
    fields["openConsole"] = shlex.join(command + ["--ghostty", info["id"]])
    # Keep the toolbar in place through starts, stops and restarts.
    fields["runIcon"] = "arrow.clockwise" if info["running"] else "play.fill"
    styles["runApp"] = styles["stopApp"] = styles["idle"]
    if not info["busy"]:
        fields["runApp"] = action("restart" if info["running"] else "start", info["token"])
        styles["runApp"] = styles["running" if info["running"] else "passed"]
        if info["running"]:
            fields["stopApp"] = action("stop", info["token"])
            styles["stopApp"] = styles["failed"]


def execution_controls(path, command, info, fields, lists, styles):
    def action(verb, token):
        return shlex.join(command + ["--execution", verb, path, token])

    fields["executionNotice"] = info.get("notice", "")
    if not info.get("id"):
        fields["appHint"] = "No runnable configurations in IDEA"
        return
    fields["appHint"] = ""
    app_controls(path, command, info, fields, styles)
    lists["configurations"] = []
    for c in info["choices"]:
        choice = dict(name=c["name"], kind=c["type"], state=c["state"], choose=action("choose", c["id"]))
        if "pinned" in c:
            choice.update(pinLabel="Unpin" if c["pinned"] else "Pin",
                          pinApp=action("unpin-app" if c["pinned"] else "pin-app", c["id"]))
        lists["configurations"].append(choice)
    if "options" in info:
        fields["restartSettings"] = info["name"]
        fields["restartHint"] = "Watch module saves. Add a JAR task to package it before each automatic restart."
        labels = {"watch": "Watch", "unwatch": "Remove", "add-task": "Add", "remove-task": "Remove", "": "Auto"}
        options = []
        for item in info["options"]:
            verb = item["action"]
            option = dict(name=item["name"], kind=item["kind"], label=labels[verb])
            if verb and not info["busy"]:
                option["edit"] = action(verb, info["token"] + "|" + item["id"])
            options.append(option)
        lists["restartOptions"] = sorted(options, key=lambda o: o["label"] not in ("Remove", "Auto"))
    if info.get("apps"):
        fields["moreApps"] = "Other apps"
        lists["apps"] = []
        for app in info["apps"]:
            row = dict(choose=action("choose", app["id"]))
            app_controls(path, command, app, row, styles.copy(), row=True)
            if "autoRestart" in row:
                row["autoLabel"] = "Auto · " + row["autoRestart"]
            lists["apps"].append(row)


def console_text(text):
    # Never forward terminal controls (including OSC clipboard writes) from logs.
    text = re.sub(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\))", "", text)
    return re.sub(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]", "", text.replace("\r\n", "\n").replace("\r", "\n"))


def legacy_clear_marker(target):
    # Pre-1.13.2 IDEA sessions can only read their buffer. Keep just the
    # cursor, keyed by the temporary console UUID, until IDEA restarts.
    return Path(tempfile.gettempdir()) / f"dotfiles-logs-{uuid.UUID(target)}.cursor"


def clear_logs(target):
    target = str(uuid.UUID(target))
    result = bridge("clear-logs", target=target)
    if result is True:
        return True
    if not isinstance(result, dict) or not result.get("trusted"):
        return False
    packet = bridge("logs", target=target)
    if not packet or packet.get("id") != target or "cleared" in packet:
        return False
    marker = legacy_clear_marker(target)
    with tempfile.NamedTemporaryFile(mode="w", dir=marker.parent, delete=False) as temp:
        temp.write(str(packet["cursor"]))
    os.replace(temp.name, marker)
    return True


def log_packet(target, cursor, cleared):
    packet = bridge("logs", target=target, cursor=cursor)
    if not packet or not packet.get("id") or "cleared" in packet:
        return packet
    target = packet["id"]
    try:
        cutoff = int(legacy_clear_marker(target).read_text())
    except FileNotFoundError:
        cutoff = 0
    if cutoff > cleared and cursor != cutoff:
        # IDEA counts UTF-16 units. Let it slice, including for a reopened
        # viewer or output that arrived between the click and this poll.
        packet = bridge("logs", target=target, cursor=cutoff)
        if not packet or packet.get("id") != target:
            return None
    packet["cleared"] = cutoff
    return packet


def stream_logs(target, cursor):
    with socket.socket(socket.AF_UNIX) as client:
        client.connect(str(BRIDGE))
        request = dict(action="stream-logs", target=target, cursor=cursor)
        client.sendall((json.dumps(request) + "\n").encode())
        with client.makefile("r", encoding="utf-8") as stream:
            for line in stream:
                packet = json.loads(line)
                if not packet or packet.get("id") != target:
                    return
                yield packet


def log_updates(target):
    parent = os.getppid()
    cursor = cleared = 0
    BRIDGE.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with Changes(BRIDGE.parent, refresh_file()) as changes:
        while os.getppid() == parent:
            try:
                packet = log_packet(target, cursor, cleared)
                if packet and packet.get("id"):
                    target, cursor, cleared = packet["id"], packet["cursor"], packet["cleared"]
                    yield packet
                    if packet.get("stream"):
                        for update in stream_logs(target, cursor):
                            cursor, cleared = update["cursor"], update["cleared"]
                            yield update
                        continue
                    # Only versions predating subscriptions require pull requests.
                    changes.wait(.3)
                    continue
            except (OSError, ValueError):
                packet = None
            yield packet
            # Reconnect on bridge creation or a project/configuration event.
            changes.wait()


def follow_logs(target, terminal):
    cursor, cleared, previous = 0, 0, None
    for packet in log_updates(target):
        reset = False
        if packet and packet.get("id"):
            reset = packet["cleared"] > cleared and cursor > 0
            cleared = packet["cleared"]
            target, cursor = packet["id"], packet["cursor"]
            title, state = console_text(packet["title"]), packet["state"]
            text = ("… earlier output discarded …\n" if packet["dropped"] else "") + console_text(packet["text"])
        else:
            title, text = "Application logs", ""
            state = "Disconnected" if target else "Waiting for an IntelliJ configuration"
            if packet and "trusted" in packet:
                state = "Restart IntelliJ to enable logs"
        if previous != (title, state) or text or reset:
            if terminal:
                if reset:
                    print("\033[2J\033[H", end="")
                if previous != (title, state) or reset:
                    print(f"\n\033[36m{title}  ·  {state}\033[0m", flush=True)
                print(text, end="", flush=True)
            else:
                print(json.dumps(dict(id=target, title=title, state=state, text=text, reset=reset)), flush=True)
            previous = title, state


def ghostty_logs(target):
    # Pass an opaque session ID, never the configuration name or its output.
    command = shlex.join(["/usr/bin/python3", "-B", str(Path(__file__).resolve()), "--tail", str(uuid.UUID(target))])
    script = '''on run argv
    tell application id "com.mitchellh.ghostty"
        set cfg to new surface configuration
        set command of cfg to item 1 of argv
        set logWindow to new window with configuration cfg
        activate window logWindow
    end tell
end run'''
    subprocess.run(["/usr/bin/osascript", "-e", script, command], check=True)


def set_tests(path, enabled):
    current = idea_project()
    if not current or len(current) != 4 or current[1] != path:
        return
    lines = PROJECTS.read_text().splitlines() if PROJECTS.exists() else []
    if (path in lines) == enabled:
        return
    if enabled:
        lines.append(path)
    else:
        lines = [line for line in lines if line != path]
    with tempfile.NamedTemporaryFile(mode="w", dir=PROJECTS.parent, delete=False) as temp:
        temp.write("\n".join(lines) + "\n")
    os.replace(temp.name, PROJECTS)
    signal_dashboard()


def shortcut(action):
    controls = {"run-app": "runApp", "stop-app": "stopApp", "app-logs": "openConsole",
                "auto-build": "toggleBuild", "auto-tests": "toggleTests", "auto-restart": "toggleRestart"}
    if action not in ("build", "test", "pinned", "retry", "log", "debug-test", *controls):
        return
    info = {}
    current = idea_project(execution=info)
    if not current or len(current) != 4:
        return
    path = current[1]
    if action in controls or action == "debug-test":
        # Dispatch only an action exposed by the currently displayed project.
        popup = widget(activity(time.time()), time.time(), current, info)
        if action == "debug-test":
            rows = popup["lists"]["failures"]
            command = rows[0]["debug"] if rows else ""
        else:
            command = popup["fields"].get(controls[action])
        if command:
            subprocess.run(shlex.split(command), check=True)
        return
    if action == "log":
        for run in activity(time.time()):
            if project(run) != path or run["result"] != "failed":
                continue
            key = run["_key"]
            if (ROOT / (key + ".txt")).is_file():
                subprocess.run(["/usr/bin/open", str(render_log(key + ":0"))], check=True)
                break
        return
    if any((Path(path) / f).is_file() for f in
           ("settings.gradle", "settings.gradle.kts", "build.gradle", "build.gradle.kts")):
        manual_run(path, action)


def manual_run(path, action):
    current = idea_project()
    if not current or len(current) != 4 or current[1] != path:
        return
    selected = []
    if action == "pinned":
        selected = [key + ".*" for key in sorted(read_cycles(path)[1])]
        if not selected:
            return
    subprocess.Popen([str(WORKER / "run"), action, current[2], str(uuid.uuid4()), str(ROOT), "", *selected],
                     cwd=path, start_new_session=True, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def cancel_run(key):
    if not re.fullmatch(r"\d+-[0-9a-f-]{36}", key):
        return
    current = idea_project()
    snapshot = ROOT / (key + ".json")
    try:
        run = json.loads(snapshot.read_text())
        if (current and current[1] == run["path"] and run.get("cancellable")
                and run["result"] == "running" and run["launchId"] == key.split("-", 1)[1]):
            snapshot.with_suffix(".json.cancel").touch()
    except (OSError, ValueError, KeyError):
        return


class SnapshotCache:
    """The stream owns the cache. Atomic replacements invalidate by inode even on a fast rerun."""
    def __init__(self):
        self.entries = {}

    def load(self, path):
        revision = identity(path.stat())
        if self.entries.get(path, (None,))[0] != revision:
            self.entries[path] = (revision, json.loads(path.read_text()))
        return self.entries[path][1]


class TestCache(SnapshotCache):
    """Reuse the search rows while the parsed history, pins and warnings match."""
    def __init__(self):
        super().__init__()
        self.last = self.rows = None

    def matches(self, cycles, pins, warnings):
        return (self.last is not None and self.last[0] is cycles
                and self.last[1] == pins and self.last[2] == warnings)


def activity(now, cache=None):
    items = []
    present = set()
    for path in ROOT.glob("*.json"):
        if not path.stem.split("-")[0].isdigit():
            continue
        try:
            present.add(path)
            record = dict(cache.load(path)) if cache else json.loads(path.read_text())
            if record["result"] not in ICONS or not record["project"] or not record["tool"]:
                continue
            record["start"], record["end"] = float(record["start"]), float(record["end"])
            if record["result"] == "running":
                try:
                    os.kill(int(path.stem.split("-")[0]), 0)
                except ProcessLookupError:
                    record["result"] = "stopped"
            items.append((record, path))
        except (OSError, ValueError, KeyError, TypeError, OverflowError):
            continue
    if cache:
        for stale in cache.entries.keys() - present:
            del cache.entries[stale]
    items.sort(key=lambda pair: (pair[0]["result"] == "running", pair[0]["end"],
                                 pair[0]["start"], pair[0]["tool"] == "IDEA tests"), reverse=True)
    history = []
    seen = set()
    for record, path in items:
        kind = record.get("kind", "test" if record["tool"] == "IDEA tests" else "build")
        if record["result"] != "running":
            if now - record["end"] > 86400:
                # New writers give every run its own filename. Never unlink a
                # legacy per-shell file that might have been replaced meanwhile.
                if "-" in path.stem:
                    try:
                        path.with_suffix(".txt").unlink(missing_ok=True)
                        path.with_suffix(".html").unlink(missing_ok=True)
                        path.with_suffix(".json.cancel").unlink(missing_ok=True)
                        path.unlink(missing_ok=True)
                    except OSError:
                        pass
                continue
        record["kind"] = kind
        record["_key"] = path.stem
        if record["tool"] == "IDEA tests":
            record["failures"] = list(record.get("failures", []))
            for i, (name, location) in enumerate(zip(record.get("failures", []), record.get("locations", []))):
                match = re.match(r"java:test://([\w.$]+)(?:/|$)", location)
                if match and name.startswith("[root]."):
                    record["failures"][i] = match[1].split(".")[-1] + name[len("[root]"):]
        launch = record.get("launchId")
        if launch:
            if launch in seen:
                continue
            seen.add(launch)
        history.append(record)
    # Delegated builds and tests can emit both a Gradle wrapper and an IDEA run.
    # Prefer the structured result when a Gradle test task encloses that run.
    tests = [r for r in history if r["tool"] == "IDEA tests"]
    hidden = set()
    for run in history:
        if run["tool"] == "Gradle" and run.get("detail") and all(
                task.lower().endswith("test") for task in run.get("detail", "").split()):
            run["kind"] = "test"
            # Legacy IDEA events have no shared ID. Only pair a unique console
            # with matching project and lifecycle; never merge two actual tests.
            matches = [t for t in tests if project(t) == project(run)
                       and abs(t["start"] - run["start"]) < 0.5
                       and (t["result"] == "running" or run["result"] == "running"
                            or abs(t["end"] - run["end"]) < 0.5)
                       and max(t["start"], run["start"]) <= min(
                           now if r["result"] == "running" else r["end"] for r in (t, run))]
            if len(matches) == 1:
                t = matches[0]
                if run["result"] == "failed" and t["result"] == "empty":
                    hidden.add(id(t))
                    run["detail"] = "Gradle failed before any test cases ran"
                elif run["result"] != "failed" or t["result"] == "failed":
                    hidden.add(id(run))
    return [r for r in history if id(r) not in hidden]


def project(run):
    return run.get("path") or run["project"]


@lru_cache(maxsize=512)
def gradle_suite(file, revision):
    suite = ET.parse(file).getroot()
    errors = int(suite.get("failures", 0)) + int(suite.get("errors", 0))
    ignored = int(suite.get("skipped", 0))
    failures = []
    for case in suite.findall("testcase"):
        if case.find("failure") is not None or case.find("error") is not None:
            cls = case.attrib["classname"]
            filename = re.escape(cls.split(".")[-1].split("$")[0])
            frame = re.search(r"\((" + filename + r"\.(?:java|kt):\d+)\)",
                              case.findtext("failure") or case.findtext("error") or "")
            failures.append((cls.split(".")[-1] + "." + case.attrib["name"],
                             "java:test://" + cls, frame[1] if frame else ""))
            if len(failures) == 5:
                break
    return int(suite.attrib["tests"]) - errors - ignored, errors, ignored, failures


def gradle_report(base, name, runs, now, *, tasks=None, since=None):
    """Fill the gap when Gradle ran outside the IDEA test console."""
    tests = [r for r in runs if r["kind"] == "test"]
    if any(r["result"] == "running" for r in tests):
        return None
    cutoff = since if since is not None else max([now - 86400] + [r["end"] for r in tests])
    root = Path(base)
    try:
        if tasks:
            folders = [root.joinpath(*task.split(":")[1:-1], "build/test-results/test")
                       for task in tasks if task.startswith(":") and task.endswith(":test")]
        else:
            # For external runs, only use the newest module's report.
            folders = [root / "build/test-results/test", *root.glob("*/build/test-results/test")]
            folders = sorted((p for p in folders if p.is_dir() and p.stat().st_mtime > cutoff),
                             key=lambda p: p.stat().st_mtime, reverse=True)[:1]
        files = [(p, info) for folder in folders for p in folder.glob("TEST-*.xml")
                 if (info := p.stat()).st_mtime > cutoff]
        if not files:
            return None
        end = max(info.st_mtime for _, info in files)
        passed = failed = skipped = 0
        failures, locations, frames = [], [], []
        for file, info in files:
            successes, errors, ignored, cases = gradle_suite(file, identity(info))
            passed += successes
            failed += errors
            skipped += ignored
            for label, location, frame in cases[:5-len(failures)]:
                failures.append(label)
                locations.append(location)
                frames.append(frame)
        return dict(project=name, path=base, kind="test", tool="Gradle XML", start=end, end=end,
                    result="failed" if failed else "passed" if passed else "empty",
                    passed=passed, failed=failed, skipped=skipped, failures=failures, locations=locations, frames=frames)
    except (ET.ParseError, OSError, ValueError, KeyError):
        return None


def open_idea(run, location="", frame=""):
    base = Path(run.get("path") or ".")
    if not base.is_absolute() or not base.is_dir():
        return OPEN
    # Standard JUnit java:test://package.Class/method locations, including Gradle modules.
    match = re.match(r"^java:test://([\w.$]+)(?:/|$)", location)
    if match:
        name = match[1].split("$")[0].replace(".", "/")
        for folder, ext in (("java", ".java"), ("kotlin", ".kt")):
            relative = f"src/test/{folder}/{name}{ext}"
            hits = list(base.glob(relative)) + list(base.glob("*/" + relative))
            if len(hits) == 1 and hits[0].is_file():
                filename, _, line = frame.rpartition(":")
                if filename == hits[0].name and re.fullmatch(r"[1-9]\d*", line):
                    return shlex.join([IDEA, "--line", line, str(hits[0])])
                return OPEN + " " + shlex.quote(str(hits[0]))
    return OPEN + " " + shlex.quote(str(base))


def duration(seconds):
    seconds = max(0, seconds)
    if seconds < 60:
        return f"{seconds:.1f}s" if seconds >= 0.1 else ("<0.1s" if seconds else "<1s")
    return f"{int(seconds // 60)}:{int(seconds % 60):02}"


def elapsed(run):
    return max(0, run["end"] - run["start"])


def summary(run, now):
    result = run["result"]
    elapsed = max(0, (now if result == "running" else run["end"]) - run["start"])
    clock = f"{int(elapsed // 60)}:{int(elapsed % 60):02}"
    detail = run.get("detail", "")
    if run["tool"] in TEST_TOOLS and "passed" in run and not detail:
        detail = f'{run["passed"]} passed · {run["failed"]} failed · {run["skipped"]} skipped'
    stamp = time.strftime("%H:%M:%S", time.localtime(run["end"]))
    branch = run.get("branch")
    return {"title": run["project"] + (" · " + branch if branch else ""),
            "tool": run["tool"], "detail": detail, "state": result,
            "result": "Queued" if result == "running" and run.get("queued") else result.capitalize(), "icon": ICONS[result],
            "duration": clock if result == "running" else
                        ("—" if run["tool"] in ("IDEA auto-compile", "Gradle XML") else duration(elapsed)),
            "time": "Now" if result == "running" else stamp}


def cycle_files(path):
    # Match Java's UUID.nameUUIDFromBytes for the canonical checkout.
    ident = uuid.UUID(bytes=hashlib.md5(os.fsencode(Path(path).resolve())).digest(), version=3)
    return ROOT / f"{ident}.cycles", ROOT / f"{ident}.pin"


def test_class(key):
    return key.rsplit(".", 1)[0].split("$", 1)[0]


def read_cycles(path, cache=None):
    history, marker = cycle_files(path)
    try:
        cycles = cache.load(history) if cache else json.loads(history.read_text())
    except (OSError, ValueError):
        cycles = {}
    try:
        pins = {test_class(line) for line in marker.read_text().splitlines() if "|" in line}
    except OSError:
        pins = set()
    return cycles, pins


def pin_source(path, key):
    task, name = key.split("|", 1)
    module = task.strip(":").split(":")[:-1]
    return Path(path).joinpath(*module, "src/test/java", name.replace(".", "/") + ".java")


def source_classes(path, name):
    """Conventional root and immediate subproject tests, even before a Gradle run."""
    if not re.fullmatch(r"\w+(?:\.\w+)*", name):
        return set()
    root = Path(path)
    relative = "src/test/java/" + name.replace(".", "/") + ".java"
    keys = {":test|" + name} if (root / relative).is_file() else set()
    for source in root.glob("*/" + relative):
        module = source.relative_to(root).parts[0]
        if source.is_file() and re.fullmatch(r"[\w.-]+", module):
            keys.add(f":{module}:test|{name}")
    return keys


def failure_class(path, run, index, classes):
    keys = run.get("failureKeys", [])
    if index < len(keys) and keys[index]:
        key = test_class(keys[index])
        return key if key in classes else None
    # IDEA and XML reports identify a class, but don't supply a Gradle task.
    locations = run.get("locations", [])
    location = locations[index] if index < len(locations) else ""
    match = re.match(r"^java:test://([\w.$]+)(?:/|$)", location)
    if not match:
        return None
    name = match[1].split("$")[0]
    matches = {key for key in classes if key.partition("|")[2] == name}
    matches.update(source_classes(path, name))
    return next(iter(matches)) if len(matches) == 1 else None


def pin_warnings(path, pins, runs):
    if not pins:
        return {}
    _, marker = cycle_files(path)
    try:
        known = set(marker.with_suffix(".pin-sources").read_text().splitlines())
    except OSError:
        known = set()
    # A skipped test or an interrupted build isn't evidence of a deleted class.
    # For unconventional layouts, only flag an unmatched run for review.
    checked = next((r for r in runs if "missingPins" in r and r["result"] in ("passed", "empty")), {})
    warnings = {}
    for key in pins:
        source = pin_source(path, key)
        if source.is_file():
            continue
        if key in known:
            warnings[key] = "Stale pin · source missing"
        elif key in checked.get("missingPins", []):
            warnings[key] = "Check pin · no test results or source"
        elif not checked:
            # A class can be pinned from history after a rename or branch switch.
            task = key.partition("|")[0]
            module = task.strip(":").split(":")[:-1]
            if Path(path).joinpath(*module, "src/test/java").is_dir():
                warnings[key] = "Check pin · Java source not found"
    return warnings


def pin_test(path, operation, key):
    current = idea_project()
    if not current or len(current) != 4 or current[1] != path:
        return
    _, marker = cycle_files(path)
    with marker.with_suffix(".pins.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        cycles, pins = read_cycles(path)
        if operation == "add" and (key in {test_class(k) for k in cycles}
                                   or key in source_classes(path, key.partition("|")[2])):
            pins.add(key)
        elif operation == "remove":
            pins.discard(key)
        else:
            return
        if pins:
            sources = marker.with_suffix(".pin-sources")
            known = set(sources.read_text().splitlines()) if sources.exists() else set()
            known = (known & pins) | {k for k in pins if pin_source(path, k).is_file()}
            sources.write_text("\n".join(sorted(known)))
            with tempfile.NamedTemporaryFile(mode="w", dir=ROOT, delete=False) as temp:
                temp.writelines(k + ".*\n" for k in sorted(pins))
            os.replace(temp.name, marker)
        else:
            marker.unlink(missing_ok=True)
            marker.with_suffix(".pin-sources").unlink(missing_ok=True)
    signal_dashboard()


def pin_controls(path, command, runs, fields, lists, cache=None):
    cycles, pins = read_cycles(path, cache)
    def action(key):
        return shlex.join(command + ["--pin", path, "remove" if key in pins else "add", key])

    fields["pinHint"] = "" if cycles else "Run Test to discover classes"
    fields["pinButton"] = f"Pins · {len(pins)}" if pins else "Pin class"
    warnings = pin_warnings(path, pins, runs)
    if warnings:
        fields["pinButton"] = f"⚠ Pins {len(pins)}"
        fields["pinHint"] = "Check highlighted pins. Restore the source or unpin the class."
    if pins:
        fields["runPinned"] = shlex.join(command + ["--pinned", path])
    if cache and cache.matches(cycles, pins, warnings):
        classes, lists["classes"] = cache.rows
    else:
        classes, lists["classes"] = class_rows(cycles, pins, warnings, action)
        if cache:
            cache.last = cycles, pins, warnings
            cache.rows = classes, lists["classes"]

    def pin_failure(run, index):
        key = failure_class(path, run, index, classes)
        return action(key) if key and key not in pins else ""

    return pin_failure


def class_rows(cycles, pins, warnings, action):
    classes = {}
    for key, cycle in sorted(cycles.items(), key=lambda pair: (bool(pair[1]["red"]), pair[1]["seen"]), reverse=True):
        classes.setdefault(test_class(key), []).append(key)
    rows = []
    for key in sorted(pins):
        classes.setdefault(key, [])
    for key in sorted(classes, key=lambda k: (k not in warnings, k not in pins)):
        methods = classes[key]
        failed = sum(bool(cycles[m]["red"]) for m in methods)
        status = f"{len(methods)} method{'s' if len(methods) != 1 else ''}"
        rows.append({"className": key.split("|")[1], "task": key.split("|")[0],
                     "select": action(key), "button": "Unpin" if key in pins else "Pin",
                     "warning": warnings.get(key, ""),
                     "status": "" if key in warnings else status + (f" · {failed} failing" if failed else "")})
    return classes.keys(), rows


def compiler_panel(run, fields, lists, *, detailed=False):
    base = Path(run["path"]).resolve() if run.get("path") else None
    errors, warnings = [], []
    for issue in run["issues"]:
        text = re.sub(r"^java:\s*", "", issue["message"].strip())
        if not detailed:
            text = re.split(r"\n\s*location:", text, 1)[0]
            text = " ".join(re.sub(r"\n\s*symbol:\s*", " · ", text).split())
            if len(text) > 100:
                text = text[:99].rstrip() + "…"
        file = (base / issue["file"]).resolve() if base and issue["file"] else None
        line, column = issue["line"], issue["column"]
        location, action = "", ""
        if file and base in file.parents:
            args = [IDEA]
            location = file.name
            if line > 0:
                location += f":{line}"
                args.extend(["--line", str(line)])
                if column > 0:
                    location += f":{column}"
                    args.extend(["--column", str(column)])
            if file.is_file():
                action = shlex.join(args + [str(file)])
        rows = warnings if issue["warning"] else errors
        rows.append(dict(message=text, location=location, open=action))
    if errors:
        fields["errorHeading"] = f"{len(errors)} compiler error" + ("s" if len(errors) != 1 else "")
        lists["errors"] = errors
    if warnings:
        key = run["_key"]
        try:
            expanded = (ROOT / "expanded-warnings").read_text() == key
        except OSError:
            expanded = False
        fields["warningHeading"] = ("▾ " if expanded else "▸ ") + f"{len(warnings)} warning" + (
            "s" if len(warnings) != 1 else "")
        fields["toggleWarnings"] = detail_command("warnings:" + key)
        if expanded:
            fields["showWarnings"] = "yes"
            lists["warnings"] = warnings


def show_test_compilation(runs, build):
    """A compilation milestone can update the badge, not replace an assembly failure."""
    if not runs or (build and build["result"] == "running"):
        return False
    if build and build["result"] == "failed":
        if build["tool"] != "IDEA auto-compile" and ":compile" not in (build.get("failedTask") or ""):
            return False
    since = build["end"] if build else 0
    return any(r["kind"] == "test" and r.get("testClassesAt", 0) > since
               and project(r) == project(runs[0])
               and (r["result"] in ("running", "passed") or (r["result"] == "failed" and r.get("failed")))
               for r in runs)


def widget(runs, now, current=None, execution=None, *, cycles=None):
    pin_failure = None
    fields = {"progress": "", "estimate": "", "branch": "", "project": "", "autoTests": ""}
    lists = {"failures": []}
    # StableBar expects resolved color literals in script output.
    palette = theme_tokens()
    styles = {key: {"foreground": palette[token]} if token in palette else {}
              for key, token in COLORS.items()}
    # Distinguish a missing connection from an application known to be stopped.
    fields["appIcon"] = "questionmark.circle"
    fields["appHint"] = ("Open a trusted project in IDEA" if BRIDGE.exists()
                         else "Waiting for IntelliJ IDEA")
    styles["app"] = styles["idle"]
    values = {}
    if current:
        activated, path, name = current[:3]
        # A foreground shell run still takes over until IDEA regains focus.
        if (runs and project(runs[0]) != path and runs[0]["end"] > activated
                and not runs[0]["tool"].startswith(("IDEA ", "Gradle", "Affected tests", "Manual build", "All tests", "Pinned tests", "Retry failures"))):
            path, name = project(runs[0]), runs[0]["project"]
        runs = [r for r in runs if project(r) == path]
        fields["project"] = name
        try:
            enabled = path in PROJECTS.read_text().splitlines()
        except OSError:
            enabled = False
        command = ["/usr/bin/python3", "-B", str(Path(__file__).resolve())]
        if path == current[1]:
            if execution:
                execution_controls(path, command, execution, fields, lists, styles)
            elif len(current) == 4:
                fields["appHint"] = "Restart IDEA to load the run controls"
            if len(current) == 4:
                auto = current[3]
                fields["toggleBuild"] = shlex.join(command + ["--pause-build" if auto else "--enable-build", path])
            else:
                # Until IDEA loads the bridge, show only the persisted compiler setting.
                try:
                    workspace = ET.parse(Path(path) / ".idea/workspace.xml")
                    setting = workspace.find("./component[@name='CompilerWorkspaceConfiguration']"
                                             "/option[@name='MAKE_PROJECT_ON_SAVE']")
                    auto = setting is not None and setting.get("value") == "true"
                except (OSError, ET.ParseError):
                    auto = None
            auto_control(fields, styles, "autoBuild", auto)
        else:
            fields["appHint"] = "Focus this project in IDEA"
        if len(current) == 4 and path == current[1] and any((Path(path) / f).is_file() for f in
                                      ("settings.gradle", "settings.gradle.kts", "build.gradle", "build.gradle.kts")):
            auto_control(fields, styles, "autoTests", enabled)
            fields["toggleTests"] = shlex.join(command + ["--pause-tests" if enabled else "--enable-tests", path])
            fields["runBuild"] = shlex.join(command + ["--build", path])
            fields["runTests"] = shlex.join(command + ["--test", path])
            if enabled:
                report = gradle_report(path, name, runs, now)
                if report:
                    runs.append(report)
                    runs.sort(key=lambda r: (r["result"] == "running", r["end"]), reverse=True)
            pin_failure = pin_controls(path, command, runs, fields, lists, cycles)
    if runs:
        fields["project"] = fields["project"] or runs[0]["project"]
        fields["branch"] = next((r["branch"] for r in runs if r.get("branch")), "")
    jobs = [r for r in runs if r["result"] == "running" and r.get("cancellable") and r.get("_key")]
    jobs.sort(key=lambda r: bool(r.get("queued")))
    lists["jobs"] = [{"label": r["tool"] + " · " + ("Queued" if r.get("queued") else r.get("phase", "Running")),
                      "cancel": shlex.join(["/usr/bin/python3", "-B", str(Path(__file__).resolve()),
                                            "--cancel", r["_key"]])} for r in jobs]
    fields["hasJobs"] = "yes" if jobs else ""
    latest = []
    for kind in ("build", "test"):
        matching = [r for r in runs if r["kind"] == kind]
        run = next((r for r in matching if not r.get("queued") and r["result"] == "running"),
                   matching[0] if matching else None)
        styles[kind] = styles["idle"]
        if kind == "build" and show_test_compilation(runs, run):
            fields.update(build="✓", buildState="passed", buildDetail="Compiled for tests")
            styles[kind] = styles["passed"]
            continue
        if not run:
            fields[kind] = "—"
            fields[kind + "Detail"] = "No recent " + kind + "s"
            fields[kind + "State"] = "idle"
            continue
        latest.append(run)
        row = summary(run, now)
        state = run["result"]
        styles[kind] = styles[state]
        fields[kind + "State"] = state
        fields[kind] = {"passed": "✓", "failed": "✕", "running": row["duration"],
                        "empty": "—", "stopped": "◼"}[state]
        prior = [r for r in matching[1:] if project(r) == project(run)
                 and r["result"] in ("passed", "failed") and r["tool"] == run["tool"]
                 and r.get("detail") == run.get("detail")]
        if state == "running" and prior:
            styles[kind] = styles[prior[0]["result"]]
        if kind == "build" and len(prior) >= 3:
            samples = [elapsed(r) for r in prior[:10] if r["result"] == "passed" and elapsed(r)]
            if len(samples) >= 3:
                baseline = median(samples)
                if state == "running" and baseline > now - run["start"]:
                    fields["estimate"] = "Est. " + duration(baseline - now + run["start"]) + " left"
                elif state in ("passed", "running") and (
                        now - run["start"] if state == "running" else elapsed(run)) > max(2*baseline, baseline+3):
                    fields["estimate"] = "Slower than usual · typical " + duration(baseline)
        if run["tool"] in TEST_TOOLS and "passed" in run:
            done = run["passed"] + run["failed"] + run["skipped"]
            total = run.get("total", 0)
            if state == "running" and total > done:
                fields[kind] = fields["progress"] = f"{done}/{total}"
                values["testProgress"] = done / total
            elif state == "running" and done:
                fields[kind] = f"{done} done"
            if state == "passed":
                fields[kind] = f'✓{run["passed"]}'
            if state == "failed" or run["failed"]:
                fields[kind] = f'✕{run["failed"]}' if run["failed"] else "✕"
                styles[kind] = styles["failed"]
        detail = row["result"]
        if kind == "test" and run["tool"] in TEST_TOOLS and state in ("passed", "failed") and "passed" in run:
            counts = [f"{run[k]} {k}" for k in ("passed", "failed", "skipped") if run.get(k)]
            if counts and (state == "passed" or run.get("failed")):
                detail = " · ".join(counts)
                if len(detail) > 33:
                    detail = f'✓ {run["passed"]}   ✕ {run["failed"]}   {run["skipped"]} skipped'
        elif kind == "build" and state in ("passed", "failed"):
            counts = re.fullmatch(r"(\d+) errors? · (\d+) warnings?", row["detail"] or "")
            if counts:
                issues = [f"{n} {label}{'s' if n != '1' else ''}"
                          for n, label in zip(counts.groups(), ("error", "warning")) if n != "0"]
                if issues:
                    detail = " · ".join(issues) if counts[1] != "0" else detail + " · " + issues[0]
        fields[kind + "Detail"] = detail
        if row["duration"] != "—":
            fields[kind + "Detail"] += " · " + row["duration"]
        if state == "failed" and run.get("_key"):
            fields[kind + "Open"] = run_action(run)
        if kind == "test" and run.get("failures"):
            key = run.get("_key")
            try:
                text = (ROOT / (key + ".txt")).read_text(errors="replace") if key else ""
            except OSError:
                text = ""
            for i, name in enumerate(run["failures"]):
                exception, message, frames, _ = failure_summary(run, text, name, i)
                preview = " ".join(message.split())
                if preview == "No exception message recorded.":
                    preview = ""
                elif len(preview) > 100:
                    preview = preview[:99].rstrip() + "…"
                source, frame = failure_source(run, i, frames)
                target = debug_target(run, i) if execution and current and project(run) == current[1] else ""
                debug = shlex.join(command + ["--debug-test", current[1], target, frame,
                                              str(round(run["start"] * 1000))]) if target else ""
                lists["failures"].append({"name": frame or name.partition(".")[0] or "JUnit",
                                          "debug": debug,
                                          "pin": pin_failure(run, i) if pin_failure else "",
                                          "exception": exception, "message": preview,
                                          "method": name.partition(".")[2], "open": source,
                                          "inspect": detail_command(f"{key}:{i}") if key else source})
    # StableBar anchors scrollable lists at the bottom. Keep the newest run visible there.
    lists["runs"] = [dict(summary(r, now), open=run_action(r)) for r in reversed(runs[:8])]
    fields["history"] = "Recent activity" if runs else "Waiting for a build or test run"
    shown = len(lists["failures"])
    total_failed = next((r.get("failed", 0) for r in latest if r["kind"] == "test"), 0)
    fields["failureHeading"] = "Failed tests" if shown else ""
    if shown and total_failed > shown:
        fields["failureHeading"] += f" · Showing {shown} of {total_failed:,}"
    failure_panel(runs, fields, lists, now)
    if fields["history"]:
        # Successful compilation during a test run also clears old errors.
        compiled = next((r for r in runs if project(r) == project(runs[0]) and "issues" in r
                         and r["result"] not in ("running", "stopped")), None)
        if compiled:
            compiler_panel(compiled, fields, lists)
    return {"text": f'Build {fields["build"]}  Tests {fields["test"]}',
            "fields": fields, "lists": lists, "styles": styles, "values": values}


def signal_dashboard():
    BRIDGE.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    (BRIDGE.parent / "refresh").write_bytes(b"1")


def refresh_file():
    marker = BRIDGE.parent / "refresh"
    if not marker.exists():
        marker.touch()
    return marker


class Changes:
    """Block in the kernel between writes. Watch directories for atomic file replacements."""
    def __init__(self, *paths):
        self.queue = select.kqueue()
        self.fds = []
        for path in paths:
            fd = os.open(path, os.O_RDONLY)
            self.fds.append(fd)
            self.queue.control([select.kevent(fd, filter=select.KQ_FILTER_VNODE,
                flags=select.KQ_EV_ADD | select.KQ_EV_CLEAR,
                fflags=select.KQ_NOTE_WRITE | select.KQ_NOTE_RENAME | select.KQ_NOTE_DELETE |
                       select.KQ_NOTE_ATTRIB)], 0)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.queue.close()
        for fd in self.fds:
            os.close(fd)

    def wait(self, timeout=None):
        events = self.queue.control(None, len(self.fds), timeout)
        if any(e.fflags & (select.KQ_NOTE_DELETE | select.KQ_NOTE_RENAME) for e in events):
            raise OSError("Development watch path replaced")
        return bool(events)


def dashboard():
    snapshots, cycles = SnapshotCache(), TestCache()
    for directory in (ROOT, BRIDGE.parent, PROJECTS.parent):
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    previous = None
    # Subscribe before taking the first snapshot so a concurrent save can't be lost.
    with Changes(ROOT, BRIDGE.parent, refresh_file(), PROJECTS.parent) as changes:
        while True:
            execution = {}
            current = idea_project(execution=execution)
            if len(cycles.entries) > 8:
                cycles.entries.clear()
            now = time.time()
            data = widget(activity(now, snapshots), now, current, execution, cycles=cycles)
            if data != previous:
                print(json.dumps(data, ensure_ascii=False, separators=(",", ":")), flush=True)
                previous = data
            active = any(data["fields"].get(k) == "running" for k in ("buildState", "testState"))
            if changes.wait(1 if active else None):
                # One fixed coalescing window per burst, never a recurring idle timer.
                deadline = time.monotonic() + .035
                while time.monotonic() < deadline and changes.wait(max(0, deadline-time.monotonic())):
                    pass


if __name__ == "__main__":
    if sys.argv[1:] == ["--dashboard"]:
        try:
            dashboard()
        except (KeyboardInterrupt, BrokenPipeError):
            pass
        sys.exit()
    if len(sys.argv) == 6 and sys.argv[1] == "--debug-test":
        bridge("debug-test", sys.argv[2], sys.argv[3], frame=sys.argv[4], started=int(sys.argv[5]))
        sys.exit()
    if len(sys.argv) == 5 and sys.argv[1] == "--execution":
        if sys.argv[2] in ("choose", "start", "stop", "restart", "enable-auto", "disable-auto", "debug-test",
                           "pin-app", "unpin-app", "watch", "unwatch", "add-task", "remove-task",
                           "row-start", "row-stop", "row-restart", "row-enable-auto", "row-disable-auto"):
            bridge(*sys.argv[2:])
        sys.exit()
    if len(sys.argv) == 3 and sys.argv[1] == "--clear-logs":
        try:
            sys.exit(0 if clear_logs(sys.argv[2]) else 1)
        except (OSError, ValueError):
            sys.exit(1)
    if len(sys.argv) in (2, 3) and sys.argv[1] in ("--follow-logs", "--tail"):
        try:
            follow_logs(sys.argv[2] if len(sys.argv) == 3 else None, sys.argv[1] == "--tail")
        except (KeyboardInterrupt, BrokenPipeError):
            pass
        sys.exit()
    if len(sys.argv) == 3 and sys.argv[1] == "--ghostty":
        ghostty_logs(sys.argv[2])
        sys.exit()
    if len(sys.argv) == 3 and sys.argv[1] == "--shortcut":
        shortcut(sys.argv[2])
        sys.exit()
    if len(sys.argv) == 5 and sys.argv[1] == "--pin":
        pin_test(*sys.argv[2:])
        sys.exit()
    if len(sys.argv) == 3 and sys.argv[1] == "--cancel":
        cancel_run(sys.argv[2])
        sys.exit()
    if len(sys.argv) == 3 and sys.argv[1] == "--log":
        subprocess.run(["/usr/bin/open", str(render_log(sys.argv[2]))], check=True)
        sys.exit()
    if len(sys.argv) == 3 and sys.argv[1] == "--details":
        select_detail(sys.argv[2])
        sys.exit()
    if len(sys.argv) == 3 and sys.argv[1] in ("--enable-build", "--pause-build"):
        idea_project(sys.argv[1][2:], sys.argv[2])
        sys.exit()
    if len(sys.argv) == 3 and sys.argv[1] in ("--build", "--test", "--pinned"):
        manual_run(sys.argv[2], sys.argv[1][2:])
        sys.exit()
    if len(sys.argv) == 3 and sys.argv[1] in ("--pause-tests", "--enable-tests"):
        set_tests(sys.argv[2], sys.argv[1] == "--enable-tests")
        sys.exit()
    now = time.time()
    execution = {}
    print(json.dumps(widget(activity(now), now, idea_project(execution=execution), execution)))
