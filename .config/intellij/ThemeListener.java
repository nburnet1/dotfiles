package local.dotfiles;

import com.intellij.ide.AppLifecycleListener;
import com.intellij.ide.actions.QuickChangeLookAndFeel;
import com.intellij.ide.ui.LafManager;
import com.intellij.openapi.application.ApplicationManager;
import com.intellij.openapi.diagnostic.Logger;
import java.io.IOException;
import java.nio.file.*;
import java.util.concurrent.atomic.AtomicReference;
import static java.nio.file.StandardWatchEventKinds.*;

/** Observe the directory because `theme` atomically replaces the state file. */
public final class ThemeListener implements AppLifecycleListener {
    private final AtomicReference<WatchService> watcher = new AtomicReference<>();
    private final AtomicReference<String> requested = new AtomicReference<>();

    @Override public void appStarted() {
        var root = System.getenv("XDG_STATE_HOME");
        var dir = (root == null || root.isBlank()
            ? Path.of(System.getProperty("user.home"), ".local", "state") : Path.of(root))
            .resolve("dotfiles");
        Thread thread = new Thread(() -> watch(dir), "Dotfiles theme events");
        thread.setDaemon(true);
        thread.start();
    }

    private void watch(Path dir) {
        try (var events = dir.getFileSystem().newWatchService()) {
            watcher.set(events);
            Files.createDirectories(dir);
            dir.register(events, ENTRY_CREATE, ENTRY_MODIFY, ENTRY_DELETE);
            var file = dir.resolve("theme");
            while (true) {
                try {
                    String key = Files.readString(file).strip();
                    if (key.matches("[a-z0-9-]+") && !key.equals(requested.getAndSet(key))) {
                        ApplicationManager.getApplication().invokeLater(() -> apply(key));
                    }
                } catch (NoSuchFileException missing) {
                    // First install, or between delete and create notifications.
                }
                WatchKey batch;
                boolean changed;
                do {
                    batch = events.take();
                    changed = batch.pollEvents().stream().anyMatch(e ->
                        e.kind() == OVERFLOW || file.getFileName().equals(e.context()));
                    if (!batch.reset()) return;
                } while (!changed);
            }
        } catch (ClosedWatchServiceException | InterruptedException shutdown) {
            // IDE shutdown.
        } catch (IOException error) {
            Logger.getInstance(ThemeListener.class).warn(error);
        }
    }

    private void apply(String key) {
        if (!key.equals(requested.get())) return;
        var manager = LafManager.getInstance();
        var target = manager.findLaf("local.dotfiles." + key);
        if (target != null && !target.getId().equals(manager.getCurrentUIThemeLookAndFeel().getId())) {
            QuickChangeLookAndFeel.switchLafAndUpdateUI(manager, target, false);
        }
    }

    @Override public void appWillBeClosed(boolean restart) {
        var events = watcher.getAndSet(null);
        if (events != null) {
            try { events.close(); }
            catch (IOException error) { Logger.getInstance(ThemeListener.class).warn(error); }
        }
    }
}
