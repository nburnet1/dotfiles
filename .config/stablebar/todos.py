"""StableBar view of the nb todos used by todo() and fin() in .zshrc."""
import fcntl
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import time

HOME = Path.home()
STATE = HOME / ".local/state/dotfiles"
BAR = "/Applications/StableBar.app/Contents/MacOS/StableBar"
SCRIPT = str(Path(__file__).resolve())
ERROR = STATE / "todo-error"


def notebook():
    # GUI apps don't normally inherit the interactive shell's exports.
    if os.environ.get("NB_NOTEBOOK"):
        return os.environ["NB_NOTEBOOK"]
    for path in (HOME / ".zshrc.local", HOME / ".zshrc"):
        if path.is_file():
            match = re.search(r'''(?m)^export NB_NOTEBOOK=["']?([\w.-]+)''', path.read_text())
            if match:
                return match[1]
    raise ValueError("Set NB_NOTEBOOK in .zshrc.local.")


def folder(book):
    path = Path(os.environ.get("NB_DIR") or HOME / ".nb") / book / "todos"
    if not path.parent.is_dir():
        raise ValueError("Notebook unavailable: " + book)
    return path


def read_todo(path):
    with path.open(encoding="utf-8") as file:
        return re.fullmatch(r"# \[([ x])\] (.+)", file.readline().strip())


def completion_times(path):
    # nb records the actual completion in Git; a later sync can change file mtimes.
    times = {}
    try:
        log = subprocess.check_output(
            ["/usr/bin/git", "log", "-24", "--fixed-strings", "--grep=[nb] Done: todos/",
             "--format=%ct %s", "--", "todos/"],
            cwd=path.parent, stderr=subprocess.DEVNULL, text=True, timeout=2)
    except (OSError, subprocess.SubprocessError):
        return times
    for line in log.splitlines():
        match = re.fullmatch(r"(\d+) \[nb\] Done: todos/([^/]+\.todo\.md)", line)
        if match:
            times.setdefault(match[2], int(match[1]))
    return times


def widget(book):
    active, done = [], []
    directory = folder(book)
    completed = completion_times(directory)
    for path in directory.glob("*.todo.md"):
        try:
            task = read_todo(path)
            modified = path.stat().st_mtime
        except FileNotFoundError:
            continue
        if not task:
            continue
        closed = task[1] == "x"
        action = "undo" if closed else "do"
        command = shlex.join(["/usr/bin/python3", "-B", SCRIPT, action, book, path.name])
        row = {"title": task[2], "action": command}
        if closed:
            stamp = completed.get(path.name, modified)
            row["doneAt"] = time.strftime("%b %d · %H:%M", time.localtime(stamp))
            done.append((stamp, path.name, row))
        else:
            active.append((modified, path.name, row))
    # StableBar opens scrollable lists at the bottom, so put the newest row last.
    count = str(len(active))
    fields = {"count": count, "book": book, "heading": f"Open · {count}",
              "empty": "" if active else "All caught up", "recent": "Recently done" if done else "",
              "error": ""}
    if ERROR.exists() and time.time() - ERROR.stat().st_mtime < 60:
        fields["error"] = ERROR.read_text()
    return {"text": count, "fields": fields,
            "lists": {"active": [r for _, _, r in sorted(active)],
                      "done": [r for _, _, r in sorted(done)[-6:]]}}


def change(args):
    book = notebook()
    path = folder(book)
    selector = f"{book}:todos/"
    if args == ["add"]:
        title = " ".join(os.environ.get("VALUE", "").splitlines()).strip()
        if not title:
            return
        command = ["todo", "add", selector, "--title", title]
    else:
        action, target, filename = args
        if (target != book or action not in ("do", "undo") or Path(filename).name != filename
                or not filename.endswith(".todo.md")):
            raise ValueError("Todo changed. Reopen the list.")
        task = read_todo(path / filename)
        if not task or (task[1] == "x") == (action == "do"):
            return
        command = [action, selector + filename]
    env = dict(os.environ, PATH="/opt/homebrew/bin:/usr/local/bin:" + os.environ.get("PATH", ""),
               GIT_TERMINAL_PROMPT="0")
    subprocess.run(["nb", *command], cwd=HOME, env=env, check=True, timeout=45,
                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


if __name__ == "__main__":
    if len(sys.argv) == 1:
        try:
            print(json.dumps(widget(notebook())))
        except (OSError, ValueError) as error:
            print(json.dumps({"text": "!", "fields": {"count": "!", "error": str(error)}}))
    else:
        STATE.mkdir(parents=True, exist_ok=True)
        with (STATE / "todos.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            ERROR.unlink(missing_ok=True)
            try:
                change(sys.argv[1:])
            except (OSError, ValueError, subprocess.SubprocessError):
                ERROR.write_text("Could not confirm the change. Check nb before retrying.")
        subprocess.run([BAR, "--trigger", "dotfiles_todos"], check=True)
