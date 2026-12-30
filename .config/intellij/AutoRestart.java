package local.dotfiles;

import com.intellij.compiler.options.CompileStepBeforeRun;
import com.intellij.execution.*;
import com.intellij.execution.application.ApplicationConfiguration;
import com.intellij.execution.impl.RunnerAndConfigurationSettingsImpl;
import com.intellij.execution.runners.ExecutionEnvironment;
import com.intellij.ide.trustedProjects.TrustedProjects;
import com.intellij.ide.util.PropertiesComponent;
import com.intellij.openapi.Disposable;
import com.intellij.openapi.application.ApplicationManager;
import com.intellij.openapi.application.ModalityState;
import com.intellij.openapi.fileEditor.FileDocumentManager;
import com.intellij.openapi.project.Project;
import com.intellij.openapi.roots.ProjectFileIndex;
import com.intellij.openapi.util.Key;
import com.intellij.openapi.vfs.VirtualFile;
import com.intellij.util.Alarm;
import org.jetbrains.plugins.gradle.service.execution.GradleRunConfiguration;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.function.Consumer;

/** One watcher per armed launcher. All state transitions happen on the EDT. */
final class AutoRestart implements Disposable {
    private final Project project;
    private final RunnerAndConfigurationSettings config;
    private final GradleRestart gradle;
    private final LauncherSettings settings;
    private final LauncherSettings.Plan dependencies;
    private final Consumer<ExecutionEnvironment> restart;
    private final Alarm delay = new Alarm(this);
    private boolean busy, pending, disposed;
    private long revision;

    AutoRestart(Project project, RunnerAndConfigurationSettings config, LauncherSettings settings,
                Consumer<ExecutionEnvironment> restart) {
        this.project = project;
        this.config = config;
        this.gradle = config.getConfiguration() instanceof GradleRunConfiguration run ? GradleRestart.resolve(run) : null;
        this.settings = settings;
        this.dependencies = settings.plan(config);
        this.restart = restart;
    }

    // Resolve on arming and revalidate before/after the build, never on every keystroke.
    boolean matches(RunnerAndConfigurationSettings candidate) {
        if (config != candidate || !dependencies.equals(settings.plan(candidate))) return false;
        if (candidate.getConfiguration() instanceof GradleRunConfiguration run)
            return gradle != null && gradle.equals(GradleRestart.resolve(run));
        return supported(candidate);
    }

    // Only preflight a standard Build step or a single resolved Gradle launcher.
    static boolean supported(RunnerAndConfigurationSettings config) {
        if (!(config instanceof RunnerAndConfigurationSettingsImpl)) return false;
        if (config.getConfiguration() instanceof GradleRunConfiguration run) return GradleRestart.resolve(run) != null;
        if (!(config.getConfiguration() instanceof ApplicationConfiguration app)
                || app.getConfigurationModule().getModule() == null) return false;
        var tasks = app.getBeforeRunTasks();
        return tasks.size() == 1 && tasks.get(0).isEnabled() && CompileStepBeforeRun.ID.equals(tasks.get(0).getProviderId());
    }

    private static String preference(RunnerAndConfigurationSettings config) {
        String id = config.getConfiguration().getProject().getBasePath() + "\n" + config.getUniqueID();
        return "dotfiles.autoRestart." + UUID.nameUUIDFromBytes(id.getBytes(StandardCharsets.UTF_8));
    }

    static boolean enabled(RunnerAndConfigurationSettings config) {
        return PropertiesComponent.getInstance().getBoolean(preference(config), false);
    }

    static void setEnabled(RunnerAndConfigurationSettings config, boolean enabled) {
        PropertiesComponent.getInstance().setValue(preference(config), enabled, false);
    }

    private boolean relevant(VirtualFile file) {
        if (file == null || !file.isValid() || !(file.getPath().contains("/src/main/resources/")
                || ("java".equals(file.getExtension()) && file.getPath().contains("/src/main/java/")))) return false;
        var index = ProjectFileIndex.getInstance(project);
        var module = gradle != null ? gradle.module()
            : ((ApplicationConfiguration)config.getConfiguration()).getConfigurationModule().getModule();
        if (module == null || module.isDisposed() || !index.isInSourceContent(file)
                || index.isInTestSourceContent(file) || index.isInGeneratedSources(file)) return false;
        var owner = index.getModuleForFile(file);
        if (owner == module || module.getModuleRuntimeScope(false).contains(file)) return true;
        for (var extra : dependencies.extra())
            if (!extra.isDisposed() && (owner == extra || extra.getModuleRuntimeScope(false).contains(file))) return true;
        return false;
    }

    void changed(VirtualFile file, boolean isSave) {
        if (disposed || !relevant(file)) return;
        if (isSave) pending = true;
        revision++;
        delay.cancelAllRequests();
        if (isSave && !busy) schedule();
    }

    private void schedule() {
        delay.cancelAllRequests();
        delay.addRequest(this::prepare, 400);
    }

    private boolean ready() {
        if (disposed || project.isDisposed() || !dependencies.valid() || !TrustedProjects.isProjectTrusted(project)
                || !RunManager.getInstance(project).hasSettings(config) || !enabled(config) || !matches(config)) return false;
        var files = FileDocumentManager.getInstance();
        for (var document : files.getUnsavedDocuments())
            if (relevant(files.getFile(document))) return false;
        return true;
    }

    private void prepare() {
        if (!pending || busy || !ready()) return;
        pending = false;
        long ticket = revision;
        try {
            var env = RunControl.environment(config, false);
            var profile = env.getRunProfile();
            env.setAutoTriggered(true);
            busy = true;
            if (dependencies.tasks().isEmpty()) {
                compile(ticket, env);
                return;
            }
            // Package separately so different hosts can share a single JAR build.
            var run = gradle != null && profile instanceof GradleRunConfiguration g ? g : null;
            var tasks = GradleRestart.settings(run, dependencies.root(), dependencies.tasks());
            project.getService(DevelopmentCoordinator.class).gradle(tasks, env.getExecutionTarget(), passed ->
                ApplicationManager.getApplication().invokeLater(() -> {
                    if (disposed || project.isDisposed()) return;
                    if (ticket != revision || !ready()) resumed();
                    else if (passed) compile(ticket, env);
                    else completed(ticket, null);
                }, ModalityState.nonModal()));
        } catch (ExecutionException | IllegalArgumentException e) {
            completed(ticket, null);
        }
    }

    private void compile(long ticket, ExecutionEnvironment env) {
        var profile = env.getRunProfile();
        try {
            if (gradle != null && profile instanceof GradleRunConfiguration run) {
                var tasks = GradleRestart.settings(run, run.getSettings().getExternalProjectPath(), List.of(gradle.classes()));
                project.getService(DevelopmentCoordinator.class).gradle(tasks, env.getExecutionTarget(),
                    passed -> completed(ticket, passed ? env : null));
            } else if (profile instanceof GradleRunConfiguration) {
                // IDEA strips Make from the delegated profile: compileAndRun would
                // immediately report success, even for broken Java. Build the
                // production module with IDEA's project runner before stopping.
                var app = (ApplicationConfiguration)config.getConfiguration();
                project.getService(DevelopmentCoordinator.class).build(app, env.getExecutionTarget(),
                    passed -> completed(ticket, passed ? env : null));
            } else if (profile instanceof ApplicationConfiguration app && profile != config.getConfiguration()
                    && app.getBeforeRunTasks().stream().anyMatch(step ->
                        step.isEnabled() && CompileStepBeforeRun.ID.equals(step.getProviderId()))) {
                ExecutionManager.getInstance(project).compileAndRun(
                    () -> completed(ticket, env), env, () -> completed(ticket, null));
            } else {
                completed(ticket, null);
            }
        } catch (IllegalArgumentException e) {
            completed(ticket, null);
        }
    }

    private void completed(long ticket, ExecutionEnvironment env) {
        ApplicationManager.getApplication().invokeLater(() -> {
            if (disposed || project.isDisposed()) return;
            if (ticket != revision || !ready() ||
                    (env != null && config.getConfiguration() instanceof GradleRunConfiguration original
                        && env.getRunProfile() instanceof GradleRunConfiguration run
                        && !GradleRestart.sameLaunch(original, run))) {
                resumed();
                return;
            }
            restart.accept(env);
            if (env == null) resumed();
        }, ModalityState.nonModal());
    }

    void resumed() {
        busy = false;
        if (pending && !disposed) schedule();
    }

    @Override public void dispose() { disposed = true; }

    // The Build already succeeded. Omit it for this launch only on the private
    // clone, then restore it for any subsequent rerun from IDEA's Run window.
    private static final Key<List<BeforeRunTask<?>>> PREPARED = Key.create("dotfiles.prepared");
    static void usePrepared(ExecutionEnvironment env) {
        // A delegated Gradle run owns its task graph. Only the Java clone
        // has a standalone Build step to omit.
        if (!(env.getRunProfile() instanceof ApplicationConfiguration app)) return;
        env.putUserData(PREPARED, app.getBeforeRunTasks());
        app.setBeforeRunTasks(List.of());
    }

    static void restore(ExecutionEnvironment env) {
        var tasks = env.getUserData(PREPARED);
        if (tasks != null) {
            ((ApplicationConfiguration)env.getRunProfile()).setBeforeRunTasks(tasks);
            env.putUserData(PREPARED, null);
        }
    }
}
