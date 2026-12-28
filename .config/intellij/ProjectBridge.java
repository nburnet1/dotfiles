package local.dotfiles;

import com.google.gson.Gson;
import com.intellij.compiler.CompilerWorkspaceConfiguration;
import com.intellij.execution.RunManagerListener;
import com.intellij.execution.RunnerAndConfigurationSettings;
import com.intellij.ide.AppLifecycleListener;
import com.intellij.ide.trustedProjects.TrustedProjects;
import com.intellij.openapi.application.ApplicationManager;
import com.intellij.openapi.application.ModalityState;
import com.intellij.openapi.diagnostic.Logger;
import com.intellij.openapi.project.Project;
import com.intellij.openapi.project.ProjectManager;
import com.intellij.openapi.project.ProjectManagerListener;
import com.intellij.openapi.wm.IdeFocusManager;
import com.intellij.openapi.wm.WindowManager;
import com.intellij.util.concurrency.AppExecutorUtil;
import java.awt.KeyboardFocusManager;
import java.awt.Window;
import java.beans.PropertyChangeListener;
import java.io.*;
import java.net.*;
import java.nio.ByteBuffer;
import java.nio.channels.*;
import java.nio.file.*;
import java.nio.file.attribute.PosixFilePermissions;
import java.util.concurrent.*;
import javax.swing.Timer;

/** Resolve the displayed IDEA frame at query time, including switches within IDEA. */
public final class ProjectBridge implements AppLifecycleListener {
    private static final Path DIR = Path.of(System.getProperty("user.home"), ".local/state/dotfiles/idea");
    private static final Path SOCKET = DIR.resolve("control.sock");
    private static final Gson JSON = new Gson();
    private record Request(String action, String path, String target, long cursor, String frame, long started) {}
    private record Status(String path, String name, boolean autoBuild, boolean trusted, long activated,
                          java.util.Map<String, Object> execution) {}
    private volatile ServerSocketChannel server;
    private final java.util.Set<SocketChannel> clients = ConcurrentHashMap.newKeySet();
    private volatile long activated = System.currentTimeMillis();
    private final Timer focusChanged = new Timer(120, event -> refresh());

    // StableBar watches this inode for changes that have no build snapshot.
    static void refresh() {
        AppExecutorUtil.getAppExecutorService().execute(() -> {
            try { Files.writeString(DIR.resolve("refresh"), "1"); }
            catch (IOException ignored) {} // Bridge not started yet.
        });
    }

    public static final class Projects implements ProjectManagerListener, RunManagerListener {
        @Override public void projectOpened(Project project) { refresh(); }
        @Override public void projectClosed(Project project) { refresh(); }
        @Override public void runConfigurationAdded(RunnerAndConfigurationSettings config) { refresh(); }
        @Override public void runConfigurationRemoved(RunnerAndConfigurationSettings config) { refresh(); }
        @Override public void runConfigurationChanged(RunnerAndConfigurationSettings config) { refresh(); }
        @Override public void runConfigurationSelected(RunnerAndConfigurationSettings config) { refresh(); }
    }
    private final PropertyChangeListener focus = event -> {
        if (event.getNewValue() != null) {
            activated = System.currentTimeMillis();
            focusChanged.restart();
        }
    };

    @Override public void appStarted() {
        focusChanged.setRepeats(false);
        KeyboardFocusManager.getCurrentKeyboardFocusManager().addPropertyChangeListener("activeWindow", focus);
        Thread.ofPlatform().name("Dotfiles project bridge").daemon().start(this::serve);
    }

    private static Project current() {
        Project[] open = ProjectManager.getInstance().getOpenProjects();
        if (open.length == 1) return open[0];
        if (open.length == 0) return null;
        Window active = KeyboardFocusManager.getCurrentKeyboardFocusManager().getActiveWindow();
        for (Window win = active; win != null; win = win.getOwner()) {
            for (Project p : open) {
                if (!p.isDisposed() && WindowManager.getInstance().getFrame(p) == win) return p;
            }
        }
        var frame = IdeFocusManager.getGlobalInstance().getLastFocusedFrame();
        if (frame != null && frame.getProject() != null) return frame.getProject();
        return null;
    }

    private Object handle(Request request) {
        if (request == null || request.action() == null) return null;
        boolean clear = request.action().equals("clear-logs");
        if (clear && request.target() == null) return false;
        boolean subscribe = request.action().equals("stream-logs");
        if ((clear || subscribe || request.action().equals("logs")) && request.target() != null) {
            for (var open : ProjectManager.getInstance().getOpenProjects()) {
                if (open.isDisposed() || !open.isInitialized() || !TrustedProjects.isProjectTrusted(open)) continue;
                var runs = open.getServiceIfCreated(RunControl.class);
                if (runs == null) continue;
                if (subscribe) {
                    var console = runs.console(request.target());
                    if (console != null) return console;
                    continue;
                }
                if (clear) {
                    if (runs.clearLogs(request.target())) return true;
                    continue;
                }
                var logs = runs.logs(request.target(), request.cursor());
                if (logs != null) return logs;
            }
            return null;
        }
        Project p = current();
        if (p == null || !p.isInitialized() || p.isDisposed() || p.getBasePath() == null) return null;
        String path = p.getBasePath();
        boolean trusted = TrustedProjects.isProjectTrusted(p);
        if (!trusted) return null;
        var runs = p.getService(RunControl.class);
        if (request.action().equals("logs")) return runs.logs(null, request.cursor());
        if (path.equals(request.path()) && request.target() != null) {
            if (request.action().equals("debug-test")) runs.debug(request.target(), request.frame(), request.started());
            else runs.command(request.action(), request.target());
            return true;
        }
        var config = CompilerWorkspaceConfiguration.getInstance(p);
        if (trusted && path.equals(request.path()) &&
                ("enable-build".equals(request.action()) || "pause-build".equals(request.action()))) {
            config.MAKE_PROJECT_ON_SAVE = "enable-build".equals(request.action());
            refresh();
        }
        return new Status(path, p.getName(), config.MAKE_PROJECT_ON_SAVE, trusted, activated, runs.status());
    }

    private Object dispatch(Request request) {
        var done = new CompletableFuture<>();
        ApplicationManager.getApplication().invokeLater(() -> {
            // A modal dialog can outlast the client timeout. Signal the
            // waiting dashboard/feed once IDEA is responsive again.
            if (done.isDone()) refresh();
            else if (!done.complete(handle(request))) refresh();
        }, ModalityState.nonModal());
        return done.completeOnTimeout(null, 600, TimeUnit.MILLISECONDS).join();
    }

    private static void send(SocketChannel client, Object response) throws IOException {
        var bytes = java.nio.charset.StandardCharsets.UTF_8.encode(JSON.toJson(response) + "\n");
        while (bytes.hasRemaining()) client.write(bytes);
    }

    private void stream(SocketChannel client, Request request, RunControl.Console console)
            throws IOException, InterruptedException {
        // EOF must release a subscriber even when the application never prints again.
        Thread sender = Thread.currentThread();
        Thread.startVirtualThread(() -> {
            try { client.read(ByteBuffer.allocate(1)); }
            catch (IOException ignored) {}
            finally { sender.interrupt(); }
        });
        long cursor = request.cursor(), version = -1, nextBatch = 0;
        while ((version = console.awaitChange(version)) >= 0) {
            // Only coalesce consecutive writes during a flood, never poll for one.
            long remaining = nextBatch - System.nanoTime();
            if (remaining > 0) TimeUnit.NANOSECONDS.sleep(remaining);
            // Re-resolve the trusted project and opaque slot for every batch.
            Object result = dispatch(new Request("logs", null, request.target(), cursor, null, 0));
            if (!(result instanceof java.util.Map<?, ?> packet)) break;
            send(client, packet);
            cursor = (long)packet.get("cursor");
            version = (long)packet.get("version");
            nextBatch = System.nanoTime() + 50_000_000L;
        }
    }

    private void accept(SocketChannel client) {
        try (client) {
            var reader = new BufferedReader(Channels.newReader(client, java.nio.charset.StandardCharsets.UTF_8));
            String line = reader.readLine();
            if (line == null) return;
            Request request = JSON.fromJson(line, Request.class);
            Object response = dispatch(request);
            if (response instanceof RunControl.Console console) stream(client, request, console);
            else send(client, response);
        } catch (IOException | com.google.gson.JsonParseException ignored) {
            // The client exited or sent an invalid request.
        } catch (InterruptedException closed) {
            Thread.currentThread().interrupt();
        } finally {
            clients.remove(client);
        }
    }

    private void serve() {
        try (var socket = ServerSocketChannel.open(StandardProtocolFamily.UNIX)) {
            Files.createDirectories(DIR, PosixFilePermissions.asFileAttribute(PosixFilePermissions.fromString("rwx------")));
            Files.deleteIfExists(SOCKET);
            socket.bind(UnixDomainSocketAddress.of(SOCKET));
            server = socket;
            while (socket.isOpen()) {
                try {
                    var client = socket.accept();
                    clients.add(client);
                    Thread.startVirtualThread(() -> accept(client));
                } catch (IOException badClient) {
                    if (!socket.isOpen()) return;
                }
            }
        } catch (IOException e) {
            Logger.getInstance(ProjectBridge.class).warn("StableBar project bridge unavailable", e);
        } finally {
            for (var client : clients) {
                try { client.close(); } catch (IOException ignored) {}
            }
        }
    }

    @Override public void appWillBeClosed(boolean restart) {
        KeyboardFocusManager.getCurrentKeyboardFocusManager().removePropertyChangeListener("activeWindow", focus);
        focusChanged.stop();
        try {
            if (server != null) {
                server.close();
                Files.deleteIfExists(SOCKET);
            }
        } catch (IOException ignored) {}
    }
}
