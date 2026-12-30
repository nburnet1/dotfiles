package local.dotfiles;

import com.google.gson.Gson;
import com.google.gson.reflect.TypeToken;
import com.intellij.execution.RunnerAndConfigurationSettings;
import com.intellij.execution.application.ApplicationConfiguration;
import com.intellij.openapi.externalSystem.util.ExternalSystemApiUtil;
import com.intellij.openapi.module.Module;
import com.intellij.openapi.module.ModuleManager;
import com.intellij.openapi.project.Project;
import com.intellij.openapi.roots.ModuleRootManager;
import com.intellij.openapi.roots.OrderEnumerator;
import com.intellij.openapi.roots.ProjectRootManager;
import org.jetbrains.plugins.gradle.service.execution.GradleRunConfiguration;
import org.jetbrains.plugins.gradle.service.project.GradleTasksIndices;
import org.jetbrains.plugins.gradle.util.GradleConstants;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;

/** Local preferences, never written into the checkout or IDEA run configurations. */
final class LauncherSettings {
    record Preferences(boolean pinned, Set<String> modules, Set<String> tasks) {
        static final Preferences EMPTY = new Preferences(false, Set.of(), Set.of());
        Preferences {
            modules = modules == null ? Set.of() : Set.copyOf(modules);
            tasks = tasks == null ? Set.of() : Set.copyOf(tasks);
        }
    }
    record Plan(String root, Set<Module> extra, List<String> tasks, boolean valid) {}
    record Option(String name, String kind, String action, String id) {}
    private static final Gson JSON = new Gson();
    private final Project project;
    private final Path file;
    private final Map<String, Preferences> entries;
    private long revision = -1;
    private final Map<String, Module> modules = new TreeMap<>();
    private final Map<String, Set<String>> packages = new HashMap<>();

    LauncherSettings(Project project) {
        this.project = project;
        var id = UUID.nameUUIDFromBytes(Objects.toString(project.getBasePath(), project.getLocationHash())
            .getBytes(StandardCharsets.UTF_8));
        file = Path.of(System.getProperty("user.home"), ".local/state/dotfiles/idea/launchers", id + ".json");
        Map<String, Preferences> loaded = new TreeMap<>();
        if (Files.exists(file)) {
            try {
                loaded.putAll(JSON.fromJson(Files.readString(file), new TypeToken<Map<String, Preferences>>() {}));
                if (loaded.containsValue(null)) throw new IllegalArgumentException();
            } catch (IOException | RuntimeException badFile) {
                loaded = null; // Don't overwrite unreadable local settings.
            }
        }
        entries = loaded;
    }

    private static String key(RunnerAndConfigurationSettings config) {
        return config.getType().getId() + ":" + config.getName();
    }

    Preferences get(RunnerAndConfigurationSettings config) {
        return entries == null ? Preferences.EMPTY : entries.getOrDefault(key(config), Preferences.EMPTY);
    }

    private void save(RunnerAndConfigurationSettings config, Preferences prefs) throws IOException {
        if (entries == null) throw new IOException("Unreadable launcher settings");
        var next = new TreeMap<>(entries);
        if (prefs.equals(Preferences.EMPTY)) next.remove(key(config));
        else next.put(key(config), prefs);
        Files.createDirectories(file.getParent());
        var temp = Files.createTempFile(file.getParent(), ".launchers", ".tmp");
        try {
            Files.writeString(temp, JSON.toJson(next));
            Files.move(temp, file, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
            entries.clear();
            entries.putAll(next);
        } finally {
            Files.deleteIfExists(temp);
        }
    }

    private static Module host(RunnerAndConfigurationSettings config) {
        if (config.getConfiguration() instanceof ApplicationConfiguration app)
            return app.getConfigurationModule().getModule();
        if (config.getConfiguration() instanceof GradleRunConfiguration run) {
            var plan = GradleRestart.resolve(run);
            if (plan != null) return plan.module();
        }
        return null;
    }

    private String catalog(Module host) {
        long stamp = ProjectRootManager.getInstance(project).getModificationCount();
        if (revision != stamp) {
            modules.clear();
            packages.clear();
            for (var module : ModuleManager.getInstance(project).getModules()) {
                for (var root : ModuleRootManager.getInstance(module).getSourceRoots(false)) {
                    if (root.getPath().endsWith("/src/main/java") || root.getPath().endsWith("/src/main/resources")) {
                        modules.put(module.getName(), module);
                        break;
                    }
                }
            }
            revision = stamp;
        }
        if (host == null || !ExternalSystemApiUtil.isExternalSystemAwareModule(GradleConstants.SYSTEM_ID, host)) return null;
        String root = ExternalSystemApiUtil.getExternalRootProjectPath(host);
        if (root != null) packages.computeIfAbsent(root, path -> {
            Set<String> names = new TreeSet<>();
            for (var task : GradleTasksIndices.getInstance(project).findTasks(path)) {
                String name = task.getFqnTaskName();
                if (name.matches(":(?:[\\w.-]+:)*(jar|bootJar)")) names.add(name);
            }
            return names;
        });
        return root;
    }

    Plan plan(RunnerAndConfigurationSettings config) {
        var prefs = get(config);
        if (prefs.modules().isEmpty() && prefs.tasks().isEmpty()) return new Plan(null, Set.of(), List.of(), entries != null);
        String root = catalog(host(config));
        Set<Module> extra = new HashSet<>();
        for (var name : prefs.modules()) if (modules.containsKey(name)) extra.add(modules.get(name));
        boolean valid = entries != null && extra.size() == prefs.modules().size()
            && packages.getOrDefault(root, Set.of()).containsAll(prefs.tasks());
        return new Plan(root, extra, prefs.tasks().stream().sorted().toList(), valid);
    }

    // Only accept actions from the current imported catalog. A stale module or
    // task stays removable, but cannot run until it resolves again.
    List<Option> options(RunnerAndConfigurationSettings config) {
        var host = host(config);
        String root = catalog(host);
        var prefs = get(config);
        Set<String> automatic = new HashSet<>();
        if (host != null) {
            automatic.add(host.getName());
            OrderEnumerator.orderEntries(host).productionOnly().runtimeOnly().recursively()
                .forEachModule(m -> { automatic.add(m.getName()); return true; });
        }
        var rows = new ArrayList<Option>();
        var names = new TreeSet<>(modules.keySet());
        names.addAll(prefs.modules());
        for (String name : names) {
            boolean added = prefs.modules().contains(name);
            boolean auto = automatic.contains(name);
            rows.add(new Option(name, !modules.containsKey(name) ? "Missing module" : auto ? "Automatic" : "Module",
                added ? "unwatch" : auto ? "" : "watch", "m:" + name));
        }
        var tasks = packages.getOrDefault(root, Set.of());
        names = new TreeSet<>(tasks);
        names.addAll(prefs.tasks());
        for (String name : names)
            rows.add(new Option(name, tasks.contains(name) ? "Before restart" : "Missing task",
                prefs.tasks().contains(name) ? "remove-task" : "add-task", "t:" + name));
        return rows;
    }

    boolean edit(RunnerAndConfigurationSettings config, String action, String id) throws IOException {
        var old = get(config);
        if (id.isEmpty() && (action.equals("pin-app") || action.equals("unpin-app"))) {
            save(config, new Preferences(action.equals("pin-app"), old.modules(), old.tasks()));
            return true;
        }
        for (var option : options(config)) {
            if (!option.id.equals(id) || !option.action.equals(action)) continue;
            var watched = new HashSet<>(old.modules());
            var tasks = new HashSet<>(old.tasks());
            switch (action) {
                case "watch" -> watched.add(option.name);
                case "unwatch" -> watched.remove(option.name);
                case "add-task" -> tasks.add(option.name);
                case "remove-task" -> tasks.remove(option.name);
                default -> { return false; }
            }
            save(config, new Preferences(old.pinned(), watched, tasks));
            return true;
        }
        return false;
    }
}
