package local.dotfiles;

import com.intellij.execution.RunManager;
import com.intellij.execution.DefaultExecutionTarget;
import com.intellij.task.ProjectTaskListener;
import com.intellij.task.ProjectTaskContext;
import com.google.gson.Gson;
import com.google.gson.JsonObject;
import com.intellij.execution.application.ApplicationConfiguration;
import com.intellij.execution.application.ApplicationConfigurationType;
import com.intellij.ide.trustedProjects.TrustedProjects;
import com.intellij.openapi.application.*;
import com.intellij.openapi.module.ModuleManager;
import com.intellij.openapi.fileEditor.FileDocumentManager;
import com.intellij.openapi.externalSystem.importing.ImportSpecBuilder;
import com.intellij.openapi.externalSystem.util.ExternalSystemUtil;
import com.intellij.openapi.externalSystem.service.execution.ProgressExecutionMode;
import org.jetbrains.plugins.gradle.service.execution.GradleExternalTaskConfigurationType;
import org.jetbrains.plugins.gradle.service.execution.GradleRunConfiguration;
import org.jetbrains.plugins.gradle.settings.*;
import org.jetbrains.plugins.gradle.util.GradleConstants;
import com.intellij.openapi.vfs.LocalFileSystem;
import com.intellij.openapi.command.WriteCommandAction;
import com.intellij.openapi.project.ProjectManager;
import com.intellij.openapi.project.Project;
import com.intellij.openapi.projectRoots.JavaSdk;
import com.intellij.openapi.projectRoots.ProjectJdkTable;
import com.intellij.openapi.roots.ProjectRootManager;
import java.nio.file.*;
import java.nio.channels.*;
import java.net.*;
import java.io.*;
import java.util.function.BooleanSupplier;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.List;

/** Test-only command line entry point; never included by the production installer. */
public final class IdeaCheck implements ApplicationStarter {
    private static final Path HOME = Path.of(System.getProperty("user.home"));
    private static final Path SOCKET = HOME.resolve(".local/state/dotfiles/idea/control.sock");
    private static final Gson JSON = new Gson();
    private static String target;

    private static void waitFor(String message, BooleanSupplier ready) throws Exception {
        long end = System.nanoTime()+TimeUnit.SECONDS.toNanos(20);
        while (!ready.getAsBoolean()) {
            if (System.nanoTime()>end) throw new AssertionError(message+" "+status()+" "+logs());
            Thread.sleep(50);
        }
    }

    private static SocketChannel request(String action) throws IOException {
        return request(action, null);
    }

    private static SocketChannel request(String action, String address) throws IOException {
        var client = SocketChannel.open(UnixDomainSocketAddress.of(SOCKET));
        var data = new JsonObject();
        data.addProperty("action", action);
        data.addProperty("path", HOME.resolve("demo").toString());
        if (address != null) data.addProperty("target", address);
        else if (action.equals("choose") || action.equals("logs") || action.endsWith("-logs")) data.addProperty("target", target);
        else if (!action.equals("status") && !action.endsWith("-build"))
            data.addProperty("target", status().get("token").getAsString());
        var writer = Channels.newWriter(client, java.nio.charset.StandardCharsets.UTF_8);
        writer.write(data+"\n");
        writer.flush();
        return client;
    }

    private static String response(String action) {
        try (var client = request(action)) {
            return new BufferedReader(Channels.newReader(client, java.nio.charset.StandardCharsets.UTF_8)).readLine();
        } catch (IOException e) {
            throw new AssertionError(e);
        }
    }

    private static JsonObject status() {
        return JSON.fromJson(response("status"), JsonObject.class).getAsJsonObject("execution");
    }

    private static void command(String action) {
        if (!"true".equals(response(action))) throw new AssertionError("Command failed: "+action);
    }

    private static String logs() {
        return JSON.fromJson(response("logs"), JsonObject.class).get("text").getAsString();
    }

    private static JsonObject send(String action, String address) {
        try (var client = request(action, address)) {
            var line = new BufferedReader(Channels.newReader(client, java.nio.charset.StandardCharsets.UTF_8)).readLine();
            if ("true".equals(line)) return null;
            return JSON.fromJson(line, JsonObject.class);
        } catch (IOException e) {
            throw new AssertionError(e);
        }
    }

    private static void save(Project project, String path, String from, String to) {
        var source = LocalFileSystem.getInstance().refreshAndFindFileByNioFile(HOME.resolve("demo").resolve(path));
        ApplicationManager.getApplication().invokeAndWait(() -> {
            var files = FileDocumentManager.getInstance();
            var document = files.getDocument(source);
            if (!document.getText().contains(from)) throw new AssertionError("Unexpected content "+path);
            WriteCommandAction.runWriteCommandAction(project, () -> document.setText(document.getText().replace(from, to)));
            files.saveDocument(document);
        });
    }

    private static int requests() {
        try { return Files.readAllLines(HOME.resolve("demo/requests")).size(); }
        catch (IOException e) { throw new UncheckedIOException(e); }
    }

    public int getRequiredModality() { return NOT_IN_EDT; }
    public boolean isHeadless() { return true; }
    public void main(List<String> args) {
        try {
            check();
            System.out.println("CHECK passed");
            System.exit(0);
        } catch (Throwable t) {
            t.printStackTrace();
            System.exit(1);
        }
    }

    private void check() throws Exception {
        var home = Path.of(System.getProperty("user.home"));
        var root = home.resolve("demo");
        if (!Files.isRegularFile(root.resolve("demo.iml")) || !home.getFileName().toString().startsWith("idea-"))
            throw new IllegalStateException("Not the isolated fixture");
        System.out.println("CHECK isolated IDEA started");
        TrustedProjects.setProjectTrusted(root, true);
        var project = ProjectManager.getInstance().loadAndOpenProject(root.toString());
        if (project == null) throw new AssertionError("Could not open fixture");
        var app = ApplicationManager.getApplication();
        var sdk = JavaSdk.getInstance().createJdk("test-jdk", System.getProperty("java.home"), false);
        app.invokeAndWait(() -> {
            app.runWriteAction((Runnable)() -> {
                ProjectJdkTable.getInstance().addJdk(sdk);
                ProjectRootManager.getInstance(project).setProjectSdk(sdk);
            });
            var module = ModuleManager.getInstance(project).findModuleByName("demo");
            if (module == null) throw new AssertionError("Missing module");
            var manager = RunManager.getInstance(project);
            var settings = manager.createConfiguration("Demo", ApplicationConfigurationType.getInstance().getConfigurationFactories()[0]);
            var java = (ApplicationConfiguration)settings.getConfiguration();
            java.setModule(module);
            java.setMainClassName("Main");
            manager.addConfiguration(settings);
            if (!AutoRestart.supported(settings)) throw new AssertionError("Missing standard Build step");
            try {
                var clone = (ApplicationConfiguration) RunControl.environment(settings, false).getRunProfile();
                if (clone.getBeforeRunTasks().size() != 1) throw new AssertionError("Lost Build step");
            } catch (Exception e) { throw new AssertionError(e); }
            var status = project.getService(RunControl.class).status();
            if (!"Demo".equals(status.get("name"))) throw new AssertionError("Unexpected configuration");
            System.out.println("CHECK Java application recognized");
        });
        // Headless IDEA does not publish the GUI appStarted event.
        var bridge = new ProjectBridge();
        if (!Files.exists(SOCKET)) bridge.appStarted();
        waitFor("socket", () -> Files.exists(SOCKET));
        target = status().get("id").getAsString();
        var control = project.getService(RunControl.class);
        var builds = new AtomicInteger();
        var connection = project.getMessageBus().connect();
        connection.subscribe(ProjectTaskListener.TOPIC, new ProjectTaskListener() {
            @Override public void started(ProjectTaskContext context) { builds.incrementAndGet(); }
        });
        var completions = new AtomicInteger();
        app.invokeAndWait(() -> {
            var coordinator = project.getService(DevelopmentCoordinator.class);
            var settings = RunManager.getInstance(project).getAllSettings().stream()
                .filter(c -> c.getName().equals("Demo")).findFirst().orElseThrow();
            for (int i = 0; i < 2; i++) {
                coordinator.build((ApplicationConfiguration)settings.getConfiguration(), DefaultExecutionTarget.INSTANCE,
                    ok -> completions.addAndGet(ok ? 1 : -1));
            }
        });
        waitFor("shared preflight", () -> completions.get()==2);
        if (builds.get()!=1) throw new AssertionError("Expected one preflight, got "+builds.get());
        connection.disconnect();
        System.out.println("CHECK two simultaneous matching preflights shared one IDEA module build");
        var buffer = new java.util.concurrent.atomic.AtomicReference<RunControl.Console>();
        app.invokeAndWait(() -> buffer.set(control.console(target)));
        try (var client = request("stream-logs")) {
            var reader = new BufferedReader(Channels.newReader(client, java.nio.charset.StandardCharsets.UTF_8));
            if (!reader.readLine().contains("\"stream\":true")) throw new AssertionError();
            buffer.get().append("hello 🏔");
            if (!reader.readLine().contains("hello 🏔")) throw new AssertionError("Live output missing");
            command("clear-logs");
            if (!reader.readLine().contains("\"text\":\"\"") || !logs().isEmpty()) throw new AssertionError("Reset");
            buffer.get().append("after reset");
            if (!reader.readLine().contains("after reset")) throw new AssertionError("Stream stalled");
            System.out.println("CHECK subscribed, read status concurrently, cleared, resumed");
        }
        long cursor = (long)buffer.get().read(0).get("cursor");
        long started = System.nanoTime();
        String chunk = "test output 🏔\n".repeat(64);
        for (int i=0; i<20000; i++) buffer.get().append(chunk);
        var tail = buffer.get().read(cursor);
        var content = (String)tail.get("text");
        if (content.length()>RunControl.Console.LIMIT || !content.endsWith(chunk)
                || Character.isLowSurrogate(content.charAt(0)) || !Boolean.TRUE.equals(tail.get("dropped")))
            throw new AssertionError("Bad rollover");
        System.out.println("CHECK 20000 writes in "+TimeUnit.NANOSECONDS.toMillis(System.nanoTime()-started)+" ms, bounded Unicode tail");
        command("clear-logs");
        if (!logs().isEmpty()) throw new AssertionError("Cleared output returned");
        command("enable-auto");
        if (!status().get("watching").getAsBoolean()) throw new AssertionError("Did not arm");
        command("start");
        waitFor("application output", () -> logs().contains("one") || status().get("state").getAsString().matches(".*failed|Not started|Exited.*"));
        if (!logs().contains("one")) throw new AssertionError("Launch failed");
        String main = "src/main/java/Main.java";
        String test = "src/test/java/CallerTest.java";
        String initial = status().get("token").getAsString();
        save(project, main, "\"one\"", "unknown");
        waitFor("failed preflight", () -> logs().contains("build failed"));
        if (!initial.equals(status().get("token").getAsString()) || !status().get("running").getAsBoolean())
            throw new AssertionError("Lost the healthy JVM");
        save(project, main, "unknown", "\"two\"");
        waitFor("new output", () -> logs().contains("two"));
        System.out.println("CHECK compile failure kept the old JVM; corrected save ran new code");
        var allow = home.resolve(".config/stablebar/auto-test-projects");
        var state = home.resolve(".local/state/dotfiles/builds");
        Files.createDirectories(state);
        Files.createFile(root.resolve("requests"));
        com.intellij.openapi.project.DumbService.getInstance(project).runReadActionInSmartMode((Runnable)() -> {
            var scope = com.intellij.psi.search.GlobalSearchScope.projectScope(project);
            var facade = com.intellij.psi.JavaPsiFacade.getInstance(project);
            var caller = facade.findClass("CallerTest", scope);
            var mainClass = facade.findClass("Main", scope);
            if (caller == null || mainClass == null) throw new AssertionError("Missing indexed fixture");
            int references = com.intellij.psi.search.searches.ReferencesSearch.search(mainClass, scope).findAll().size();
            var annotation = facade.findClass("org.junit.Test", caller.getResolveScope());
            boolean detected = com.intellij.codeInsight.TestFrameworks.getInstance().isTestClass(caller);
            System.out.println("CHECK references="+references+" junit="+annotation+" recognized="+detected);
            if (!detected || references==0) throw new AssertionError("Missing test index");
        });
        String version = "two", testVersion = "one";
        int expected = 0;
        for (int mask=0; mask<8; mask++) {
            boolean build = (mask&4)!=0, tests = (mask&2)!=0, restart = (mask&1)!=0;
            var result = JSON.fromJson(response(build ? "enable-build" : "pause-build"), JsonObject.class);
            if (result.get("autoBuild").getAsBoolean()!=build) throw new AssertionError("Build toggle");
            Files.writeString(allow, tests ? root+"\n" : "");
            command(restart ? "enable-auto" : "disable-auto");
            var token = status().get("token").getAsString();
            String label = "version"+mask;
            long savedAt = System.nanoTime();
            save(project, main, version, "intermediate");
            save(project, main, "intermediate", label);
            version = label;
            if (restart) waitFor("restart "+mask, () -> logs().contains(label));
            else Thread.sleep(650);
            long millis = TimeUnit.NANOSECONDS.toMillis(System.nanoTime()-savedAt);
            if (logs().contains("intermediate") || restart == token.equals(status().get("token").getAsString()))
                throw new AssertionError("Unexpected restart for "+mask);
            if (tests) expected++;
            int count = expected;
            if (tests) waitFor("production batch", () -> requests()>=count);
            token = status().get("token").getAsString();
            save(project, test, testVersion, label);
            testVersion = label;
            save(project, "other/src/main/java/Other.java", "{}", "{} ");
            Thread.sleep(650);
            if (tests) expected++;
            if (requests()!=expected || !token.equals(status().get("token").getAsString()))
                throw new AssertionError("Test/unrelated batch "+mask+" requests="+requests()+" expected="+expected);
            System.out.println("CHECK build="+build+" tests="+tests+" restart="+restart
                +(restart ? " save to output "+millis+" ms" : ""));
        }
        for (String request : Files.readAllLines(root.resolve("requests")))
            if (!request.endsWith(":test --rerun --tests CallerTest")) throw new AssertionError(request);
        System.out.println("CHECK indexed caller selection without pins");
        save(project, main, version, "mustNotStart");
        command("stop");
        waitFor("manual stop", () -> status().get("state").getAsString().equals("Stopped"));
        Thread.sleep(700);
        if (status().get("watching").getAsBoolean() || logs().contains("mustNotStart")) throw new AssertionError("Stop race");
        command("enable-auto");
        save(project, main, "mustNotStart", "rearmed");
        waitFor("armed start", () -> logs().contains("rearmed"));
        command("stop");
        waitFor("manual stop", () -> !status().get("running").getAsBoolean());
        System.out.println("CHECK stop race and rearming");
        for (String gate : List.of("hold", "running")) {
            Path fifo = root.resolve(gate);
            if (new ProcessBuilder("/usr/bin/mkfifo", fifo.toString()).start().waitFor()!=0) throw new AssertionError();
            int before = requests();
            save(project, test, testVersion, gate);
            testVersion = gate;
            boolean queued = gate.equals("hold");
            waitFor("blocked request", () -> queued ? Files.exists(root.resolve("waiting")) : requests()>before);
            save(project, test, gate, "interim");
            save(project, test, "interim", "latest");
            testVersion = "latest";
            Thread.sleep(350);
            Files.writeString(fifo, "go\n");
            Files.delete(fifo);
            int wanted = before + (queued ? 1 : 2);
            waitFor("resumed", () -> requests()>=wanted);
            Thread.sleep(350);
            if (requests()!=wanted) throw new AssertionError("Duplicate after "+gate);
        }
        System.out.println("CHECK obsolete queued request rejected; one follow-up during execution");
        int count = requests();
        save(project, test, "\"latest\"", "broken(");
        Thread.sleep(500);
        if (requests()!=count) throw new AssertionError("Invalid syntax executed");
        save(project, test, "broken(", "\"corrected\"");
        waitFor("syntax recovery", () -> requests()==count+1);
        System.out.println("CHECK syntax gating and recovery");
        if (Files.exists(home.resolve("launcher"))) {
            Files.writeString(allow, "");
            response("pause-build");
            gradleCheck(project);
        }
        bridge.appWillBeClosed(false);
    }

    private static void gradleCheck(Project project) throws Exception {
        var app = ApplicationManager.getApplication();
        var root = HOME.resolve("launcher");
        TrustedProjects.setProjectTrusted(root, true);
        var linked = new GradleProjectSettings();
        linked.setExternalProjectPath(root.toString());
        linked.setDistributionType(DistributionType.DEFAULT_WRAPPED);
        linked.setGradleJvm("test-jdk");
        var imported = new CompletableFuture<Void>();
        app.invokeAndWait(() -> {
            GradleSettings.getInstance(project).linkProject(linked);
            ExternalSystemUtil.refreshProject(root.toString(),
                new ImportSpecBuilder(project, GradleConstants.SYSTEM_ID)
                    .use(ProgressExecutionMode.IN_BACKGROUND_ASYNC).withImportProjectData(true).withCallback(imported));
        });
        imported.get(55, TimeUnit.SECONDS);
        app.invokeAndWait(() -> {
            var manager = RunManager.getInstance(project);
            var factory = GradleExternalTaskConfigurationType.getInstance().getConfigurationFactories()[0];
            var settings = manager.createConfiguration("launcher [run]", factory);
            var run = (GradleRunConfiguration)settings.getConfiguration();
            run.getSettings().setExternalProjectPath(root.toString());
            run.getSettings().setEnv(java.util.Map.of("TEST_MARKER", "preserved"));
            for (String task : List.of("test", "clean run", "run build", "run -x classes", "run --dry-run",
                    "run --continuous", "bootRun", ":missing:run", "run --args=example test")) {
                run.setRawCommandLine(task);
                if (AutoRestart.supported(settings)) throw new AssertionError("Unsafe task: "+task);
            }
            for (String task : List.of("run", ":run", "run --args=example -Psample=previous")) {
                run.setRawCommandLine(task);
                var plan = GradleRestart.resolve(run);
                if (plan == null || !plan.classes().equals(":classes") || !plan.module().getName().equals("launcher.main"))
                    throw new AssertionError("Wrong target for "+task+": "+plan);
            }
            var prepared = (GradleRunConfiguration)run.clone();
            run.setRawCommandLine("run --args=example -Psample=enabled");
            if (GradleRestart.sameLaunch(run, prepared)) throw new AssertionError("Stale Gradle properties");
            manager.addConfiguration(settings);
            var server = manager.createConfiguration("server [bootRun]", factory);
            var boot = (GradleRunConfiguration)server.getConfiguration();
            boot.getSettings().setExternalProjectPath(root.toString());
            boot.setRawCommandLine(":server:bootRun -Psample=enabled");
            boot.getSettings().setEnv(java.util.Map.of("TEST_MARKER", "preserved"));
            var plan = GradleRestart.resolve(boot);
            if (plan == null || !plan.classes().equals(":server:classes") || !plan.module().getName().equals("launcher.server.main"))
                throw new AssertionError("Incorrect bootRun plan: "+plan);
            manager.addConfiguration(server);
            System.out.println("CHECK resolved root and remapped Gradle launchers; rejected ambiguous and unsafe tasks");
        });
        select("launcher [run]");
        if (status().get("autoRestart").getAsBoolean()) throw new AssertionError("Inherited another launcher's watcher");
        command("enable-auto");
        command("start");
        waitFor("Gradle launch", () -> logs().contains("root-first-example-preserved"));
        System.out.println("CHECK Gradle app started");
        var token = status().get("token").getAsString();
        String sdk = root.resolve("sdk/src/main/java/Sdk.java").toString();
        save(project, sdk, "\"first\"", "unknown");
        waitFor("Gradle preflight failure", () -> logs().contains("build failed"));
        if (!token.equals(status().get("token").getAsString()) || !status().get("running").getAsBoolean())
            throw new AssertionError("Lost the running Gradle app");
        save(project, sdk, "unknown", "\"second\"");
        waitFor("Gradle restart", () -> logs().contains("root-second-example-preserved"));
        command("stop");
        waitFor("Gradle stop", () -> status().get("state").getAsString().equals("Stopped"));
        if (status().get("watching").getAsBoolean()) throw new AssertionError("Gradle stop left watcher armed");
        System.out.println("CHECK Gradle failure kept old app and recovery preserved arguments and environment");
        select("server [bootRun]");
        command("enable-auto");
        save(project, sdk, "second", "third");
        Thread.sleep(700);
        if (status().get("running").getAsBoolean() || logs().contains("server-first"))
            throw new AssertionError("Unrelated module triggered server");
        String src = root.resolve("remapped/src/main/java/Server.java").toString();
        save(project, src, "server-first", "server-second");
        waitFor("bootRun armed start", () -> logs().contains("server-second"));
        save(project, src, "server-second", "server-third");
        waitFor("bootRun restart", () -> logs().contains("server-third"));
        multiAppCheck(project, root);
        command("stop");
        waitFor("bootRun stop", () -> status().get("state").getAsString().equals("Stopped"));
        System.out.println("CHECK remapped Gradle bootRun armed start, restart and stop");
        // Like a Java Application that loads a plugin JAR outside its runtime graph.
        app.invokeAndWait(() -> {
            var manager = RunManager.getInstance(project);
            var java = manager.createConfiguration("Plugin host", ApplicationConfigurationType.getInstance().getConfigurationFactories()[0]);
            var host = (ApplicationConfiguration)java.getConfiguration();
            host.setModule(ModuleManager.getInstance(project).findModuleByName("launcher.server.main"));
            host.setMainClassName("Server");
            host.setProgramParameters(root.resolve("extension/build/libs/extension.jar").toString());
            manager.addConfiguration(java);
        });
        select("Plugin host");
        option("watch", "launcher.extension.main");
        option("add-task", ":extension:jar");
        command("enable-auto");
        String extension = root.resolve("extension/src/main/java/Extension.java").toString();
        save(project, extension, "beta", "gamma");
        waitFor("Java plugin host", () -> logs().contains("plugin-gamma"));
        save(project, extension, "gamma", "delta");
        waitFor("Java plugin host restart", () -> logs().contains("plugin-delta"));
        command("stop");
        waitFor("Java host stop", () -> status().get("state").getAsString().equals("Stopped"));
        System.out.println("CHECK Java Application watches and loads an external Gradle JAR");
    }

    private static void option(String action, String name) {
        var current = status();
        for (var item : current.getAsJsonArray("options")) {
            var row = item.getAsJsonObject();
            if (row.get("name").getAsString().equals(name) && row.get("action").getAsString().equals(action)) {
                send(action, current.get("token").getAsString()+"|"+row.get("id").getAsString());
                return;
            }
        }
        throw new AssertionError("Missing "+action+" "+name+" "+current.get("options"));
    }

    private static JsonObject otherApp(String id) {
        for (var row : status().getAsJsonArray("apps"))
            if (row.getAsJsonObject().get("id").getAsString().equals(id)) return row.getAsJsonObject();
        throw new AssertionError("Missing app "+id+" "+status());
    }

    private static void multiAppCheck(Project project, Path root) throws Exception {
        String server = target;
        select("launcher [run]");
        String host = target;
        if (!otherApp(server).get("running").getAsBoolean()) throw new AssertionError("Live server was hidden");
        send("pin-app", host);
        option("watch", "launcher.extension.main");
        option("add-task", ":extension:jar");
        ApplicationManager.getApplication().invokeAndWait(() -> {
            var config = RunManager.getInstance(project).getAllSettings().stream()
                .filter(c -> c.getName().equals("launcher [run]")).findFirst().orElseThrow();
            var prefs = new LauncherSettings(project).get(config);
            if (!prefs.pinned() || !prefs.tasks().contains(":extension:jar") ||
                    !prefs.modules().contains("launcher.extension.main")) throw new AssertionError("Persistence");
        });
        select("server [bootRun]");
        var stopped = otherApp(host);
        String old = stopped.get("token").getAsString();
        if (!stopped.get("pinned").getAsBoolean() || stopped.get("watching").getAsBoolean())
            throw new AssertionError("Pin changed watcher state");
        send("row-start", old);
        waitFor("other app launch", () -> send("logs", host).get("text").getAsString().contains("root-third-"));
        send("row-stop", old);
        var hostToken = otherApp(host).get("token").getAsString();
        if (!target.equals(status().get("id").getAsString()) || !otherApp(host).get("watching").getAsBoolean()
                || hostToken.equals(old)) throw new AssertionError("Row command retargeted selection");
        option("watch", "launcher.extension.main");
        option("add-task", ":extension:jar");
        send("add-task", status().get("token").getAsString()+"|t::clean");
        String serverToken = status().get("token").getAsString();
        String source = root.resolve("extension/src/main/java/Extension.java").toString();
        String resource = root.resolve("extension/src/main/resources/marker.txt").toString();
        save(project, root.resolve("extension/src/test/java/ExtensionTest.java").toString(), "{}", "{ }");
        Thread.sleep(700);
        if (Files.exists(root.resolve("packages"))) throw new AssertionError("Test edit triggered packaging");
        send("clear-logs", host);
        if (!logs().contains("server-third")) throw new AssertionError("Cleared another app's logs");
        save(project, source, "\"alpha\"", "missing");
        waitFor("shared failed package", () -> logs().contains("build failed") &&
            send("logs", host).get("text").getAsString().contains("build failed"));
        if (!hostToken.equals(otherApp(host).get("token").getAsString()) ||
                !serverToken.equals(status().get("token").getAsString())) throw new AssertionError("Failed package stopped an app");
        save(project, source, "missing", "\"beta\"");
        waitFor("shared restart", () -> send("logs", host).get("text").getAsString().contains("loaded-beta-original")
            && !serverToken.equals(status().get("token").getAsString()) && status().get("running").getAsBoolean());
        if (Files.readAllLines(root.resolve("packages")).size() != 2) throw new AssertionError("Duplicated shared JAR");
        option("unwatch", "launcher.extension.main");
        option("remove-task", ":extension:jar");
        String unchanged = status().get("token").getAsString();
        save(project, resource, "original", "updated");
        waitFor("packaged resource", () -> send("logs", host).get("text").getAsString().contains("loaded-beta-updated"));
        if (!unchanged.equals(status().get("token").getAsString()) || logs().contains("loaded-beta"))
            throw new AssertionError("Dependency settings or console crossed apps");
        send("row-disable-auto", otherApp(host).get("token").getAsString());
        if (otherApp(host).get("watching").getAsBoolean() || !status().get("watching").getAsBoolean())
            throw new AssertionError("Row watcher state");
        send("row-stop", otherApp(host).get("token").getAsString());
        waitFor("separate stop", () -> otherApp(host).get("state").getAsString().equals("Stopped"));
        send("unpin-app", host);
        if (!status().getAsJsonArray("apps").isEmpty() || !status().get("running").getAsBoolean())
            throw new AssertionError("Unpin or independent stop");
        System.out.println("CHECK independent pins, controls, logs, shared JAR failure/recovery, dynamic loading and resources");
    }

    private static void select(String name) {
        for (var item : status().getAsJsonArray("choices")) {
            var choice = item.getAsJsonObject();
            if (!choice.get("name").getAsString().equals(name)) continue;
            target = choice.get("id").getAsString();
            command("choose");
            if (!status().get("name").getAsString().equals(name)) throw new AssertionError(status());
            return;
        }
        throw new AssertionError("Missing configuration "+name);
    }
}
