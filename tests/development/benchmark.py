"""Dashboard CPU and optional isolated wrapper benchmarks. See README.md."""
import argparse
import json
import os
from pathlib import Path
import resource
import shutil
from statistics import median
import subprocess
import sys
import tempfile
import time
import uuid
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / ".config/stablebar"))
import builds as bar


def dashboard(home, records, methods):
    history = home / ".local/state/dotfiles/builds"
    history.mkdir(parents=True)
    project = home / "demo"
    project.mkdir()
    (project / "settings.gradle").touch()
    now = time.time()
    for i in range(records):
        (history / f"{os.getpid()}-{i}.json").write_text(json.dumps(dict(
            project="demo", path=str(project), tool="All tests", kind="test", result="passed",
            start=now-i-1, end=now-i, passed=10, skipped=0, failed=0)))
    with patch.multiple(bar, ROOT=history, BRIDGE=home/"socket", PROJECTS=home/"auto"):
        bar.cycle_files(str(project))[0].write_text(json.dumps({
            f":test|demo.Foo{i//10}Test.test{i}": dict(red=0, seen=i) for i in range(methods)}))
        snapshots, cycles = bar.SnapshotCache(), bar.TestCache()
        rows = []
        for _ in range(51):
            t, cpu = time.monotonic(), time.process_time()
            view = bar.widget(bar.activity(now, snapshots), now, (now, str(project), "demo", True), cycles=cycles)
            json.dumps(view, ensure_ascii=False, separators=(",", ":"))
            rows.append(((time.monotonic()-t)*1000, (time.process_time()-cpu)*1000))
        print(f"{records} runs, {methods} methods: ms wall/CPU cold", [round(x, 2) for x in rows[0]],
              "warm median", [round(median(x), 2) for x in zip(*rows[1:])],
              "peak RSS MiB", round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 2**20, 1))


def gradle(home, original, pattern, worker):
    project = home / "checkout"
    shutil.copytree(original, project, symlinks=True, ignore=shutil.ignore_patterns(
        ".git", ".gradle", ".idea", "build", "target", "out", "node_modules", ".env*"))
    if any(p.is_symlink() for p in project.rglob("*")):
        raise ValueError("Use a checkout without symlinks for isolation")
    state = home / "state"
    for iteration in range(3):
        uid = str(uuid.uuid4())
        args = ["auto", "demo", uid, state, "--confirm", ":test", "--rerun", "--tests", pattern] if pattern else [
            "test", "demo", uid, state, ""]
        start = time.monotonic()
        with subprocess.Popen([worker, *args], cwd=project, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE) as process:
            if pattern:
                if process.stdout.readline() != b"dotfiles:ready\n":
                    raise RuntimeError("Use a worker with automatic request admission")
                process.stdin.write(b"\x01")
                process.stdin.flush()
                if process.stdout.readline() != b"dotfiles:finished\n":
                    raise RuntimeError("Missing completion")
                process.stdin.close()
            if process.wait(timeout=150):
                raise RuntimeError(process.stderr.read().decode()[-1000:])
            result = json.loads((state / f"{process.pid}-{uid}.json").read_text())
        if result["result"] != "passed":
            raise RuntimeError(result["result"])
        print("warm" if iteration else "first", result["passed"], "passed in",
              round(time.monotonic()-start, 3), "s; testClasses after",
              round(result["testClassesAt"]-result["start"], 3), "s", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkout", type=Path)
    parser.add_argument("--tests")
    parser.add_argument("--worker", type=Path, default=bar.WORKER/"run")
    parser.add_argument("--records", type=int, default=250)
    parser.add_argument("--methods", type=int, default=1000)
    options = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        if options.checkout:
            gradle(Path(tmp), options.checkout.resolve(), options.tests, options.worker.resolve())
        else:
            dashboard(Path(tmp), options.records, options.methods)
