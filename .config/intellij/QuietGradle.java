package local.dotfiles;

import com.google.gson.Gson;
import org.gradle.tooling.*;
import org.gradle.tooling.events.OperationType;
import org.gradle.tooling.events.ProgressEvent;
import org.gradle.tooling.events.task.*;
import org.gradle.tooling.events.test.*;

import java.io.*;
import java.nio.channels.FileChannel;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.nio.file.attribute.PosixFilePermissions;
import java.util.*;
import java.util.regex.Pattern;

/** A single IDE-independent Gradle client. The project wrapper selects the daemon. */
public final class QuietGradle {
    private static final String ACTION = System.getProperty("dotfiles.action", "auto");
    private final CancellationTokenSource cancellation = GradleConnector.newCancellationTokenSource();
    private final Map<String, Object> data = new LinkedHashMap<>();
    private final List<String> failures = new ArrayList<>(), locations = new ArrayList<>();
    private final StringBuilder diagnostics = new StringBuilder();
    private final Tail output = new Tail();
    private final Path snapshot;
    private final boolean confirm;
    private int passed, skipped, failed;
    private boolean compilerFailed;
    private boolean compiled;
    private Tdd tdd;
    private long updated;

    // Retain only the last 48 KiB, and persist it only for unsuccessful runs.
    private static final class Tail extends OutputStream {
        private final byte[] bytes = new byte[49152];
        private int size, next;
        @Override public synchronized void write(int value) {
            bytes[next] = (byte) value;
            next = (next + 1) % bytes.length;
            size = Math.min(size + 1, bytes.length);
        }
        @Override public synchronized String toString() {
            ByteArrayOutputStream text = new ByteArrayOutputStream(size);
            if (size == bytes.length) text.write(bytes, next, size - next);
            text.write(bytes, 0, next);
            return text.toString(StandardCharsets.UTF_8);
        }
    }

    private void describe(String label, List<? extends Failure> causes) {
        if (diagnostics.length() >= 16384) return;
        diagnostics.append(label).append('\n');
        for (Failure cause : causes) {
            String description = Objects.toString(cause.getDescription(), cause.getMessage());
            if (description != null) diagnostics.append(description, 0, Math.min(description.length(), 3500));
            diagnostics.append('\n');
            if (diagnostics.length() >= 16384) break;
        }
    }

    private void saveFailure(String[] tasks) {
        String tail = output.toString();
        String cause = "";
        for (String line : tail.lines().toList()) {
            String text = line.strip();
            if (text.contains(".java:") && text.contains("error:")) { cause = text; break; }
            if (text.startsWith("Caused by:")) cause = text.substring(10).strip();
            else if (cause.isEmpty() && text.startsWith("> ") && !text.startsWith("> Task "))
                cause = text.substring(2).strip();
        }
        String task = Objects.toString(data.get("failedTask"), "");
        if (!task.isEmpty() && failed == 0) data.put("detail", task + " failed");
        String report = "Tasks: " + String.join(" ", tasks) + "\n"
            + (task.isEmpty() ? "" : "Failed task: " + task + "\n")
            + (cause.isEmpty() ? "" : cause + "\n")
            + "\n" + diagnostics + "\nGradle output (last 48 KiB)\n" + tail;
        try {
            Path file = snapshot.resolveSibling(snapshot.getFileName().toString().replace(".json", ".txt"));
            Files.createFile(file, PosixFilePermissions.asFileAttribute(PosixFilePermissions.fromString("rw-------")));
            Files.writeString(file, report);
        } catch (IOException e) {
            System.err.println(e.getMessage());
        }
    }

    private QuietGradle(String project, String id, Path state, String mode) throws IOException {
        confirm = ACTION.equals("auto") && mode.equals("--confirm");
        Files.createDirectories(state);
        snapshot = state.resolve(ProcessHandle.current().pid() + "-" + id + ".json");
        data.put("launchId", id);
        data.put("cancellable", true);
        data.put("project", project);
        data.put("path", Path.of("").toAbsolutePath().toString());
        data.put("start", System.currentTimeMillis() / 1000.0);
        data.put("tool", switch (ACTION) {
            case "build" -> "Manual build";
            case "test" -> "All tests";
            case "pinned" -> "Pinned tests";
            case "retry" -> "Retry failures";
            default -> "Affected tests";
        });
        data.put("kind", ACTION.equals("build") ? "build" : "test");
        data.put("failures", failures);
        data.put("locations", locations);
    }

    private synchronized void publish(String result) {
        updated = System.currentTimeMillis();
        data.put("result", result);
        data.put("end", updated / 1000.0);
        data.put("passed", passed);
        data.put("failed", failed);
        data.put("skipped", skipped);
        try {
            Path tmp = snapshot.resolveSibling(snapshot.getFileName() + ".tmp");
            Files.writeString(tmp, new Gson().toJson(data));
            Files.move(tmp, snapshot, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
        } catch (IOException e) {
            System.err.println(e.getMessage());
        }
    }

    // javac prints the column as a caret and may repeat the entire diagnostic
    // in Gradle's failure summary. Keep one entry per source location/message.
    private void collectIssues() {
        var header = Pattern.compile("^\\s*(.+?\\.java):(\\d{1,8}):(?:(\\d{1,8}):)?\\s*(error|warning):\\s*(.*)$");
        var issues = new LinkedHashSet<Map<String, Object>>();
        String[] lines = output.toString().split("\\R");
        for (int i = 0; i < lines.length; i++) {
            var match = header.matcher(lines[i]);
            if (!match.matches()) continue;
            int column = match.group(3) == null ? 0 : Integer.parseInt(match.group(3));
            String message = match.group(5);
            if (i + 2 < lines.length && lines[i + 2].strip().equals("^")) {
                // Gradle indents both the header and caret in the repeated summary.
                if (column == 0) column = lines[i + 2].indexOf('^') + 1 - match.start(1);
                if (i + 3 < lines.length && lines[i + 3].strip().startsWith("symbol:"))
                    message += " · " + lines[i + 3].strip().substring(7).strip();
            }
            issues.add(Map.of("warning", match.group(4).equals("warning"), "file", match.group(1),
                "line", Integer.parseInt(match.group(2)), "column", column,
                "message", message.substring(0, Math.min(message.length(), 1024))));
        }
        data.put("issues", issues);
    }

    private synchronized void event(ProgressEvent event) {
        if (event instanceof TaskFinishEvent task && task.getResult() instanceof TaskSuccessResult) {
            String path = task.getDescriptor().getTaskPath();
            if (path.contains(":compile")) compiled = true;
            if (tdd != null && path.endsWith(":testClasses") && !compilerFailed) {
                // Gradle has prepared these test classes; this is not an assemble result.
                boolean first = data.put("testClassesAt", System.currentTimeMillis() / 1000.0) == null;
                if (first) publish("running");
            }
        }
        if (event instanceof TaskFinishEvent task && task.getResult() instanceof TaskFailureResult failure) {
            String path = task.getDescriptor().getTaskPath();
            compilerFailed |= path.contains(":compile");
            data.putIfAbsent("failedTask", path);
            describe(path, failure.getFailures());
        }
        if (!(event instanceof TestFinishEvent test)
                || !(test.getDescriptor() instanceof JvmTestOperationDescriptor desc)
                || desc.getJvmTestKind() != JvmTestKind.ATOMIC) return;
        if (tdd != null) tdd.record(desc, test.getResult());
        boolean firstFailure = false;
        if (test.getResult() instanceof TestFailureResult failure) {
            firstFailure = ++failed == 1;
            if (failures.size() < 5) {
                String type = Objects.toString(desc.getClassName(), "");
                failures.add(type.substring(type.lastIndexOf('.') + 1) + "." + desc.getName());
                locations.add("java:test://" + type);
                describe(type + "." + desc.getName(), failure.getFailures());
            }
        } else if (test.getResult() instanceof TestSkippedResult) skipped++;
        else if (test.getResult() instanceof TestSuccessResult) passed++;
        if (firstFailure || System.currentTimeMillis() - updated >= 500) publish("running");
    }

    private void runSerially(FileChannel project, String id, String[] tasks) throws IOException, InterruptedException {
        Path stop = snapshot.resolveSibling(snapshot.getFileName() + ".cancel");
        Thread watcher = Thread.ofPlatform().daemon().start(() -> {
            try {
                while (!Files.exists(stop)) Thread.sleep(150);
                cancellation.cancel();
            } catch (InterruptedException done) {
                Thread.currentThread().interrupt();
            }
        });
        // The plugin also cancels on project close by closing stdin. Older
        // plugins have no admission handshake; keep accepting their requests.
        var admitted = new java.util.concurrent.CompletableFuture<Boolean>();
        if (ACTION.equals("auto")) Thread.ofPlatform().daemon().start(() -> {
            try {
                if (!confirm || System.in.read() == 1) {
                    admitted.complete(true);
                    System.in.read();
                }
            } catch (IOException ignored) {}
            admitted.complete(false);
            cancellation.cancel();
        });
        try {
            while (!cancellation.token().isCancellationRequested()) {
                try (var lock = project.tryLock()) {
                    if (lock != null) {
                        data.remove("queued");
                        if (confirm) {
                            System.out.println("dotfiles:ready");
                            if (!admitted.join() || cancellation.token().isCancellationRequested()) {
                                if (Files.exists(snapshot)) publish("stopped");
                                return;
                            }
                        }
                        data.put("start", System.currentTimeMillis() / 1000.0);
                        boolean pinned = ACTION.equals("pinned");
                        boolean retry = ACTION.equals("retry");
                        if (!ACTION.equals("build")) tdd = new Tdd(snapshot.getParent(), id, data, pinned || retry ? tasks : null);
                        if (retry) tasks = tdd.failedMethods();
                        if (tasks.length == 1 && tasks[0].equals("--pin-only")) tasks = new String[0];
                        if (pinned || ACTION.equals("auto")) tasks = tdd.withPins(pinned ? new String[0] : tasks);
                        if (tasks.length > 0) execute(tasks);
                        else if (Files.exists(snapshot)) publish("stopped");
                        return;
                    }
                }
                if (data.put("queued", true) == null) publish("running");
                Thread.sleep(150);
            }
            data.remove("queued");
            publish("stopped");
        } finally {
            watcher.interrupt();
            Files.deleteIfExists(stop);
        }
    }

    private void execute(String[] tasks) {
        publish("running");
        String result = "failed";
        try (ProjectConnection connection = GradleConnector.newConnector()
                .forProjectDirectory(Path.of("").toAbsolutePath().toFile())
                .useBuildDistribution().connect()) {
            connection.newBuild().forTasks(tasks).withCancellationToken(cancellation.token())
                .setColorOutput(false).setStandardOutput(output).setStandardError(output)
                .addProgressListener(this::event, OperationType.TEST, OperationType.TASK)
                .run();
            result = failed > 0 ? "failed" : ACTION.equals("build") || passed > 0 ? "passed" : "empty";
        } catch (BuildCancelledException e) {
            result = "stopped";
        } catch (RuntimeException e) {
            if (diagnostics.isEmpty()) {
                for (Throwable t = e; t != null && diagnostics.length() < 4096; t = t.getCause())
                    diagnostics.append(t).append('\n');
            }
            if (compilerFailed) {
                data.put("kind", "build");
                data.put("tool", ACTION.equals("auto") ? "Gradle auto-build" : "Manual build");
            } else if (failed == 0) {
                data.put("detail", ACTION.equals("build") ? "Gradle build failed" :
                    "Gradle failed before reporting test results");
                System.err.println(e);
            }
        } finally {
            if ((compiled || compilerFailed) && !result.equals("stopped")) collectIssues();
            if (tdd != null && !result.equals("stopped") && !compilerFailed) tdd.finish();
            if (result.equals("failed")) saveFailure(tasks);
            publish(result);
        }
    }

    public static void main(String[] args) throws IOException, InterruptedException {
        Path state = Path.of(args[2]);
        var runner = new QuietGradle(args[0], args[1], state, args[3]);
        // Coalesce repeated clicks, then serialize distinct requests per checkout.
        // Automatic batches are already coalesced by the IDE and must never be dropped.
        String project = UUID.nameUUIDFromBytes(Path.of("").toRealPath().toString().getBytes(StandardCharsets.UTF_8)).toString();
        try (var slot = ACTION.equals("auto") ? null : FileChannel.open(state.resolve(project + "." + ACTION + ".lock"),
                StandardOpenOption.CREATE, StandardOpenOption.WRITE);
             var request = slot == null ? null : slot.tryLock();
             var file = FileChannel.open(state.resolve(project + ".lock"),
                StandardOpenOption.CREATE, StandardOpenOption.WRITE)) {
            if (slot != null && request == null) return;
            runner.runSerially(file, project, switch (ACTION) {
                case "auto", "pinned" -> Arrays.copyOfRange(args, 4, args.length);
                case "retry" -> new String[0];
                case "build" -> new String[]{"assemble", "testClasses"};
                case "test" -> new String[]{"test", "--rerun"};
                default -> throw new IllegalArgumentException(ACTION);
            });
        }
        // Release the stdin cancellation reader before JVM shutdown. Waiting for
        // the parent to notice process exit instead stalls the next saved batch.
        if (ACTION.equals("auto")) System.out.println("dotfiles:finished");
    }
}
