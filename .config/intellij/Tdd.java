package local.dotfiles;

import com.google.gson.Gson;
import com.google.gson.reflect.TypeToken;
import org.gradle.tooling.events.OperationDescriptor;
import org.gradle.tooling.events.task.TaskOperationDescriptor;
import org.gradle.tooling.events.test.*;
import java.io.IOException;
import java.nio.file.*;
import java.util.*;
import java.util.regex.Pattern;

/** Per-checkout, per-Gradle-task method history. Only the lock holder writes it. */
final class Tdd {
    private static final Gson JSON = new Gson();
    private static final String CLASS = ":(?:[\\w.-]+:)*test\\|[\\w$]+(?:\\.[\\w$]+)*";
    private static final Pattern KEY = Pattern.compile(CLASS + "\\.[\\w$]+");
    private static final Pattern PIN = Pattern.compile(CLASS + "\\.(?:[\\w$]+|\\*)");
    private static final class Cycle {
        long green, red, elapsed, seen;
    }
    private final Path history;
    private final Map<String, Cycle> cycles = new LinkedHashMap<>();
    private final Map<String, String> results = new LinkedHashMap<>();
    private final Map<String, Long> finished = new HashMap<>();
    private final List<String> failureKeys = new ArrayList<>();
    private final Map<String, Object> snapshot;
    private final Set<String> pins = new LinkedHashSet<>();

    Tdd(Path state, String project, Map<String, Object> snapshot, String[] requested) {
        this.snapshot = snapshot;
        history = state.resolve(project + ".cycles");
        Path file = state.resolve(project + ".pin");
        try {
            // Manual runs capture the selection at click time, even if queued.
            List<String> entries = requested != null ? Arrays.asList(requested)
                : Files.exists(file) ? Files.readAllLines(file) : List.of();
            for (String key : entries) {
                // Legacy pins stored task|class.method. New pins store task|class.*.
                if (PIN.matcher(key).matches())
                    pins.add(key.substring(0, key.lastIndexOf('.')).split("\\$", 2)[0]);
            }
            if (Files.exists(history)) {
                Map<String, Cycle> saved = JSON.fromJson(Files.readString(history),
                    new TypeToken<Map<String, Cycle>>() {}.getType());
                if (saved != null) cycles.putAll(saved);
            }
        } catch (IOException | com.google.gson.JsonParseException e) {
            System.err.println(e);
        }
        snapshot.put("failureKeys", failureKeys);
    }

    void record(JvmTestOperationDescriptor desc, TestOperationResult result) {
        String task = "";
        for (OperationDescriptor d = desc.getParent(); d != null; d = d.getParent()) {
            if (d instanceof TaskOperationDescriptor t) { task = t.getTaskPath(); break; }
        }
        String method = Objects.toString(desc.getMethodName(), "").replaceFirst("\\(.*$", "");
        String type = Objects.toString(desc.getClassName(), "");
        try {
            if (desc.getSource() instanceof org.gradle.tooling.events.test.source.MethodSource source)
                method = source.getMethodName();
        } catch (org.gradle.tooling.model.UnsupportedMethodException ignored) {
            // Older wrappers expose only the descriptor.
        }
        String key = task + "|" + type + "." + method;
        boolean valid = KEY.matcher(key).matches();
        if (result instanceof TestFailureResult && failureKeys.size() < 5) failureKeys.add(valid ? key : "");
        if (!valid) return;
        finished.put(key, System.currentTimeMillis());
        String outcome = result instanceof TestFailureResult ? "red" :
            result instanceof TestSuccessResult ? "green" : "skip";
        // Parameterized invocations share a method; a later pass must not erase a failure.
        results.merge(key, outcome, (a,b) -> a.equals("red") || b.equals("red") ? "red" :
            a.equals("skip") || b.equals("skip") ? "skip" : "green");
    }

    void finish() {
        List<String> recovered = new ArrayList<>();
        Map<String, Long> previous = new HashMap<>();
        results.forEach((key, outcome) -> {
            if (outcome.equals("skip")) return;
            long now = finished.get(key);
            Cycle c = cycles.computeIfAbsent(key, ignored -> new Cycle());
            c.seen = now;
            if (outcome.equals("red")) {
                if (c.red == 0) c.red = now;
                if (c.green > 0 && failureKeys.contains(key)) previous.put(key, c.green);
            } else {
                if (c.red > 0) {
                    c.elapsed = Math.max(1, now - c.red);
                    if (recovered.size() < 5) recovered.add(key);
                }
                c.green = now;
                c.red = 0;
            }
        });
        snapshot.put("lastGreen", previous);
        snapshot.put("recovered", recovered);
        if (!pins.isEmpty()) {
            Set<String> missing = new LinkedHashSet<>(pins);
            results.forEach((key, status) -> {
                if (!status.equals("skip")) missing.remove(key.substring(0, key.lastIndexOf('.')).split("\\$", 2)[0]);
            });
            snapshot.put("missingPins", missing);
        }
        if (results.isEmpty()) return;
        try {
            Path tmp = history.resolveSibling(history.getFileName() + ".tmp");
            Files.writeString(tmp, JSON.toJson(cycles));
            Files.move(tmp, history, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
        } catch (IOException e) { System.err.println(e); }
    }

    private static String[] filters(Map<String, Set<String>> selection) {
        List<String> args = new ArrayList<>();
        selection.forEach((task, names) -> {
            args.add(task);
            args.add("--rerun");
            for (String name : names) { args.add("--tests"); args.add(name); }
        });
        return args.toArray(String[]::new);
    }

    // Read after acquiring the checkout lock so a queued retry skips newly fixed tests.
    String[] failedMethods() {
        Map<String, Set<String>> selected = new LinkedHashMap<>();
        cycles.forEach((key, cycle) -> {
            if (cycle.red == 0 || !KEY.matcher(key).matches()) return;
            String[] parts = key.split("\\|", 2);
            selected.computeIfAbsent(parts[0], k -> new LinkedHashSet<>()).add(parts[1]);
        });
        return filters(selected);
    }

    // Merge pins into the affected selection. Only an explicit retry restricts
    // execution to previously failing methods.
    String[] withPins(String[] args) {
        Map<String, Set<String>> selected = new LinkedHashMap<>();
        String task = "";
        for (int i = 0; i < args.length; i++) {
            if (args[i].startsWith(":") && args[i].endsWith(":test")) task = args[i];
            else if (args[i].equals("--tests") && !task.isEmpty() && i + 1 < args.length)
                selected.computeIfAbsent(task, k -> new LinkedHashSet<>()).add(args[++i]);
            else if (!args[i].equals("--rerun")) return args;
        }
        for (String pin : pins) {
            String[] parts = pin.split("\\|", 2);
            selected.computeIfAbsent(parts[0], k -> new LinkedHashSet<>()).add(parts[1]);
        }
        selected.values().removeIf(Set::isEmpty);
        return filters(selected);
    }
}
