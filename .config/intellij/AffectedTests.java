package local.dotfiles;

import com.intellij.codeInsight.TestFrameworks;
import com.intellij.execution.ExecutionManager;
import com.intellij.execution.process.ProcessAdapter;
import com.intellij.execution.process.ProcessEvent;
import com.intellij.execution.process.ProcessHandler;
import com.intellij.openapi.diagnostic.Logger;
import com.intellij.ide.trustedProjects.TrustedProjects;
import com.intellij.openapi.Disposable;
import com.intellij.openapi.application.ApplicationManager;
import com.intellij.openapi.application.ModalityState;
import com.intellij.openapi.application.ReadAction;
import com.intellij.openapi.editor.Document;
import com.intellij.openapi.editor.event.DocumentEvent;
import com.intellij.openapi.editor.event.DocumentListener;
import com.intellij.openapi.fileEditor.FileDocumentManager;
import com.intellij.openapi.fileEditor.FileDocumentManagerListenerBackgroundable;
import com.intellij.openapi.progress.ProgressManager;
import com.intellij.openapi.project.Project;
import com.intellij.openapi.project.ProjectLocator;
import com.intellij.openapi.vfs.VirtualFile;
import com.intellij.psi.*;
import com.intellij.psi.search.GlobalSearchScope;
import com.intellij.psi.search.searches.ReferencesSearch;
import com.intellij.psi.util.PsiTreeUtil;
import com.intellij.util.Alarm;
import com.intellij.util.concurrency.AppExecutorUtil;
import org.jetbrains.plugins.gradle.service.execution.GradleRunConfiguration;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.*;

/** Select tests in IDEA, but keep automatic execution out of its Build and Run windows. */
public final class AffectedTests implements Disposable {
    private static final Path PROJECTS = Path.of(System.getProperty("user.home"),
        ".config/stablebar/auto-test-projects");
    private final Project project;
    private final Alarm delay = new Alarm(this);
    private final Set<VirtualFile> pending = new HashSet<>();
    private long lastEdit;
    private volatile long generation;
    private volatile boolean disposed;
    private boolean running;
    private volatile Process worker;
    private Runnable afterRun;
    private Runnable afterNative;
    private final Set<ProcessHandler> waiting = new HashSet<>();

    public AffectedTests(Project project) { this.project = project; }
    @Override public void dispose() {
        disposed = true;
        generation++;
        closeControlPipe(worker);
    }

    private static void closeControlPipe(Process process) {
        if (process == null) return;
        try { process.getOutputStream().close(); } catch (IOException ignored) {}
    }

    public static final class Edits implements DocumentListener {
        @Override public void documentChanged(DocumentEvent event) {
            if (ApplicationManager.getApplication().isDispatchThread())
                enqueue(event.getDocument(), false);
        }
    }

    public static final class Saves implements FileDocumentManagerListenerBackgroundable {
        @Override public void afterDocumentSaved(Document document) { enqueue(document, true); }
    }

    private static void enqueue(Document document, boolean saved) {
            VirtualFile file = FileDocumentManager.getInstance().getFile(document);
            if (file == null || !file.isInLocalFileSystem()) return;
            boolean resource = file.getPath().contains("/src/main/resources/");
            if (!resource && (!"java".equals(file.getExtension())
                    || !file.getPath().matches(".*/src/(main|test)/java/.*"))) return;
            ApplicationManager.getApplication().invokeLater(() -> {
                if (!file.isValid()) return;
                Project owner = ProjectLocator.getInstance().guessProjectForFile(file);
                if (owner == null || owner.isDisposed() || !TrustedProjects.isProjectTrusted(owner)) return;
                owner.getService(DevelopmentCoordinator.class).changed(file, saved);
            });
    }

    private boolean enabled() {
        String base = project.getBasePath();
        try {
            return base != null && Files.readAllLines(PROJECTS).contains(base);
        } catch (IOException e) {
            return false;
        }
    }

    // Editing invalidates stale selections. Only IDEA's own saves enqueue work.
    void changed(VirtualFile file, boolean saved) {
        afterRun = afterNative = null; // A newer edit invalidates the waiting selection.
        if (saved) pending.add(file);
        else lastEdit = System.nanoTime();
        schedule();
    }

    private void schedule() {
        long ticket = ++generation;
        delay.cancelAllRequests();
        if (!pending.isEmpty()) {
            long elapsed = (System.nanoTime() - lastEdit) / 1_000_000;
            delay.addRequest(() -> select(ticket), Math.max(0L, 200L - elapsed));
        }
    }

    static long revision(VirtualFile file) {
        Document doc = FileDocumentManager.getInstance().getCachedDocument(file);
        if (doc == null) return file.getModificationStamp();
        return FileDocumentManager.getInstance().isDocumentUnsaved(doc) ? -1 : doc.getModificationStamp();
    }

    private void select(long ticket) {
        if (project.isDisposed() || ticket != generation) return;
        pending.removeIf(f -> !f.isValid());
        if (pending.isEmpty()) return;
        Map<VirtualFile, Long> batch = new HashMap<>();
        for (VirtualFile f : pending) {
            long stamp = revision(f);
            if (stamp == -1) return;
            batch.put(f, stamp);
        }
        ReadAction.nonBlocking(() -> affected(batch.keySet()))
            .inSmartMode(project).withDocumentsCommitted(project).expireWith(this)
            .expireWhen(() -> ticket != generation)
            .finishOnUiThread(ModalityState.nonModal(), tasks -> launch(ticket, batch, tasks))
            .submit(AppExecutorUtil.getAppExecutorService());
    }

    private void launch(long ticket, Map<VirtualFile, Long> batch, List<String> tasks) {
        if (ticket != generation || disposed || project.isDisposed()) return;
        if (tasks == null) return; // Syntax error: keep the batch until the next save.
        for (var entry : batch.entrySet()) {
            if (!entry.getKey().isValid() || revision(entry.getKey()) != entry.getValue()) return;
        }
        if (!tasks.isEmpty() && running) {
            afterRun = () -> launch(ticket, batch, tasks);
            return;
        }
        if (!tasks.isEmpty() && deferForNativeTest(() -> launch(ticket, batch, tasks))) return;
        pending.removeAll(batch.keySet());
        if (tasks.isEmpty() || !TrustedProjects.isProjectTrusted(project)) return;
        String base = project.getBasePath();
        if (base == null) return;
        Path home = Path.of(System.getProperty("user.home"));
        Path client = home.resolve(".local/share/dotfiles/gradle-runner");
        String id = UUID.randomUUID().toString();
        var command = new ArrayList<>(List.of(client.resolve("run").toString(), "auto", project.getName(), id,
            home.resolve(".local/state/dotfiles/builds").toString(), "--confirm"));
        command.addAll(tasks);
        running = true;
        AppExecutorUtil.getAppExecutorService().execute(() -> {
            try {
                if (disposed || project.isDisposed() || !enabled()) return;
                var runner = new ProcessBuilder(command).directory(Path.of(base).toFile())
                    .redirectErrorStream(true);
                Process process = runner.start();
                worker = process;
                if (disposed) closeControlPipe(process);
                Logger.getInstance(AffectedTests.class).info("Automatic test run " + id +
                    " generation " + ticket + ", " + batch.size() + " saved sources");
                var output = new StringBuilder();
                try (var reader = process.inputReader()) {
                    for (String line; (line = reader.readLine()) != null;) {
                        if (line.equals("dotfiles:ready")) {
                            // The checkout lock may have been held through several
                            // saves. Don't execute a stale selection on newer code.
                            boolean stale = ticket != generation;
                            if (stale || disposed || project.isDisposed() || !enabled()
                                    || !TrustedProjects.isProjectTrusted(project)) {
                                closeControlPipe(process);
                                if (stale) ApplicationManager.getApplication().invokeLater(() -> {
                                    if (disposed || project.isDisposed()) return;
                                    pending.addAll(batch.keySet());
                                    afterRun = afterNative = null;
                                    schedule();
                                }, ModalityState.nonModal());
                            } else {
                                process.getOutputStream().write(1);
                                process.getOutputStream().flush();
                            }
                        } else if (line.equals("dotfiles:finished")) closeControlPipe(process);
                        else output.append(line).append('\n');
                    }
                }
                if (process.waitFor() != 0)
                    Logger.getInstance(AffectedTests.class).warn("Background runner: " + output);
            } catch (IOException e) {
                Logger.getInstance(AffectedTests.class).warn("Cannot launch background tests", e);
            } catch (InterruptedException e) {
                closeControlPipe(worker);
                Thread.currentThread().interrupt();
            } finally {
                closeControlPipe(worker);
                worker = null;
                ApplicationManager.getApplication().invokeLater(() -> {
                    running = false;
                    var resume = afterRun;
                    afterRun = null;
                    if (resume != null) resume.run();
                }, ModalityState.nonModal());
            }
        });
    }

    private boolean deferForNativeTest(Runnable resume) {
        var nativeTests = ExecutionManager.getInstance(project).getRunningDescriptors(s -> s != null
            && s.getConfiguration() instanceof GradleRunConfiguration g && g.isRunAsTest());
        for (var descriptor : nativeTests) {
            var process = descriptor.getProcessHandler();
            if (process == null || process.isProcessTerminated()) continue;
            afterNative = resume;
            if (waiting.add(process)) {
                var listener = new ProcessAdapter() {
                    @Override public void processTerminated(ProcessEvent event) { finished(); }
                    void finished() {
                        process.removeProcessListener(this);
                        ApplicationManager.getApplication().invokeLater(() -> {
                            if (!waiting.remove(process) || disposed) return;
                            var next = afterNative;
                            afterNative = null;
                            if (next != null) next.run();
                        }, ModalityState.nonModal());
                    }
                };
                process.addProcessListener(listener);
                if (process.isProcessTerminated()) listener.finished();
            }
            return true;
        }
        return false;
    }

    private List<String> affected(Set<VirtualFile> changed) {
        String base = project.getBasePath();
        if (base == null || !enabled()) return List.of();
        var scope = GlobalSearchScope.projectScope(project);
        var psi = PsiManager.getInstance(project);
        for (VirtualFile file : changed) {
            PsiFile source = psi.findFile(file);
            if (source != null && PsiTreeUtil.hasErrorElements(source)) return null;
        }
        Map<String, Set<String>> tests = new TreeMap<>();
        Deque<VirtualFile> queue = new ArrayDeque<>(changed);
        Set<VirtualFile> visited = new HashSet<>();
        while (!queue.isEmpty()) {
            ProgressManager.checkCanceled();
            VirtualFile file = queue.removeFirst();
            if (!visited.add(file) || !file.isValid() || !file.getPath().startsWith(base + "/")
                    || !file.getPath().endsWith(".java")) continue;
            if (!(psi.findFile(file) instanceof PsiJavaFile source)) continue;
            String relative = file.getPath().substring(base.length() + 1);
            int testRoot = relative.indexOf("src/test/java/");
            if (relative.contains("src/main/java/")) {
                String sibling = file.getPath().replace("/src/main/java/", "/src/test/java/");
                String stem = sibling.substring(0, sibling.length() - ".java".length());
                for (String suffix : List.of("Test.java", "Tests.java")) {
                    VirtualFile pair = file.getFileSystem().findFileByPath(stem + suffix);
                    if (pair != null) queue.add(pair);
                }
            }
            for (PsiClass type : source.getClasses()) {
                String name = type.getQualifiedName();
                if (name == null) continue;
                if (testRoot >= 0 && !type.hasModifierProperty(PsiModifier.ABSTRACT)
                        && TestFrameworks.getInstance().isTestClass(type)) {
                    String module = relative.substring(0, testRoot).replace('/', ':');
                    if (module.matches("[\\w.:-]*"))
                        tests.computeIfAbsent(":" + module + "test", k -> new TreeSet<>()).add(name);
                }
                // Use the IDE's index for imports, same-package and qualified usages, including
                // transitive callers and shared test fixtures. Cycles stop at visited.
                ReferencesSearch.search(type, scope).forEach(reference -> {
                    PsiFile caller = reference.getElement().getContainingFile();
                    if (caller instanceof PsiJavaFile && caller.getVirtualFile() != null)
                        queue.add(caller.getVirtualFile());
                    return true;
                });
            }
        }
        // The worker merges the current pin after acquiring the checkout lock.
        // A marker also wakes it for a save with no static dependents.
        if (tests.isEmpty()) {
            try {
                String id = UUID.nameUUIDFromBytes(Path.of(base).toRealPath().toString()
                    .getBytes(java.nio.charset.StandardCharsets.UTF_8)).toString();
                if (Files.isRegularFile(Path.of(System.getProperty("user.home"),
                        ".local/state/dotfiles/builds", id + ".pin"))) return List.of("--pin-only");
            } catch (IOException ignored) {}
        }
        List<String> args = new ArrayList<>();
        tests.forEach((task, names) -> {
            args.add(task);
            args.add("--rerun");
            for (String name : names) {
                args.add("--tests");
                args.add(name);
            }
        });
        return args;
    }
}
