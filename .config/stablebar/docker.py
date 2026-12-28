"""StableBar controls for local Docker containers and Compose projects."""
import fcntl
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

BAR = "/Applications/StableBar.app/Contents/MacOS/StableBar"
STATE = Path.home() / ".local/state/dotfiles/docker"
os.environ["PATH"] = "/usr/local/bin:/opt/homebrew/bin:" + os.environ.get("PATH", "")
FORMAT = "\t".join("{{json " + expression + "}}" for expression in (
    ".ID", ".Names", ".State", ".Status", '(.Label "com.docker.compose.service")',
    '(.Label "com.docker.compose.project")',
    '(.Label "com.docker.compose.project.working_dir")',
    '(.Label "com.docker.compose.project.config_files")'))


def run(args, timeout=4, cwd=None):
    result = subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=timeout,
                            stdin=subprocess.DEVNULL)
    if result.returncode:
        raise ValueError((result.stderr or result.stdout or "Docker command failed").strip()[-240:])
    return result.stdout


def read(name):
    try:
        return json.loads((STATE / name).read_text())
    except (OSError, ValueError):
        return {}


def write(name, data):
    with tempfile.NamedTemporaryFile(mode="w", dir=STATE, delete=False) as tmp:
        json.dump(data, tmp)
    os.replace(tmp.name, STATE / name)


def refresh():
    subprocess.run([BAR, "--trigger", "dotfiles_docker"], stdout=subprocess.DEVNULL)


def context():
    name, host = run(["docker", "context", "inspect", "--format",
                      "{{.Name}} {{.Endpoints.docker.Host}}"]).strip().split(" ", 1)
    if not host.startswith("unix://"):
        raise ValueError("Switch to a local Docker context to manage containers.")
    return name, host


def inventory(name):
    containers, projects = {}, {}
    output = run(["docker", "--context", name, "ps", "-a", "--no-trunc", "--format", FORMAT])
    for line in output.splitlines():
        cid, title, state, status, service, project, directory, files = map(json.loads, line.split("\t"))
        containers[cid] = (title, state, status, service, project)
        if project and re.fullmatch(r"[a-z0-9][a-z0-9_-]*", project):
            config = [directory, files.split(",")]
            # Don't guess which files to use when a project has conflicting labels.
            if projects.setdefault(project, config) != config:
                projects[project] = None
    return containers, projects


def available(config):
    if not config:
        return False
    directory, files = config
    return (Path(directory).is_absolute() and Path(directory).is_dir() and bool(files)
            and all(Path(f).is_absolute() and Path(f).is_file() for f in files))


def identity(*parts):
    return hashlib.sha256(json.dumps(parts).encode()).hexdigest()[:24]


def counters(host, cid):
    # One snapshot, no CLI stats subprocess, stream or second sampling cycle.
    conn = http.client.HTTPConnection("localhost")
    try:
        conn.sock = socket.socket(socket.AF_UNIX)
        conn.sock.settimeout(2)
        conn.sock.connect(host.removeprefix("unix://"))
        conn.request("GET", f"/v1.41/containers/{cid}/stats?stream=false&one-shot=true")
        response = conn.getresponse()
        if response.status != 200:
            return None
        data = json.load(response)
        cpu, mem = data["cpu_stats"], data["memory_stats"]
        # Match Docker's Linux working set on both cgroup versions.
        stats = mem.get("stats", {})
        cache = stats.get("total_inactive_file", stats.get("inactive_file", 0))
        return {"cpu": cpu["cpu_usage"]["total_usage"], "system": cpu["system_cpu_usage"],
                "cores": cpu.get("online_cpus") or len(cpu["cpu_usage"].get("percpu_usage", [])),
                "memory": mem["usage"] - cache if cache < mem["usage"] else mem["usage"]}
    except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException):
        return None  # The container may have stopped during the request.
    finally:
        conn.close()


def container_row(scope, cid, container, repeated):
    title, state, status, service, project = container
    if project and service:
        if repeated:
            title = title.removeprefix(project + "-").removeprefix(project + "_")
        else:
            title = service
    live = state == "running"
    label = {"exited": "Stopped", "created": "Created"}.get(state, state.capitalize())
    warning = state not in ("running", "exited", "created")
    if live:
        if "(unhealthy)" in status:
            label, warning = "Unhealthy", True
        elif "health: starting" in status:
            label, warning = "Starting", True
        elif "(healthy)" in status:
            label = "Healthy"
        uptime = status.removeprefix("Up ").split(" (")[0].replace("About a minute", "1m").replace("About an hour", "1h")
        label += " · " + re.sub(r"(\d+) (second|minute|hour|day|week)s?", lambda m: m[1] + m[2][0], uptime)
    elif state == "exited" and (code := re.search(r"Exited \((\d+)\)", status)) and code[1] != "0":
        label = "Exited · " + code[1]
    return {"id": identity(scope, cid), "title": title, "status": label,
            "state": state, "warning": warning}


def snapshot(panel=False):
    fields = {"count": "", "context": "", "message": "", "start": "", "error": "", "busy": ""}
    output = {"text": "Docker", "fields": fields}
    if panel:
        output["groups"] = []
    try:
        name, host = context()
        fields["context"] = name
        if not panel:
            count = len(run(["docker", "--context", name, "ps", "--quiet"]).splitlines())
            return {"text": str(count), "fields": {"count": str(count)}}
        containers, projects = inventory(name)
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        if "cannot connect" in str(exc).lower() or "connection refused" in str(exc).lower():
            fields.update(message="Docker is offline", start="Open Docker Desktop")
        else:
            fields["error"] = str(exc)
        return output

    scope = identity(name, host)
    note = read("status")
    if note.get("scope") == scope and note["until"] > time.time():
        fields[note["kind"]] = note["text"]
    live = [cid for cid, c in containers.items() if c[1] == "running"]
    with ThreadPoolExecutor(max_workers=8) as pool:
        metrics = dict(zip(live, pool.map(lambda cid: counters(host, cid), live)))
    configs = {**read(scope + ".down"), **projects}
    groups = {key: [] for key in configs}
    for cid, container in containers.items():
        project = container[4] if container[4] in projects else ""
        groups.setdefault(project, []).append((cid, container))
    counts = {k: sum(c[1] == "running" for _, c in items) for k, items in groups.items()}
    if not groups:
        fields["message"] = "No containers"
    for project in sorted(groups, key=lambda k: (not counts[k], not k, k)):
        members = groups[project]
        config = configs.get(project)
        active = project in projects
        target = identity(scope, project, config, active)
        row = {"id": identity(scope, project), "title": project or "Standalone", "target": target,
               "compose": bool(project), "available": available(config), "active": active,
               "confirm": note.get("confirm") == target and note["until"] > time.time(), "items": []}
        output["groups"].append(row)
        services = Counter(c[3] for _, c in members)
        for cid, container in sorted(members, key=lambda m: (m[1][1] != "running", m[1][3] or m[1][0], m[1][0])):
            item = container_row(scope, cid, container, services[container[3]] > 1)
            item["sample"] = metrics.get(cid)
            row["items"].append(item)
    return output


def terminal(args):
    options = ["--wait-after-command=true"] if args[3] == "logs" else []
    run(["/usr/bin/open", "-na", "Ghostty", "--args", *options, "-e",
         shutil.which("docker") or "docker", *args[1:]])


def perform(action, target):
    name, host = context()
    scope = identity(name, host)
    containers, projects = inventory(name)
    docker = ["docker", "--context", name]
    saved = read(scope + ".down")
    for cid, (title, state, *_) in containers.items():
        if identity(scope, cid) != target:
            continue
        if action == "shell":
            return terminal(docker + ["exec", "-it", cid, "sh", "-c",
                                      "if command -v bash >/dev/null 2>&1; then exec bash; else exec sh; fi"])
        if action == "logs":
            return terminal(docker + ["logs", "--tail", "150", "-f", cid])
        if action in ("start", "stop", "restart"):
            run(docker + [action, cid], timeout=90)
            return
    for project, config in {**saved, **projects}.items():
        active = project in projects
        if identity(scope, project, config, active) != target:
            continue
        if action == "cancel":
            return
        if action == "forget" and not active:
            del saved[project]
            write(scope + ".down", saved)
            return
        if not available(config):
            break
        if action == "ask" and active:
            write("status", {"scope": scope, "confirm": target, "until": time.time() + 12,
                             "kind": "message", "text": ""})
            return
        args = docker + ["compose", "--project-name", project, "--project-directory", config[0]]
        for file in config[1]:
            args += ["-f", file]
        if action == "down" and active:
            note = read("status")
            if note.get("confirm") != target or note["until"] < time.time():
                raise ValueError("Confirmation expired. Click Down again.")
            saved[project] = config
            write(scope + ".down", saved)
            args += ["down"]
        elif action == "restart-project" and active:
            args += ["restart"]
        elif action == "up" or (action == "recreate" and active):
            args += ["up", "-d"]
            if action == "recreate":
                args.append("--force-recreate")
        else:
            break
        write("status", {"scope": scope, "kind": "busy", "until": time.time() + 310,
                         "text": f"{project} · {action.replace('-project', '')}…"})
        refresh()
        run(args, timeout=300, cwd=config[0])
        if action != "down" and project in saved:
            del saved[project]
            write(scope + ".down", saved)
        return
    raise ValueError("Docker selection changed. Choose it again.")


def worker(action, target):
    with (STATE / "lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        scope = ""
        try:
            scope = identity(*context())
            if action in ("start", "stop", "restart"):
                write("status", {"scope": scope, "kind": "busy", "until": time.time() + 310,
                                 "text": f"Docker · {action}…"})
                refresh()
            perform(action, target)
            if action != "ask":
                (STATE / "status").unlink(missing_ok=True)
        except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
            write("status", {"scope": scope, "kind": "error", "text": str(exc), "until": time.time() + 30})
        refresh()


if __name__ == "__main__":
    STATE.mkdir(parents=True, exist_ok=True)
    if len(sys.argv) == 1:
        print(json.dumps(snapshot()))
    elif sys.argv[1] == "panel":
        print(json.dumps(snapshot(panel=True)))
    elif sys.argv[1] == "worker":
        worker(*sys.argv[2:])
