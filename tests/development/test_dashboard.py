"""Regression tests run with a disposable history and no calls to the user's IDE."""
import itertools
import json
import os
from pathlib import Path
import shlex
import select
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / ".config/stablebar"))
import builds as bar


class Dashboard(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.root = self.home / "history"
        self.root.mkdir()
        self.project = self.home / "project with spaces"
        self.project.mkdir()
        (self.project / "settings.gradle").touch()
        self.path = str(self.project)
        paths = patch.multiple(bar, ROOT=self.root, PROJECTS=self.home / "enabled",
                               BRIDGE=self.home / "control.sock", IDEA_HISTORY=self.home / "testHistory")
        paths.start()
        self.addCleanup(paths.stop)
        self.now = time.time()
        self.info = dict(id="slot", token="slot:1", name="App", choices=[], state="Running",
                         running=True, busy=False, autoRestart=True, watching=True)

    def snapshot(self, key, result="passed", **kw):
        value = dict(project="demo", path=self.path, start=self.now-1, end=self.now,
                     kind="test", tool="All tests", passed=1, skipped=0, failed=0, result=result)
        value.update(kw)
        dest = self.root / f"{os.getpid()}-{key}.json"
        tmp = dest.with_suffix(".tmp")
        tmp.write_text(json.dumps(value))
        tmp.replace(dest)
        return dest

    def widget(self, build=True):
        return bar.widget(bar.activity(self.now), self.now, (self.now, self.path, "demo", build), self.info)

    def test_toggle_matrix_and_actions(self):
        for build, tests, restart in itertools.product([True, False], repeat=3):
            with self.subTest(build=build, tests=tests, restart=restart):
                bar.PROJECTS.write_text(self.path if tests else "")
                self.info.update(autoRestart=restart, watching=restart)
                f = self.widget(build)["fields"]
                for name, enabled in [("Build", build), ("Tests", tests), ("Restart", restart)]:
                    self.assertEqual(f["auto"+name], "On" if enabled else "Off")
                    cmd = shlex.split(f["toggle"+name])
                    self.assertIn(self.path, cmd)
                    verb = ("disable-auto" if enabled else "enable-auto") if name == "Restart" else (
                        "--pause-" if enabled else "--enable-") + name.lower()
                    self.assertIn(verb, cmd)
                self.assertIn("restart", shlex.split(f["runApp"]))
                self.assertIn("--ghostty", shlex.split(f["openConsole"]))

    def test_toggle_shortcuts_follow_available_controls(self):
        for build, tests in itertools.product([True, False], repeat=2):
            bar.PROJECTS.write_text(self.path if tests else "")
            current = (self.now, self.path, "demo", build)
            with patch.object(bar, "idea_project", return_value=current), patch.object(bar.subprocess, "run") as run:
                for name, enabled in [("build", build), ("tests", tests)]:
                    bar.shortcut("auto-" + name)
                    run.assert_called_once()
                    verb = ("--pause-" if enabled else "--enable-") + name
                    self.assertEqual(run.call_args.args[0][-2:], [verb, self.path])
                    run.reset_mock()
        (self.project / "settings.gradle").unlink()
        with patch.object(bar, "idea_project", return_value=current), patch.object(bar.subprocess, "run") as run:
            bar.shortcut("auto-tests")
            run.assert_not_called()

    def test_idle_busy_and_disconnected(self):
        self.info.update(running=False, state="Stopped", watching=False)
        f = self.widget()["fields"]
        self.assertEqual(f["autoRestart"], "Idle")
        self.assertIn("enable-auto", f["toggleRestart"])
        self.assertIn("start", shlex.split(f["runApp"]))
        self.assertNotIn("stopApp", f)
        self.info.update(busy=True)
        self.assertFalse(set(self.widget()["fields"]) & {"runApp", "toggleRestart", "stopApp"})
        f = bar.widget([], self.now)["fields"]
        self.assertNotIn("runApp", f)
        self.assertEqual(f["appIcon"], "questionmark.circle")

    def test_multi_app_targeting_and_settings(self):
        other = dict(id="second", token="second:3", name="Designer", state="Running",
                     busy=False, running=True, watching=False, autoRestart=True)
        module = "tools 'back end' $HOME"
        self.info.update(apps=[other], choices=[dict(name="Designer", type="Application", id="second",
                                                     state="Running", pinned=True)],
                         options=[dict(name=module, kind="Module", action="watch", id="m:"+module),
                                  dict(name=":tools:jar", kind="Before restart", action="remove-task",
                                       id="t::tools:jar")])
        w = self.widget()
        row, = w["lists"]["apps"]
        self.assertEqual(row["autoLabel"], "Auto · Idle")
        self.assertEqual(shlex.split(row["openConsole"])[-2:], ["--ghostty", "second"])
        for field, verb in [("runApp", "restart"), ("stopApp", "stop"), ("toggleRestart", "enable-auto")]:
            self.assertEqual(shlex.split(row[field])[-3:], ["row-"+verb, self.path, "second:3"])
            self.assertEqual(shlex.split(w["fields"][field])[-1], "slot:1")
        self.assertEqual(shlex.split(row["choose"])[-3:], ["choose", self.path, "second"])
        self.assertEqual(shlex.split(w["lists"]["configurations"][0]["pinApp"])[-3:],
                         ["unpin-app", self.path, "second"])
        options = {item["name"]: shlex.split(item["edit"])[-3:] for item in w["lists"]["restartOptions"]}
        self.assertEqual(options[module], ["watch", self.path, "slot:1|m:"+module])
        self.assertEqual(options[":tools:jar"], ["remove-task", self.path, "slot:1|t::tools:jar"])
        other.update(busy=True)
        self.assertFalse(set(self.widget()["lists"]["apps"][0]) & {"runApp", "stopApp", "toggleRestart"})
        self.info.update(apps=[])
        self.assertNotIn("moreApps", self.widget()["fields"])

    def test_legacy_bridge_keeps_single_app_layout(self):
        self.info["choices"] = [dict(id="slot", name="App", type="Application", state="Running")]
        w = self.widget()
        self.assertNotIn("pinApp", w["lists"]["configurations"][0])
        self.assertFalse(set(w["fields"]) & {"moreApps", "restartSettings"})
        self.assertIn("runApp", w["fields"])

    def test_history_replacement_expiry_and_isolation(self):
        self.snapshot(1, "failed", path=str(self.home / "different"))
        self.snapshot(2, end=self.now-87000)
        current = self.snapshot(3, "running")
        self.assertEqual(self.widget()["fields"]["testState"], "running")
        self.snapshot(3, "passed", passed=8)
        w = self.widget()
        self.assertEqual(len(w["lists"]["runs"]), 1)
        self.assertIn("8 passed", w["fields"]["testDetail"])
        current.unlink()
        self.assertEqual(self.widget()["fields"]["testState"], "idle")

    def test_compilation_is_not_packaging(self):
        self.snapshot(4, "running", testClassesAt=self.now, total=2)
        w = self.widget()
        self.assertEqual(w["fields"]["buildDetail"], "Compiled for tests")
        self.assertEqual(w["values"]["testProgress"], 0.5)
        self.assertEqual(len(w["lists"]["runs"]), 1)

    def test_new_diagnostics_and_recovery(self):
        src = self.project / "src/main/java/Example.java"
        src.parent.mkdir(parents=True)
        src.touch()
        issues = [dict(file=str(src), line=3, column=4, warning=w, message="problem") for w in (True, False)]
        self.snapshot(5, "failed", kind="build", tool="IDEA auto-compile", issues=issues)
        w = self.widget()
        self.assertIn("--line 3", w["lists"]["errors"][0]["open"])
        self.assertTrue(w["fields"]["warningHeading"])
        self.snapshot(5, kind="build", tool="IDEA auto-compile", issues=[])
        self.assertFalse(self.widget()["lists"].get("errors"))

    def test_pin_and_debug_target(self):
        key = ":sub:test|sample.QueueTest"
        history, marker = bar.cycle_files(self.path)
        history.write_text(json.dumps({key+".offer": dict(red=2, seen=4)}))
        self.snapshot(6, "failed", failed=1, failures=["QueueTest.offer"], failureKeys=[key+".offer"],
                      locations=["java:test://sample.QueueTest"], frames=["QueueTest.java:23"])
        row = self.widget()["lists"]["failures"][0]
        self.assertIn(key+".offer", shlex.split(row["debug"]))
        self.assertIn(key, shlex.split(row["pin"]))
        marker.write_text(key+".*\n")
        self.assertIn("runPinned", self.widget()["fields"])
        self.assertEqual(self.widget()["lists"]["failures"][0]["pin"], "")

    def test_sanitized_console(self):
        self.assertEqual(bar.console_text("a\033]52;c;data\007\033[31mb\033[0m\r\n"), "ab\n")

    def test_offline_and_untrusted_cannot_launch(self):
        offline = (self.now, self.path, "demo")
        self.assertNotIn("runTests", bar.widget([], self.now, offline)["fields"])
        for current in (None, offline, (self.now, self.path+"-elsewhere", "other", True)):
            with patch.object(bar, "idea_project", return_value=current), patch.object(bar.subprocess, "Popen") as launch:
                if current is None or current == offline:
                    bar.shortcut("auto-build")
                    bar.shortcut("auto-tests")
                bar.manual_run(self.path, "test")
                bar.set_tests(self.path, True)
                launch.assert_not_called()
                self.assertFalse(bar.PROJECTS.exists())

    def test_report_cache_invalidation_and_navigation(self):
        report = self.project / "build/test-results/test/TEST-DemoTest.xml"
        source = self.project / "src/test/java/sample/DemoTest.java"
        for file in (report, source):
            file.parent.mkdir(parents=True)
            file.touch()
        report.write_text('<testsuite tests="2" failures="1"><testcase classname="sample.DemoTest" name="go">'
                          '<failure>at sample.DemoTest.go(DemoTest.java:23)</failure></testcase></testsuite>')
        bar.PROJECTS.write_text(self.path)
        with patch.object(bar.ET, "parse", wraps=bar.ET.parse) as parse:
            for _ in range(2):
                row = self.widget()["lists"]["failures"][0]
                self.assertEqual(shlex.split(row["open"])[-3:], ["--line", "23", str(source)])
            self.assertEqual(parse.call_count, 1)
            report.write_text('<testsuite tests="2" failures="0"/>')
            self.assertIn("2 passed", self.widget()["fields"]["testDetail"])
            self.assertEqual(parse.call_count, 2)

    def test_cache_replacement_does_not_mutate_previous_view(self):
        cache = bar.SnapshotCache()
        self.snapshot(1, "running", tool="IDEA tests", failures=["[root].offer"],
                      locations=["java:test://sample.QueueTest"])
        first = bar.activity(self.now, cache)
        self.assertEqual(first[0]["failures"], ["QueueTest.offer"])
        self.assertEqual(next(iter(cache.entries.values()))[1]["failures"], ["[root].offer"])
        first[0]["result"] = "stopped"
        self.assertEqual(bar.activity(self.now, cache)[0]["result"], "running")
        self.snapshot(1, "passed").touch()
        self.assertEqual(bar.activity(self.now, cache)[0]["result"], "passed")

    def test_cached_class_actions_track_pin_changes_and_project(self):
        cache = bar.TestCache()
        key = ":test|demo.QueueTest"
        def rows(path):
            return bar.widget([], self.now, (self.now, path, "demo", True), self.info,
                              cycles=cache)["lists"]["classes"]
        for project in (self.project, self.home / "second"):
            project.mkdir(exist_ok=True)
            (project / "settings.gradle").touch()
            path = str(project)
            history, marker = bar.cycle_files(path)
            history.write_text(json.dumps({key+".test": dict(red=0, seen=1)}))
            first = rows(path)
            self.assertEqual(rows(path), first)
            self.assertIn(path, shlex.split(first[0]["select"]))
            marker.write_text(key+".*\n")
            self.assertEqual(rows(path)[0]["button"], "Unpin")
            marker.unlink()
            self.assertEqual(rows(path)[0]["button"], "Pin")
            history.write_text(json.dumps({key+".new": dict(red=1, seen=2)}))
            self.assertIn("1 failing", rows(path)[0]["status"])

    def test_stream_burst_and_idle(self):
        self.root = self.home / ".local/state/dotfiles/builds"
        p = subprocess.Popen([sys.executable, "-B", bar.__file__, "--dashboard"],
                             env=dict(os.environ, HOME=str(self.home)), stdout=subprocess.PIPE, bufsize=0)

        def read():
            self.assertTrue(select.select([p.stdout], [], [], 3)[0])
            return json.loads(p.stdout.readline())["fields"]

        try:
            self.assertEqual(read()["testState"], "idle")
            for i in range(30):
                self.snapshot(1, passed=i+1)
            self.assertIn("30 passed", read()["testDetail"])
            self.assertFalse(select.select([p.stdout], [], [], .25)[0])
            self.snapshot(1, "running")
            self.assertEqual(read()["testState"], "running")
            self.assertEqual(read()["testState"], "running")
            self.snapshot(1, "failed", failed=1, passed=0)
            self.assertEqual(read()["testState"], "failed")
            self.assertFalse(select.select([p.stdout], [], [], 1.2)[0])
            self.assertIsNone(p.poll())
        finally:
            p.terminate()
            p.wait(timeout=3)
            p.stdout.close()


if __name__ == "__main__":
    unittest.main()
