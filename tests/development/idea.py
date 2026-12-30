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
    if os.environ.get("DEV_TEST_WRAPPER"):
        gradle_fixture(work / "launcher", Path(os.environ["DEV_TEST_WRAPPER"]))


def gradle_fixture(root, wrapper):
    shutil.copytree(wrapper / "gradle/wrapper", root / "gradle/wrapper")
    shutil.copy2(wrapper / "gradlew", root)
    (root / "settings.gradle").write_text("""
rootProject.name = 'launcher'
include 'sdk', 'server', 'extension'
project(':server').projectDir = file('remapped')
""")
    (root / "build.gradle").write_text("""
plugins { id 'application' }
application { mainClass = 'Main' }
dependencies { implementation project(':sdk') }
project(':extension') { apply plugin: 'java' }
gradle.taskGraph.whenReady { graph ->
    if (graph.hasTask(':extension:jar')) file('packages').append('jar\\n')
}
tasks.named('classes') {
    doLast {
        assert project.findProperty('sample') == 'enabled'
        assert System.getenv('TEST_MARKER') == 'preserved'
    }
}
project(':sdk') {
    apply plugin: 'java'
    tasks.register('bootRun') {}
}
project(':server') {
    apply plugin: 'java'
    tasks.register('bootRun', JavaExec) {
        classpath = sourceSets.main.runtimeClasspath
        mainClass = 'Server'
    }
}
""")
    for file, source in {
        "src/main/java/Main.java": '''public class Main {
            public static void main(String[] args) throws Exception {
                System.out.println("root-" + Sdk.value() + "-" + args[0] + "-" + System.getenv("TEST_MARKER"));
                var jar = java.nio.file.Path.of("extension/build/libs/extension.jar");
                if (java.nio.file.Files.exists(jar)) {
                    try (var loader = new java.net.URLClassLoader(new java.net.URL[]{jar.toUri().toURL()})) {
                        var value = loader.loadClass("Extension").getMethod("value").invoke(null);
                        System.out.println("loaded-" + value + "-" +
                            new String(loader.getResourceAsStream("marker.txt").readAllBytes()).trim());
                    }
                }
                Thread.sleep(90000);
            }
        }''',
        "extension/src/main/java/Extension.java": 'public class Extension { public static String value() { return "alpha"; } }',
        "extension/src/main/resources/marker.txt": "original",
        "extension/src/test/java/ExtensionTest.java": "class ExtensionTest {}",
        "sdk/src/main/java/Sdk.java": 'public class Sdk { public static String value() { return "first"; } }',
        "remapped/src/main/java/Server.java": '''public class Server {
            public static void main(String[] args) throws Exception {
                System.out.println("server-first");
                if (args.length > 0) {
                    var url = java.nio.file.Path.of(args[0]).toUri().toURL();
                    try (var loader = new java.net.URLClassLoader(new java.net.URL[]{url})) {
                        System.out.println("plugin-" + loader.loadClass("Extension").getMethod("value").invoke(null));
                    }
                }
                Thread.sleep(90000);
            }
        }''',
    }.items():
        path = root / file
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source + "\n")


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
    env = dict(os.environ, HOME=str(work))
    if env.get("DEV_TEST_WRAPPER"):
        env.setdefault("GRADLE_USER_HOME", str(Path.home() / ".gradle"))
    out = subprocess.run(command, cwd=work, env=env, timeout=180,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    lines = out.stdout.splitlines()
    for line in lines:
        if line.startswith("CHECK "):
            print(line)
    if out.returncode or "CHECK passed" not in lines:
        print("\n".join(l[:500] for l in lines if "AssertionError" in l or "Caused by:" in l)[-1400:])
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
