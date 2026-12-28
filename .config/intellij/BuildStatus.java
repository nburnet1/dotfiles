package local.dotfiles;

import com.google.gson.Gson;
import com.intellij.execution.testframework.sm.runner.SMTestProxy;
import com.intellij.execution.testframework.sm.runner.SMTestProxy.SMRootTestProxy;
import com.intellij.execution.testframework.sm.runner.SMTRunnerEventsAdapter;
import com.intellij.openapi.diagnostic.Logger;
import com.intellij.openapi.compiler.CompilationStatusListener;
import com.intellij.openapi.compiler.CompileContext;
import com.intellij.openapi.compiler.CompilerMessageCategory;
import com.intellij.compiler.CompilerMessageImpl;
import com.intellij.openapi.externalSystem.model.task.ExternalSystemTaskId;
import com.intellij.openapi.externalSystem.model.task.ExternalSystemTaskNotificationListener;
import com.intellij.openapi.externalSystem.model.task.ExternalSystemTaskType;
import com.intellij.openapi.externalSystem.service.internal.ExternalSystemExecuteTaskTask;
import com.intellij.openapi.externalSystem.service.internal.ExternalSystemProcessingManager;
import com.intellij.openapi.project.Project;
import com.intellij.task.ProjectTaskContext;
import com.intellij.task.ProjectTaskListener;
import com.intellij.task.ProjectTaskManager;
import com.intellij.util.concurrency.AppExecutorUtil;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.Map;
import java.util.ArrayList;
import java.util.List;
import java.util.HashMap;
import java.util.Collections;
import java.util.Set;
import java.util.WeakHashMap;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.atomic.AtomicLong;

/** Project message-bus listeners. Publish summaries only, never console output. */
public final class BuildStatus extends SMTRunnerEventsAdapter implements ProjectTaskListener, CompilationStatusListener {
    private static final ExecutorService IO =
        AppExecutorUtil.createBoundedApplicationPoolExecutor("Dotfiles build status", 1);
    private static final Path DIR = Path.of(System.getProperty("user.home"), ".local/state/dotfiles/builds");
    private static final AtomicLong NEXT = new AtomicLong();
    private final Map<Object, Run> runs = new WeakHashMap<>();
    private final Project project;

    public BuildStatus(Project project) { this.project = project; }

    private static final class Run {
        final long start = System.currentTimeMillis();
        final String id = ProcessHandle.current().pid() + "-" + start + "-" + NEXT.incrementAndGet();
        // Keep the weak root keys collectible if the test console is closed mid-run.
        final Set<SMTestProxy> discovered = Collections.newSetFromMap(new WeakHashMap<>());
        final Set<SMTestProxy> counted = Collections.newSetFromMap(new WeakHashMap<>());
        int passed, failed, skipped;
        final List<String> failures = new ArrayList<>();
        final List<String> locations = new ArrayList<>();
        final List<Map<String, Object>> issues = new ArrayList<>();
        String branch;
        boolean firstTest = true;
        String detail = "";
        long lastUpdate;
    }

    private void publish(Run run, String tool, String result) {
        long now = System.currentTimeMillis();
        if (result.equals("running") && now - run.lastUpdate < 750) return;
        run.lastUpdate = now;
        publishSnapshot(project, run, tool, result, now);
    }

    private static String branch(String base) {
        if (base == null) return "";
        try {
            for (Path dir = Path.of(base); dir != null; dir = dir.getParent()) {
                Path git = dir.resolve(".git");
                if (Files.isRegularFile(git)) {
                    String ref = Files.readString(git).strip();
                    if (!ref.startsWith("gitdir: ")) return "";
                    git = dir.resolve(ref.substring(8));
                }
                if (!Files.isDirectory(git)) continue;
                String head = Files.readString(git.resolve("HEAD")).strip();
                if (head.startsWith("ref: refs/heads/")) return head.substring(16);
                return head.matches("[a-f0-9]{40,64}") ? head.substring(0, 8) : "";
            }
        } catch (IOException | IllegalArgumentException ignored) {
            // Branch metadata is optional.
        }
        return "";
    }

    private static void publishSnapshot(Project project, Run run, String tool, String result, long now) {
        String base = project == null ? null : project.getBasePath();
        var snapshot = new HashMap<String, Object>();
        snapshot.put("project", project == null ? "Gradle" : project.getName());
        snapshot.put("path", base);
        snapshot.put("tool", tool);
        snapshot.put("start", run.start / 1000.0);
        snapshot.put("end", now / 1000.0);
        snapshot.put("result", result);
        snapshot.put("passed", run.passed);
        snapshot.put("failed", run.failed);
        snapshot.put("skipped", run.skipped);
        snapshot.put("total", run.discovered.size());
        snapshot.put("failures", List.copyOf(run.failures));
        snapshot.put("locations", List.copyOf(run.locations));
        snapshot.put("detail", run.detail);
        if (tool.equals("IDEA auto-compile")) snapshot.put("issues", run.issues);
        IO.execute(() -> {
            try {
                if (run.branch == null) run.branch = branch(base);
                snapshot.put("branch", run.branch);
                Files.createDirectories(DIR);
                Path tmp = DIR.resolve(run.id + ".tmp");
                Files.writeString(tmp, new Gson().toJson(snapshot) + "\n");
                Files.move(tmp, DIR.resolve(run.id + ".json"), StandardCopyOption.ATOMIC_MOVE,
                    StandardCopyOption.REPLACE_EXISTING);
            } catch (IOException e) {
                Logger.getInstance(BuildStatus.class).warn("Could not update StableBar", e);
            }
        });
    }

    @Override public synchronized void started(ProjectTaskContext context) {
        publish(runs.computeIfAbsent(context, k -> new Run()), buildName(context), "running");
    }

    private static String buildName(ProjectTaskContext context) {
        return context.isAutoRun() ? "IDEA auto-build" : "IDEA build";
    }

    @Override public void automakeCompilationFinished(int errors, int warnings, CompileContext context) {
        Run run = new Run();
        run.detail = errors + " errors · " + warnings + " warnings";
        for (var category : List.of(CompilerMessageCategory.ERROR, CompilerMessageCategory.WARNING)) {
            int count = 0;
            for (var message : context.getMessages(category)) {
                if (++count > 100) break;
                var file = message.getVirtualFile();
                String text = message.getMessage();
                run.issues.add(Map.of("warning", category == CompilerMessageCategory.WARNING,
                    "file", file == null ? "" : file.getPath(),
                    "line", message instanceof CompilerMessageImpl m ? m.getLine() : 0,
                    "column", message instanceof CompilerMessageImpl m ? m.getColumn() : 0,
                    "message", text.substring(0, Math.min(1024, text.length()))));
            }
        }
        publish(run, "IDEA auto-compile", errors > 0 ? "failed" : "passed");
    }

    @Override public synchronized void finished(ProjectTaskManager.Result result) {
        Run run = runs.remove(result.getContext());
        if (run != null) publish(run, buildName(result.getContext()),
            result.isAborted() ? "stopped" : result.hasErrors() ? "failed" : "passed");
    }

    @Override public synchronized void onTestingStarted(SMRootTestProxy root) {
        Run run = runs.computeIfAbsent(root, k -> new Run());
        for (SMTestProxy test : root.getAllTests()) if (!test.isSuite()) run.discovered.add(test);
        publish(run, "IDEA tests", "running");
    }

    @Override public synchronized void onSuiteTreeNodeAdded(SMTestProxy test) {
        if (test == null || test.isSuite()) return;
        Run run = runs.get(test.getRoot());
        if (run != null) run.discovered.add(test);
    }

    @Override public synchronized void onTestStarted(SMTestProxy test) {
        Run run = runs.get(test.getRoot());
        if (run == null || test.isSuite()) return;
        if (run.firstTest && run.discovered.size() > 1) run.lastUpdate = 0;
        run.firstTest = false;
        publish(run, "IDEA tests", "running");
    }

    private static void count(Run run, SMTestProxy test) {
        if (test.isSuite() || !(test.isIgnored() || test.isDefect() || test.isPassed())
                || !run.counted.add(test)) return;
        if (test.isIgnored()) run.skipped++;
        else if (test.isDefect()) {
            run.failed++;
            if (run.failures.size() < 5) {
                String suite = test.getParent() == null ? "" : test.getParent().getPresentableName() + ".";
                run.failures.add(suite + test.getPresentableName());
                run.locations.add(test.getLocationUrl() == null ? "" : test.getLocationUrl());
            }
        }
        else if (test.isPassed()) run.passed++;
    }

    @Override public synchronized void onTestFinished(SMTestProxy test) {
        Run run = runs.get(test.getRoot());
        if (run == null) return;
        int failed = run.failed;
        count(run, test);
        if (failed == 0 && run.failed > 0) run.lastUpdate = 0;
        publish(run, "IDEA tests", "running");
    }

    @Override public void onTestIgnored(SMTestProxy test) { onTestFinished(test); }
    @Override public void onTestFailed(SMTestProxy test) { onTestFinished(test); }

    @Override public synchronized void onTestingFinished(SMRootTestProxy root) {
        Run run = runs.remove(root);
        if (run == null) return;
        // Some runners send only an ignored event for skipped tests.
        run.passed = run.failed = run.skipped = 0;
        run.failures.clear();
        run.locations.clear();
        run.counted.clear();
        for (SMTestProxy test : root.getAllTests()) count(run, test);
        publish(run, "IDEA tests", root.isInterrupted() ? "stopped" :
            root.isDefect() || run.failed > 0 ? "failed" : run.passed == 0 ? "empty" : "passed");
    }

    // Gradle tool-window tasks can bypass ProjectTaskListener entirely.
    public static final class Gradle implements ExternalSystemTaskNotificationListener {
        private final Map<ExternalSystemTaskId, Run> tasks = new HashMap<>();
        @Override public synchronized void onStart(ExternalSystemTaskId id) {
            if (id.getType() != ExternalSystemTaskType.EXECUTE_TASK ||
                !"GRADLE".equals(id.getProjectSystemId().getId())) return;
            if (!(ExternalSystemProcessingManager.getInstance().findTask(id)
                    instanceof ExternalSystemExecuteTaskTask task)) return;
            List<String> names = task.getTasksToExecute().stream()
                .filter(s -> s.matches("(?i)(?:.*:)?(build|assemble|check|clean|classes|compile\\w+|\\w*test|jar|package)"))
                .toList();
            Project owner = id.findProject();
            if (names.isEmpty() || owner == null) return;
            Run run = new Run();
            run.detail = String.join(" ", names);
            tasks.put(id, run);
            publishSnapshot(owner, run, "Gradle", "running", run.start);
        }
        private synchronized void finish(ExternalSystemTaskId id, String result) {
            Run run = tasks.remove(id);
            if (run == null) return;
            Project owner = id.findProject();
            publishSnapshot(owner, run, "Gradle", result, System.currentTimeMillis());
        }
        @Override public void onSuccess(ExternalSystemTaskId id) { finish(id, "passed"); }
        @Override public void onFailure(ExternalSystemTaskId id, Exception e) { finish(id, "failed"); }
        @Override public void onCancel(ExternalSystemTaskId id) { finish(id, "stopped"); }
        @Override public void onEnd(ExternalSystemTaskId id) { finish(id, "stopped"); }
    }
}
