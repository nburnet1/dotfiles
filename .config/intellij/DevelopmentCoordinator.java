package local.dotfiles;

import com.intellij.execution.ExecutionTarget;
import com.intellij.execution.application.ApplicationConfiguration;
import com.intellij.openapi.externalSystem.model.execution.ExternalSystemTaskExecutionSettings;
import com.intellij.openapi.Disposable;
import com.intellij.openapi.module.Module;
import com.intellij.openapi.project.Project;
import com.intellij.openapi.vfs.VirtualFile;
import com.intellij.task.ProjectTaskContext;
import com.intellij.task.ProjectTaskManager;
import java.util.*;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ConcurrentHashMap;
import java.util.function.Consumer;

/** One save stream per trusted project. Changes and build submissions run on the EDT. */
public final class DevelopmentCoordinator implements Disposable {
    private final Project project;
    private final Map<VirtualFile, Long> saved = new WeakHashMap<>();
    private long productionRevision;
    private record Build(long revision, List<Module> modules, ExecutionTarget target) {}
    private record GradleBuild(long revision, String root, List<String> tasks, String options,
                               String vm, Map<String, String> env, boolean inherit, ExecutionTarget target) {}
    private final Map<Object, CompletableFuture<Boolean>> building = new ConcurrentHashMap<>();

    public DevelopmentCoordinator(Project project) { this.project = project; }

    void changed(VirtualFile file, boolean isSave) {
        if (isSave) {
            long stamp = AffectedTests.revision(file);
            if (stamp == -1 || Objects.equals(saved.put(file, stamp), stamp)) return;
        }
        boolean resource = file.getPath().contains("/src/main/resources/");
        if (resource || file.getPath().contains("/src/main/java/")) {
            productionRevision++;
            var runs = project.getServiceIfCreated(RunControl.class);
            if (runs != null) runs.changed(file, isSave);
        }
        if (!resource) project.getService(AffectedTests.class).changed(file, isSave);
    }

    // Share only simultaneous, identical Gradle-delegated production module
    // requests. An IDE auto-make or :testClasses is not proof of runtime outputs.
    void build(ApplicationConfiguration app, ExecutionTarget target, Consumer<Boolean> callback) {
        Module[] modules = app.getModules();
        if (modules.length == 0) {
            callback.accept(false);
            return;
        }
        Build key = new Build(productionRevision, List.of(modules), target);
        share(key, callback, result -> {
            var tasks = ProjectTaskManager.getInstance(project);
            var task = tasks.createModulesBuildTask(modules, true, true, true, false);
            tasks.run(new ProjectTaskContext(null, app, true), task)
                .onSuccess(done -> result.complete(!done.isAborted() && !done.hasErrors()))
                .onError(error -> result.complete(false));
        });
    }

    void gradle(ExternalSystemTaskExecutionSettings settings, ExecutionTarget target, Consumer<Boolean> callback) {
        var key = new GradleBuild(productionRevision, settings.getExternalProjectPath(),
            List.copyOf(settings.getTaskNames()), settings.getScriptParameters(), settings.getVmOptions(),
            Map.copyOf(settings.getEnv()), settings.isPassParentEnvs(), target);
        share(key, callback, result -> GradleRestart.execute(project, settings, result));
    }

    private void share(Object key, Consumer<Boolean> callback, Consumer<CompletableFuture<Boolean>> start) {
        var result = new CompletableFuture<Boolean>();
        var existing = building.putIfAbsent(key, result);
        if (existing != null) {
            existing.whenComplete((ok, error) -> callback.accept(error == null && Boolean.TRUE.equals(ok)));
            return;
        }
        result.whenComplete((ok, error) -> {
            building.remove(key, result);
            callback.accept(error == null && Boolean.TRUE.equals(ok));
        });
        try {
            start.accept(result);
        } catch (RuntimeException error) {
            result.complete(false);
            throw error;
        }
    }

    @Override public void dispose() {
        building.values().forEach(result -> result.cancel(false));
        building.clear();
        saved.clear();
    }
}
