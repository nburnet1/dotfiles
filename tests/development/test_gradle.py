"""Opt-in integration suite. Uses the checkout wrapper only in a temporary fixture."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest
import uuid
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
WORKER = Path.home() / ".local/share/dotfiles/gradle-runner"
JDK = Path("/Applications/IntelliJ IDEA.app/Contents/jbr/Contents/Home")


@unittest.skipUnless(os.environ.get("DEV_TEST_WRAPPER"), "set DEV_TEST_WRAPPER to a Gradle 9 checkout")
class Gradle(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.project = base / "example checkout"
        self.state = base / "state"
        self.worker = base / "worker"
        self.worker.mkdir()
        self.state.mkdir()
        for jar in WORKER.glob("*.jar"):
            if jar.name != "client.jar":
                (self.worker / jar.name).symlink_to(jar)
        src = ROOT / ".config/intellij"
        shutil.copy2(src / "run-gradle", self.worker / "run")
        (self.worker / "run").chmod(0o700)
        subprocess.run([JDK / "bin/javac", "-proc:none", "-cp", str(self.worker / "*"), "-d", base / "out",
                        src / "QuietGradle.java", src / "Tdd.java"], check=True)
        subprocess.run(["/usr/bin/zip", "-qr", self.worker / "client.jar", "."], cwd=base / "out", check=True)
        wrapper = Path(os.environ["DEV_TEST_WRAPPER"])
        shutil.copytree(wrapper / "gradle/wrapper", self.project / "gradle/wrapper")
        shutil.copy2(wrapper / "gradlew", self.project)
        self.write("settings.gradle", "rootProject.name='demo'\ninclude 'sub'\n")
        self.write("build.gradle", """
allprojects {
    apply plugin: 'java'
    repositories { mavenCentral() }
    dependencies {
        testImplementation platform('org.junit:junit-bom:6.0.0')
        testImplementation 'org.junit.jupiter:junit-jupiter'
        testRuntimeOnly 'org.junit.platform:junit-platform-launcher'
    }
    test { useJUnitPlatform() }
}
""")
        self.write("src/main/java/Calc.java", "class Calc { static int value() { return 42; } }")
        self.write("src/test/java/CalcTest.java", """
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;
class CalcTest {
    @Test void check() throws Exception {
        System.out.println("worker=" + ProcessHandle.current().pid());
        if (new java.io.File("slow").exists()) Thread.sleep(30000);
        assertEquals(42, Calc.value());
    }
    @Test void another() {}
}""")
        self.write("sub/src/test/java/OtherTest.java",
                   "class OtherTest { @org.junit.jupiter.api.Test void sanity() {} }")

    def write(self, path, text):
        f = self.project / path
        f.parent.mkdir(exist_ok=True, parents=True)
        f.write_text(text)

    def launch(self, action, *args, confirm=False):
        uid = str(uuid.uuid4())
        p = subprocess.Popen([self.worker / "run", action, "demo", uid, self.state, "--confirm" if confirm else "", *args],
                             cwd=self.project, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.addCleanup(self.close, p)
        return p, self.state / f"{p.pid}-{uid}.json"

    @staticmethod
    def close(p):
        p.stdin.close()
        if p.poll() is None:
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
        p.stdout.close()
        p.stderr.close()

    def finish(self, job, expected="passed"):
        p, snapshot = job
        # Keep stdin open for auto until the runner releases the cancellation reader.
        if not p.stdin.closed and p.poll() is None:
            import select
            self.assertTrue(select.select([p.stdout], [], [], 120)[0], "Gradle timed out")
            p.stdout.readline()
            p.stdin.close()
        if p.wait(timeout=15):
            self.fail(p.stderr.read().decode()[-2000:])
        result = json.loads(snapshot.read_text())
        self.assertEqual(result["result"], expected, result)
        return result

    def test_parity_pins_fail_retry_recovery_and_cancel(self):
        subprocess.run(["./gradlew", "test", "--rerun", "--offline", "-q"], cwd=self.project,
                       env=dict(os.environ, JAVA_HOME=str(JDK)), check=True, timeout=120)
        reports = list(self.project.glob("**/build/test-results/test/TEST-*.xml"))
        total = sum(int(ET.parse(f).getroot().get("tests")) for f in reports)
        self.assertEqual(total, 3)
        self.finish(self.launch("build"))
        self.assertEqual(self.finish(self.launch("test"))["passed"], total)
        report = self.project / "build/test-results/test/TEST-CalcTest.xml"
        pid = ET.parse(report).findtext("system-out")
        self.assertIn("worker=", pid)
        marker = next(self.state.glob("*.cycles")).with_suffix(".pin")
        marker.write_text(":test|CalcTest.*\n:sub:test|OtherTest.*\n")
        auto = ("auto", ":test", "--rerun", "--tests", "CalcTest")
        stale, snapshot = self.launch(*auto, confirm=True)
        self.assertEqual(stale.stdout.readline(), b"dotfiles:ready\n")
        stale.stdin.close()
        self.assertEqual(stale.wait(timeout=10), 0)
        self.assertFalse(snapshot.exists())
        self.assertEqual(pid, ET.parse(report).findtext("system-out"))
        run = self.launch(*auto, confirm=True)
        self.assertEqual(run[0].stdout.readline(), b"dotfiles:ready\n")
        run[0].stdin.write(b"\x01")
        run[0].stdin.flush()
        result = self.finish(run)
        self.assertEqual(result["passed"], total)
        self.assertFalse(result["missingPins"])
        self.assertNotEqual(pid, ET.parse(report).findtext("system-out"))
        self.assertEqual(self.finish(self.launch("pinned", ":sub:test|OtherTest.*"))["passed"], 1)
        path = "src/main/java/Calc.java"
        good = (self.project / path).read_text()
        self.write(path, good.replace("42", "0"))
        failure = self.finish(self.launch(*auto), "failed")
        self.assertEqual(failure["failureKeys"], [":test|CalcTest.check"])
        self.write(path, good)
        retry = self.finish(self.launch("retry"))
        self.assertEqual(retry["passed"], 1)
        self.assertEqual(retry["recovered"], failure["failureKeys"])
        self.write(path, good.replace("42", "unknown"))
        self.assertTrue(self.finish(self.launch(*auto), "failed")["issues"])
        self.write(path, good)
        self.write("slow", "")
        running = self.launch(*auto)
        self.wait_for(running, "testClassesAt")
        queued = self.launch("build")
        self.wait_for(queued, "queued")
        for job in (queued, running):
            job[1].with_suffix(".json.cancel").touch()
            self.finish(job, "stopped")
        (self.project / "slow").unlink()
        self.assertEqual(self.finish(self.launch(*auto))["passed"], total)

    def wait_for(self, job, field):
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline and job[0].poll() is None:
            if job[1].exists() and json.loads(job[1].read_text()).get(field):
                return
            time.sleep(.03)
        self.fail("Did not observe " + field)


if __name__ == "__main__":
    unittest.main()
