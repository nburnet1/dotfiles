package local.dotfiles;

import com.intellij.execution.executors.DefaultRunExecutor;
import com.intellij.openapi.externalSystem.model.ProjectKeys;
import com.intellij.openapi.externalSystem.model.execution.ExternalSystemTaskExecutionSettings;
import com.intellij.openapi.project.Project;
import com.intellij.openapi.externalSystem.service.execution.ProgressExecutionMode;
import com.intellij.openapi.externalSystem.util.ExternalSystemApiUtil;
import com.intellij.openapi.externalSystem.util.ExternalSystemUtil;
import com.intellij.openapi.externalSystem.util.task.TaskExecutionSpec;
import com.intellij.openapi.module.Module;
import org.jetbrains.plugins.gradle.model.data.GradleSourceSetData;
import org.jetbrains.plugins.gradle.service.execution.GradleRunConfiguration;
import org.jetbrains.plugins.gradle.service.project.GradleTasksIndices;
import org.jetbrains.plugins.gradle.util.GradleConstants;
import org.jetbrains.plugins.gradle.util.GradleModuleData;
import org.jetbrains.plugins.gradle.util.GradleUtil;
import java.util.List;
import java.util.Objects;
import java.util.Set;
import java.util.concurrent.CompletableFuture;

/** A direct Gradle launcher, distinct from IDEA delegating a Java Application to Gradle. */
record GradleRestart(Module module, String classes) {
    // Allow build properties and ordinary output/cache controls, not flags that
    // skip compilation, select another checkout or keep the preflight running.
    private static final Set<String> OPTIONS = Set.of(
        "-P", "--project-prop", "-D", "--system-prop", "--offline", "--stacktrace", "-s",
        "--info", "-i", "--quiet", "-q", "--console", "--warning-mode", "--parallel",
        "--no-parallel", "--build-cache", "--no-build-cache", "--configuration-cache",
        "--no-configuration-cache", "--max-workers", "--no-daemon", "--daemon");

    static GradleRestart resolve(GradleRunConfiguration run) {
        String path = run.getSettings().getExternalProjectPath();
        if (path == null || path.isBlank() || run.getDefaultTargetName() != null
                || !run.getBeforeRunTasks().isEmpty()) return null;
        var line = run.getCommandLine();
        if (line.getTasks().isEmpty() || line.getOptions().stream()
                .anyMatch(option -> !OPTIONS.contains(option.getName()))) return null;
        var task = line.getTasks().get(0);
        if (!task.getName().matches(":?(?:[\\w.-]+:)*(?:run|bootRun)")) return null;
        // IDEA also represents JavaExec's --args as separate task tokens.
        var tokens = line.getTasks().getTokens();
        if (!(tokens.size() == 1 || (tokens.size() == 2 && tokens.get(1).startsWith("--args="))
                || (tokens.size() == 3 && tokens.get(1).equals("--args")))) return null;

        // Gradle's bare `run` selector can launch several subprojects. Use
        // IDEA's imported task model, never the display name or directory name.
        var project = run.getProject();
        var tasks = GradleTasksIndices.getInstance(project);
        var matches = tasks.findTasks(path, task.getName());
        if (matches.size() != 1) return null;
        var match = matches.get(0);
        String name = match.getFqnTaskName();
        if (!match.getName().equals(task.getName().substring(task.getName().lastIndexOf(':') + 1))) return null;
        String classes = name.substring(0, name.lastIndexOf(':') + 1) + "classes";
        var owner = ExternalSystemApiUtil.findParent(match.getNode(), ProjectKeys.MODULE);
        // A task's linked directory can differ from its owner's (projectDir
        // remapping). Check the module's build identity instead of those paths.
        if (owner == null || new GradleModuleData(owner).isIncludedBuild()) return null;
        var builds = tasks.findTasks(path, classes);
        if (builds.size() != 1 || !classes.equals(builds.get(0).getFqnTaskName())) return null;
        var sources = ExternalSystemApiUtil.findAll(owner, GradleSourceSetData.KEY);
        var data = owner.getData();
        if (!sources.isEmpty()) {
            var main = sources.stream().filter(s -> s.getData().getId().endsWith(":main")).findFirst();
            if (main.isEmpty()) return null;
            data = main.get().getData();
        }
        var module = GradleUtil.findGradleModule(project, data);
        return module == null || module.isDisposed() ? null : new GradleRestart(module, classes);
    }

    static boolean sameLaunch(GradleRunConfiguration current, GradleRunConfiguration prepared) {
        var a = current.getSettings();
        var b = prepared.getSettings();
        // IDEA's equals compares only the presence of these two strings.
        return a.equals(b) && Objects.toString(a.getVmOptions(), "").equals(Objects.toString(b.getVmOptions(), ""))
            && Objects.toString(a.getScriptParameters(), "").equals(Objects.toString(b.getScriptParameters(), ""));
    }

    static ExternalSystemTaskExecutionSettings settings(GradleRunConfiguration run, String root, List<String> tasks) {
        // Keep Gradle's project, JVM, environment and global options. Only the
        // real launch receives run-specific arguments such as --args.
        var settings = run == null ? new ExternalSystemTaskExecutionSettings() : run.getSettings().clone();
        settings.setExternalSystemIdString(GradleConstants.SYSTEM_ID.getId());
        settings.setExternalProjectPath(root);
        settings.setTaskNames(tasks);
        settings.setScriptParameters(run == null ? "" : run.getCommandLine().getOptions().getText());
        settings.setExecutionName(null);
        return settings;
    }

    static void execute(Project project, ExternalSystemTaskExecutionSettings settings, CompletableFuture<Boolean> result) {
        var spec = TaskExecutionSpec.create(project, GradleConstants.SYSTEM_ID,
                DefaultRunExecutor.EXECUTOR_ID, settings)
            .withProgressExecutionMode(ProgressExecutionMode.NO_PROGRESS_ASYNC)
            .withActivateToolWindowBeforeRun(false).withActivateToolWindowOnFailure(false)
            .dontNavigateToError().withCallback(result).build();
        ExternalSystemUtil.runTask(spec);
    }
}
