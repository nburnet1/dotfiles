package local.dotfiles;

import com.intellij.execution.*;
import com.intellij.execution.application.ApplicationConfiguration;
import com.intellij.execution.executors.DefaultDebugExecutor;
import com.intellij.execution.executors.DefaultRunExecutor;
import com.intellij.execution.impl.ExecutionManagerImpl;
import com.intellij.execution.impl.RunnerAndConfigurationSettingsImpl;
import com.intellij.execution.junit.JUnitConfiguration;
import com.intellij.execution.junit.JUnitConfigurationType;
import com.intellij.execution.process.*;
import com.intellij.execution.runners.ExecutionEnvironment;
import com.intellij.execution.runners.ExecutionEnvironmentBuilder;
import com.intellij.ide.trustedProjects.TrustedProjects;
import com.intellij.openapi.Disposable;
import com.intellij.openapi.application.ApplicationManager;
import com.intellij.openapi.application.ModalityState;
import com.intellij.openapi.application.ReadAction;
import com.intellij.openapi.module.ModuleUtilCore;
import com.intellij.openapi.project.Project;
import com.intellij.openapi.util.Disposer;
import com.intellij.openapi.util.Key;
import com.intellij.openapi.vfs.VirtualFile;
import com.intellij.psi.*;
import com.intellij.psi.search.GlobalSearchScope;
import com.intellij.util.concurrency.AppExecutorUtil;
import org.jetbrains.plugins.gradle.service.execution.GradleRunConfiguration;
import static local.dotfiles.ProjectBridge.refresh;
import java.util.*;

/** Project-local execution controls. Configuration actions use opaque IDs. */
public final class RunControl implements Disposable {
    private final Project project;
    private final LauncherSettings preferences;
    private final Map<String, Slot> slots = new LinkedHashMap<>();
    private String selected, notice;
    private boolean resolving;

    public RunControl(Project project) {
        this.project = project;
        preferences = new LauncherSettings(project);
    }
    @Override public void dispose() {
        slots.values().forEach(s -> s.console.close());
        slots.clear();
    }

    // Bounded, in-memory console. Never persist application output or JVM command lines.
    static final class Console {
        static final int LIMIT = 256 * 1024;
        private final StringBuilder text = new StringBuilder();
        private long end, cleared, version;
        private boolean closed;
        synchronized void changed() {
            version++;
            notifyAll();
        }
        synchronized void close() {
            closed = true;
            notifyAll();
        }
        synchronized long awaitChange(long previous) throws InterruptedException {
            while (!closed && previous == version) wait();
            return closed ? -1 : version;
        }
        synchronized void append(String chunk) {
            end += chunk.length();
            if (chunk.length() >= LIMIT) {
                text.setLength(0);
                chunk = chunk.substring(chunk.length() - LIMIT);
            }
            int excess = text.length() + chunk.length() - LIMIT;
            if (excess > 0) text.delete(0, Math.min(text.length(), excess + 8192));
            text.append(chunk);
            changed();
        }
        synchronized void clear() {
            text.setLength(0);
            // Advance even when a reader was already at the end. Its next
            // packet must replace the old view, including any new output.
            cleared = ++end;
            changed();
        }
        synchronized Map<String, Object> read(long cursor) {
            long start = end - text.length();
            int offset = cursor < start || cursor > end ? 0 : (int)(cursor - start);
            if (offset < text.length() && Character.isLowSurrogate(text.charAt(offset))) offset++;
            return Map.of("cursor", end, "cleared", cleared, "version", version, "text", text.substring(offset),
                "dropped", cursor > 0 && cursor >= cleared && cursor < start);
        }
    }

    private static final class Slot {
        final String id = UUID.randomUUID().toString();
        final Console console = new Console();
        ProcessHandler process;
        AutoRestart watcher;
        ExecutionEnvironment prepared;
        String name, state = "Ready";
        boolean starting, restart, debug;
        long generation;
        String token() { return id + ":" + generation; }
        boolean live() { return process != null && !process.isProcessTerminated(); }
        void state(String value) {
            state = value;
            console.changed();
        }
        void unwatch() {
            if (watcher != null) Disposer.dispose(watcher);
            watcher = null;
        }
    }

    private Slot slot(RunnerAndConfigurationSettings config) {
        var s = slots.computeIfAbsent(config.getUniqueID(), ignored -> new Slot());
        s.name = config.getName();
        return s;
    }

    private List<RunnerAndConfigurationSettings> configs() {
        var all = RunManager.getInstance(project).getAllSettings();
        var ids = new HashSet<String>();
        for (var config : all) ids.add(config.getUniqueID());
        // IDEA evicts temporary configurations. Drop their consoles once idle.
        slots.entrySet().removeIf(entry -> {
            Slot s = entry.getValue();
            if (s.process != null || s.starting || ids.contains(entry.getKey())) return false;
            s.unwatch();
            s.console.close();
            return true;
        });
        return all.stream()
            .filter(c -> !c.isTemplate() && ProgramRunnerUtil.getRunner(DefaultRunExecutor.EXECUTOR_ID, c) != null)
            .toList();
    }

    private RunnerAndConfigurationSettings choice(List<RunnerAndConfigurationSettings> all) {
        for (var c : all) if (c.getUniqueID().equals(selected)) return c;
        // A test launched from the editor shouldn't displace the application.
        for (var c : all) if (c.getType().getId().equals("Application") && slot(c).live()) return c;
        for (var c : all) if (slot(c).live() && launcher(c)) return c;
        for (var c : all) if (preferences.get(c).pinned()) return c;
        for (var c : all) if (c.getType().getId().equals("Application")) return c;
        for (var c : all) if (slot(c).live()) return c;
        var current = RunManager.getInstance(project).getSelectedConfiguration();
        return all.contains(current) ? current : all.isEmpty() ? null : all.get(0);
    }

    private static boolean launcher(RunnerAndConfigurationSettings c) {
        if (c.getConfiguration() instanceof ApplicationConfiguration) return true;
        if (!(c.getConfiguration() instanceof GradleRunConfiguration run)) return false;
        return run.getCommandLine().getTasks().stream()
            .anyMatch(task -> task.getName().matches("(?:.*:)?(?:run|bootRun)"));
    }

    private boolean visible(RunnerAndConfigurationSettings c) {
        var s = slot(c);
        return preferences.get(c).pinned() || s.watcher != null ||
            ((s.live() || s.starting || s.restart) && launcher(c));
    }

    Map<String, Object> status() {
        var all = configs();
        var pick = choice(all);
        Map<String, Object> result = new HashMap<>();
        if (notice != null) result.put("notice", notice);
        if (pick == null) return result;
        result.putAll(application(pick));
        result.put("apps", all.stream().filter(c -> c != pick && visible(c)).map(this::application).toList());
        result.put("choices", all.stream().map(c -> Map.of("id", slot(c).id, "name", c.getName(),
            "type", c.getType().getDisplayName(), "state", slot(c).state, "pinned", preferences.get(c).pinned())).toList());
        if (result.containsKey("autoRestart")) {
            result.put("options", preferences.options(pick));
            if (!preferences.plan(pick).valid())
                result.put("notice", "Auto-restart paused: remove missing dependencies in settings or sync Gradle.");
        }
        return result;
    }

    private Map<String, Object> application(RunnerAndConfigurationSettings pick) {
        Map<String, Object> result = new HashMap<>();
        var active = slot(pick);
        result.put("pinned", preferences.get(pick).pinned());
        result.put("id", active.id);
        result.put("token", active.token());
        result.put("name", pick.getName());
        result.put("state", active.state);
        result.put("busy", active.starting || active.restart ||
            (active.process != null && active.process.isProcessTerminating()));
        result.put("running", active.live());
        if (AutoRestart.supported(pick)) {
            result.put("autoRestart", AutoRestart.enabled(pick));
            result.put("watching", active.watcher != null && active.watcher.matches(pick));
        }
        return result;
    }

    private Slot byId(String id) {
        return slots.values().stream().filter(s -> s.id.equals(id)).findFirst().orElse(null);
    }

    Console console(String id) {
        Slot s = byId(id);
        return s == null ? null : s.console;
    }

    boolean clearLogs(String id) {
        Slot s = byId(id);
        if (s == null) return false;
        s.console.clear();
        return true;
    }

    Map<String, Object> logs(String id, long cursor) {
        Slot s;
        if (id == null) {
            var pick = choice(configs());
            if (pick == null) return null;
            s = slot(pick);
        } else {
            s = byId(id);
            if (s == null) return null;
        }
        var result = new HashMap<>(s.console.read(cursor));
        result.put("id", s.id);
        result.put("stream", true);
        result.put("title", project.getName() + "  /  " + s.name);
        result.put("state", s.state);
        return result;
    }

    private void error(String message) {
        notice = message;
        refresh();
    }

    void command(String action, String target) {
        if (target == null) return;
        notice = null;
        var all = configs();
        // Pinning or acting on a secondary row must not redirect the keyboard
        // target, even when it was chosen implicitly (e.g. on IDEA startup).
        if (action.startsWith("row-") || action.equals("pin-app") || action.equals("unpin-app")) {
            var current = choice(all);
            if (current != null) selected = current.getUniqueID();
        }
        if (action.equals("choose") || action.equals("pin-app") || action.equals("unpin-app")) {
            for (var c : all) if (slot(c).id.equals(target)) {
                if (action.equals("choose")) selected = c.getUniqueID();
                else edit(c, action, "");
                break;
            }
            refresh();
            return;
        }
        boolean row = action.startsWith("row-");
        var config = row ? all.stream().filter(c -> slot(c).token().equals(target) && visible(c))
            .findFirst().orElse(null) : choice(all);
        if (config == null) return;
        if (row) action = action.substring(4);
        Slot s = slot(config);
        if (!row && target.startsWith(s.token() + "|") && AutoRestart.supported(config)
                && !s.starting && !s.restart) {
            edit(config, action, target.substring(s.token().length() + 1));
            refresh();
            return;
        }
        if (!s.token().equals(target)) return;
        if (action.equals("enable-auto") || action.equals("disable-auto")) {
            if (s.starting || s.restart || (s.process != null && s.process.isProcessTerminating())
                    || !AutoRestart.supported(config)) return;
            boolean enabled = action.equals("enable-auto");
            if (enabled == AutoRestart.enabled(config) &&
                    (!enabled || (s.watcher != null && s.watcher.matches(config)))) return;
            AutoRestart.setEnabled(config, enabled);
            watch(config, s);
            refresh();
            return;
        }
        if (s.starting || s.restart || s.state.equals("Stopping")) return;
        if (action.equals("start") && !s.live()) {
            s.unwatch();
            launch(config, false, null);
        } else if ((action.equals("stop") || action.equals("restart")) && s.live() && !s.process.isProcessTerminating()) {
            s.unwatch();
            s.restart = action.equals("restart");
            s.state(s.restart ? "Restarting" : "Stopping");
            ExecutionManagerImpl.stopProcess(s.process);
            refresh();
        }
    }

    private void edit(RunnerAndConfigurationSettings config, String action, String id) {
        try {
            if (!preferences.edit(config, action, id)) return;
            var s = slot(config);
            if (!id.isEmpty() && s.watcher != null) {
                s.unwatch();
                watch(config, s);
            }
        } catch (java.io.IOException e) {
            error("Unable to save local application settings.");
        }
    }

    void changed(VirtualFile file, boolean saved) {
        for (var s : slots.values()) if (s.watcher != null) s.watcher.changed(file, saved);
    }

    private void watch(RunnerAndConfigurationSettings config, Slot s) {
        if ((s.live() && s.debug) || !AutoRestart.supported(config) || !AutoRestart.enabled(config)) {
            s.unwatch();
        } else if (s.watcher != null && s.watcher.matches(config)) {
            s.watcher.resumed();
        } else {
            s.unwatch();
            s.watcher = new AutoRestart(project, config, preferences, env -> {
                if (env == null) {
                    s.console.append("\n── Auto-restart skipped: build failed or canceled ──\n");
                    return;
                }
                if (s.restart || s.starting || (s.process != null &&
                        (!s.live() || s.process.isProcessTerminating() || s.debug))) {
                    s.watcher.resumed();
                    return;
                }
                if (s.process == null) {
                    launch(config, false, env);
                    return;
                }
                s.prepared = env;
                s.restart = true;
                s.state("Restarting");
                ExecutionManagerImpl.stopProcess(s.process);
                refresh();
            });
            Disposer.register(this, s.watcher);
        }
    }

    static ExecutionEnvironment environment(RunnerAndConfigurationSettings original, boolean debug) throws ExecutionException {
        var executor = debug ? DefaultDebugExecutor.getDebugExecutorInstance() : DefaultRunExecutor.getRunExecutorInstance();
        var config = original;
        if (!debug && original instanceof RunnerAndConfigurationSettingsImpl settings) {
            config = settings.clone();
            // IDEA can omit before-launch tasks on the clone. Preserve the
            // original steps before the runner decides whether to delegate.
            if (config.getConfiguration() instanceof ApplicationConfiguration app
                    && app != original.getConfiguration() && app.getBeforeRunTasks().isEmpty()) {
                var steps = new ArrayList<BeforeRunTask<?>>();
                for (var step : original.getConfiguration().getBeforeRunTasks()) steps.add(step.clone());
                app.setBeforeRunTasks(steps);
            }
            config.setActivateToolWindowBeforeRun(false);
            config.setFocusToolWindowBeforeRun(false);
        }
        var env = ExecutionEnvironmentBuilder.create(executor, config).activeTarget().build();
        env.putUserData(SLOT, original.getUniqueID());
        return env;
    }

    private void launch(RunnerAndConfigurationSettings original, boolean debug, ExecutionEnvironment prepared) {
        if (project.isDisposed() || !TrustedProjects.isProjectTrusted(project)) return;
        var s = slot(original);
        s.starting = true;
        s.state("Starting");
        s.generation++;
        try {
            var env = prepared != null ? prepared : environment(original, debug);
            if (prepared != null) AutoRestart.usePrepared(env);
            ProgramRunnerUtil.executeConfiguration(env, true, true);
        } catch (ExecutionException | IllegalArgumentException e) {
            if (prepared != null) AutoRestart.restore(prepared);
            s.unwatch();
            s.starting = false;
            s.state("Start failed");
            notice = "Cannot launch this configuration. Check it in IDEA.";
        }
        refresh();
    }

    void debug(String target, String frame, long started) {
        if (resolving || !target.matches("(?::(?:[\\w.-]+:)*test)?\\|[\\w.$]+\\.[\\w$]+")) return;
        notice = null;
        String task = target.substring(0, target.indexOf('|'));
        String type = target.substring(target.indexOf('|') + 1, target.lastIndexOf('.')).replace('$', '.');
        String method = target.substring(target.lastIndexOf('.') + 1);
        resolving = true;
        ReadAction.nonBlocking(() -> {
            List<PsiMethod> matches = new ArrayList<>();
            var scope = GlobalSearchScope.projectScope(project);
            for (var cls : JavaPsiFacade.getInstance(project).findClasses(type, scope)) {
                var file = cls.getContainingFile().getVirtualFile();
                if (file == null) continue;
                if (!task.isEmpty()) {
                    String module = task.substring(0, task.lastIndexOf(':')).replace(':', '/');
                    if (!file.getPath().startsWith(project.getBasePath() + module + "/src/test/")) continue;
                }
                Collections.addAll(matches, cls.findMethodsByName(method, false));
            }
            return matches.size() == 1 ? SmartPointerManager.createPointer(matches.get(0)) : null;
        }).inSmartMode(project).withDocumentsCommitted(project).expireWith(this)
          .finishOnUiThread(ModalityState.nonModal(), pointer -> {
              resolving = false;
              if (project.isDisposed() || !TrustedProjects.isProjectTrusted(project)) return;
              var psi = pointer == null ? null : pointer.getElement();
              var module = psi == null ? null : ModuleUtilCore.findModuleForPsiElement(psi);
              if (module == null) { error("Cannot identify a unique test method. Open its source in IDEA."); return; }
              var settings = RunManager.getInstance(project).createConfiguration(
                  type.substring(type.lastIndexOf('.') + 1) + "." + method, JUnitConfigurationType.getInstance().getFactory());
              var test = (JUnitConfiguration)settings.getConfiguration();
              test.setModule(module);
              test.beMethodConfiguration(new PsiLocation<>(project, module, psi));
              try {
                  var env = ExecutionEnvironmentBuilder.create(DefaultDebugExecutor.getDebugExecutorInstance(), settings)
                      .activeTarget().build();
                  FailureBreakpoint.mark(env, psi, frame, started);
                  ProgramRunnerUtil.executeConfiguration(env, true, true);
              } catch (ExecutionException e) {
                  error("Cannot start the JUnit debugger. Check the test configuration in IDEA.");
              }
          }).submit(AppExecutorUtil.getAppExecutorService());
    }

    private static final Key<String> SLOT = Key.create("dotfiles.run.slot");

    public static final class Events implements ExecutionListener {
        private static void dispatch(ExecutionEnvironment env, java.util.function.BiConsumer<RunControl, String> action) {
            var project = env.getProject();
            Runnable update = () -> {
                if (project.isDisposed() || !TrustedProjects.isProjectTrusted(project)) return;
                String key = env.getUserData(SLOT);
                var settings = env.getRunnerAndConfigurationSettings();
                if (key == null) {
                    var manager = RunManager.getInstance(project);
                    // Editor launches may carry temporary Gradle settings rather
                    // than the Java configuration selected in Run Manager.
                    var original = ExecutionManagerImpl.getDelegatedRunProfile(env.getRunProfile());
                    if (original instanceof ApplicationConfiguration app)
                        settings = manager.findSettings(app);
                    if (settings != null && manager.hasSettings(settings)) key = settings.getUniqueID();
                }
                if (key != null) action.accept(project.getService(RunControl.class), key);
            };
            if (ApplicationManager.getApplication().isDispatchThread()) update.run();
            else ApplicationManager.getApplication().invokeLater(update, ModalityState.any());
        }

        @Override public void processStartScheduled(String executor, ExecutionEnvironment env) {
            dispatch(env, (control, key) -> {
                var s = control.slots.computeIfAbsent(key, ignored -> new Slot());
                if (s.starting || s.live()) return;
                s.unwatch();
                s.starting = true;
                s.state("Starting");
                s.generation++;
                refresh();
            });
        }

        @Override public void processNotStarted(String executor, ExecutionEnvironment env) {
            AutoRestart.restore(env);
            dispatch(env, (control, key) -> {
                var s = control.slots.get(key);
                if (s == null || !s.starting) return;
                s.unwatch();
                s.starting = false;
                s.state("Not started");
                refresh();
            });
        }

        @Override public void processStarting(String executor, ExecutionEnvironment env, ProcessHandler process) {
            dispatch(env, (control, key) -> control.attach(key, executor, process));
        }

        @Override public void processStarted(String executor, ExecutionEnvironment env, ProcessHandler process) {
            AutoRestart.restore(env);
            dispatch(env, (control, key) -> control.attach(key, executor, process));
        }
    }

    private void attach(String key, String executor, ProcessHandler process) {
        Slot s = slots.computeIfAbsent(key, ignored -> new Slot());
        if (s.process == process) return;
        s.process = process;
        s.prepared = null;
        s.generation++;
        s.debug = DefaultDebugExecutor.EXECUTOR_ID.equals(executor);
        s.starting = s.restart = false;
        s.state(s.debug ? "Debugging" : "Running");
        RunManager.getInstance(project).getAllSettings().stream().filter(c -> c.getUniqueID().equals(key))
            .findFirst().ifPresent(c -> watch(c, s));
        s.console.append("\n── " + s.state + " ──\n");
        Disposable listening = Disposer.newDisposable(this);
        var listener = new ProcessAdapter() {
            @Override public void onTextAvailable(ProcessEvent event, Key outputType) {
                if (outputType != ProcessOutputType.SYSTEM)
                    s.console.append(event.getText());
            }
            @Override public void processTerminated(ProcessEvent event) {
                finished(event.getExitCode());
            }
            void finished(int code) {
                ApplicationManager.getApplication().invokeLater(() -> {
                    if (project.isDisposed() || Disposer.isDisposed(listening)) return;
                    Disposer.dispose(listening);
                    if (s.process != process) return;
                    boolean stopped = s.restart || s.state.equals("Stopping") ||
                        Boolean.TRUE.equals(process.getUserData(ProcessHandler.TERMINATION_REQUESTED));
                    s.process = null;
                    var prepared = s.prepared;
                    s.prepared = null;
                    if (prepared == null && stopped) s.unwatch();
                    s.state(stopped ? "Stopped" : "Exited " + code);
                    s.console.append("\n── " + s.state + " ──\n");
                    if (s.restart) {
                        s.restart = false;
                        configs().stream().filter(c -> c.getUniqueID().equals(key)).findFirst()
                            .ifPresentOrElse(c -> launch(c, s.debug, prepared), s::unwatch);
                    }
                    refresh();
                }, ModalityState.nonModal());
            }
        };
        process.addProcessListener(listener, listening);
        // A short program can exit before its start event reaches the UI thread.
        Integer code = process.getExitCode();
        if (code != null) listener.finished(code);
        refresh();
    }
}
