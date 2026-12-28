"""Compile the plugin and exercise it in a separate headless IDEA profile."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
SRC = HERE.parents[1] / ".config/intellij"
IDE = Path("/Applications/IntelliJ IDEA.app/Contents")
JDK = IDE / "jbr/Contents/Home"


def compile_plugin(work):
    classes = work / "classes"
    cp = ":".join(str(IDE / p) for p in ("lib/*", "plugins/java/lib/modules/*", "plugins/java/lib/*",
                  "plugins/gradle-plugin/lib/*", "plugins/junit/lib/*", "plugins/platform-testRunner-plugin/lib/modules/*"))
    sources = [p for p in SRC.glob("*.java") if p.stem not in ("Tdd", "QuietGradle")]
    subprocess.run([JDK / "bin/javac", "-proc:none", "-classpath", cp, "-d", classes,
                    *sources, HERE / "IdeaCheck.java"], check=True)
    (work / "ExampleTest.java").write_text('''class ExampleTest {
    static void verify() {
        int actual = 3;
        if (actual != 4) throw new AssertionError();
    }
    public static void main(String[] args) {
        for (int i=0;i<2;i++) try { verify(); } catch (AssertionError expected) {}
    }
}
''')
    cp = f"{work}:{classes}:{cp}"
    subprocess.run([JDK / "bin/javac", "-g", "-proc:none", "-classpath", cp, "-d", work,
                    work / "ExampleTest.java", HERE / "BreakpointCheck.java"], check=True)
    subprocess.run([JDK / "bin/java", "-cp", cp, "local.dotfiles.BreakpointCheck"],
                   cwd=work, timeout=30, check=True)
    dest = work / "plugins/check/lib/check.jar"
    dest.parent.mkdir(parents=True)
    with zipfile.ZipFile(dest, "w") as jar:
        for f in classes.rglob("*.class"):
            jar.write(f, f.relative_to(classes))
        manifest = (SRC / "build-status.xml").read_text().replace("</extensions>",
            '<appStarter id="dotfilesCheck" implementation="local.dotfiles.IdeaCheck"/></extensions>')
        jar.writestr("META-INF/plugin.xml", manifest)


def fixture(work):
    project = work / "demo"
    (project / ".idea").mkdir(parents=True)
    (project / ".idea/misc.xml").write_text('''<project version="4">
<component name="ProjectRootManager" version="2" project-jdk-name="test-jdk" project-jdk-type="JavaSDK">
<output url="file://$PROJECT_DIR$/out"/></component></project>''')
    (project / ".idea/modules.xml").write_text('''<project version="4">
<component name="ProjectModuleManager"><modules>
<module fileurl="file://$PROJECT_DIR$/demo.iml" filepath="$PROJECT_DIR$/demo.iml"/>
<module fileurl="file://$PROJECT_DIR$/other/other.iml" filepath="$PROJECT_DIR$/other/other.iml"/>
</modules></component></project>''')
    (project / "demo.iml").write_text('''<module type="JAVA_MODULE" version="4">
<component name="NewModuleRootManager" inherit-compiler-output="true">
<content url="file://$MODULE_DIR$">
<sourceFolder url="file://$MODULE_DIR$/src/main/java" isTestSource="false"/>
<sourceFolder url="file://$MODULE_DIR$/src/test/java" isTestSource="true"/>
</content><orderEntry type="inheritedJdk"/><orderEntry type="sourceFolder" forTests="false"/>
<orderEntry type="module-library" scope="TEST"><library>
<CLASSES><root url="jar://$MODULE_DIR$/junit.jar!/" /></CLASSES>
</library></orderEntry>
</component></module>''')
    shutil.copy2(IDE / "plugins/junit/lib/intellij.libraries.junit4.jar", project / "junit.jar")
    other = project / "other"
    (other / "src/main/java").mkdir(parents=True)
    (other / "other.iml").write_text((project / "demo.iml").read_text())
    (other / "src/main/java/Other.java").write_text("class Other {}\n")
    for kind in ("main", "test"):
        (project / "src" / kind / "java").mkdir(parents=True)
    (project / "src/main/java/Main.java").write_text(
        "public class Main { public static void main(String[] args) throws Exception {"
        'System.out.println("one"); Thread.sleep(60000); } }\n')
    (project / "src/test/java/CallerTest.java").write_text(
        'public class CallerTest { @org.junit.Test public void check() { '
        'System.out.println("one" + Main.class); } }\n')
    # Record IDEA's automatic requests. test_gradle.py independently runs the
    # real Tooling API worker against fresh, isolated multi-module fixtures.
    runner = work / ".local/share/dotfiles/gradle-runner/run"
    runner.parent.mkdir(parents=True)
    runner.write_text('''#!/bin/bash
if [[ -e hold ]]; then
    touch waiting
    read -t 8 < hold
fi
echo dotfiles:ready
read -n 1 || exit 0
echo "$@" >> requests
if [[ -e running ]]; then read -t 8 < running; fi
echo dotfiles:finished
''')
    runner.chmod(0o700)
    (work / ".config/stablebar").mkdir(parents=True)


def check(work):
    compile_plugin(work)
    fixture(work)
    (work / "config/options").mkdir(parents=True)
    launch = json.loads((IDE / "Resources/product-info.json").read_text())["launch"][0]
    opts = [v.replace("$APP_PACKAGE", str(IDE.parent)) for v in launch["additionalJvmArguments"]]
    cp = ":".join(str(IDE / "lib" / s) for s in launch["bootClassPathJarNames"])
    command = [JDK / "bin/java", *opts, "-Xmx1536m", "-Djava.awt.headless=true", "-Dsplash=false",
               "-Didea.home.path="+str(IDE), "-Duser.home="+str(work),
               *[f"-Didea.{k}.path={work}/{k}" for k in ("config", "plugins", "system", "log")],
               "-cp", cp, launch["mainClass"], "dotfilesCheck"]
    out = subprocess.run(command, cwd=work, env=dict(os.environ, HOME=str(work)), timeout=100,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    lines = out.stdout.splitlines()
    for line in lines:
        if line.startswith("CHECK "):
            print(line)
    if out.returncode or "CHECK passed" not in lines:
        if (work / "log/idea.log").exists():
            log = (work / "log/idea.log").read_text(errors="replace").splitlines()
            print("\n".join(l[:240] for l in log if " ERROR " in l or "local.dotfiles." in l)[-1100:])
        print("\n".join(lines[-30:])[-2800:])
        raise SystemExit("Headless IDEA check failed")


if __name__ == "__main__":
    # Darwin's sockaddr_un limits the complete bridge path to 103 bytes.
    short = Path.home() / ".cache/dotfiles"
    short.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=short, prefix="idea-") as tmp:
        check(Path(tmp))
