package local.dotfiles;

import com.intellij.debugger.engine.DebugProcess;
import com.intellij.debugger.engine.DebugProcessImpl;
import com.intellij.debugger.engine.DebugProcessListener;
import com.intellij.debugger.engine.JavaDebugProcess;
import com.intellij.debugger.engine.events.SuspendContextCommandImpl;
import com.intellij.debugger.impl.PrioritizedTask;
import com.intellij.debugger.requests.ClassPrepareRequestor;
import com.intellij.debugger.settings.DebuggerSettings;
import com.intellij.debugger.ui.breakpoints.FilteredRequestor;
import com.intellij.execution.runners.ExecutionEnvironment;
import com.intellij.openapi.fileEditor.FileDocumentManager;
import com.intellij.openapi.util.Key;
import com.intellij.psi.PsiMethod;
import com.intellij.psi.util.ClassUtil;
import com.intellij.xdebugger.XDebugProcess;
import com.intellij.xdebugger.XDebuggerManagerListener;
import com.sun.jdi.AbsentInformationException;
import com.sun.jdi.Location;
import com.sun.jdi.ReferenceType;
import com.sun.jdi.event.LocatableEvent;

/** A one-shot request in the failed test's VM, never a project breakpoint. */
public final class FailureBreakpoint implements XDebuggerManagerListener {
    private record Target(String type, String method, int line) {}
    private static final Key<Target> TARGET = Key.create("dotfiles.debug.failure");

    static void mark(ExecutionEnvironment env, PsiMethod test, String frame, long started) {
        String type = ClassUtil.getJVMClassName(test.getContainingClass());
        if (type == null) return;
        var file = test.getContainingFile().getVirtualFile();
        var files = FileDocumentManager.getInstance();
        var document = files.getCachedDocument(file);
        int line = 0;
        if (frame != null && frame.startsWith(file.getName() + ":") && file.getTimeStamp() <= started
                && (document == null || !files.isDocumentUnsaved(document))) {
            String number = frame.substring(file.getName().length() + 1);
            if (number.matches("[1-9]\\d{0,7}")) line = Integer.parseInt(number);
        }
        env.putUserData(TARGET, new Target(type, test.getName(), line));
    }

    @Override public void processStarted(XDebugProcess debugger) {
        if (!(debugger instanceof JavaDebugProcess java)) return;
        var env = debugger.getSession().getExecutionEnvironment();
        Target target = env == null ? null : env.getUserData(TARGET);
        if (target == null) return;
        env.putUserData(TARGET, null);
        var process = java.getDebuggerSession().getProcess();
        var stop = new Stop(process, target);
        process.addDebugProcessListener(stop);
        // IDEA can finish attaching before it publishes the XDebugProcess.
        if (process.isAttached())
            process.getManagerThread().invoke(PrioritizedTask.Priority.HIGH, stop::watch);
    }

    static Location location(ReferenceType type, String name, int line) {
        for (var method : type.methodsByName(name)) {
            if (method.isAbstract() || method.isNative() || method.isBridge()) continue;
            try {
                if (line > 0) {
                    var exact = method.locationsOfLine(line);
                    if (!exact.isEmpty()) return exact.get(0);
                }
            } catch (AbsentInformationException ignored) {
                // No line table: stop on entry rather than guessing at another method.
            }
            return method.location();
        }
        return null;
    }

    private static final class Stop implements DebugProcessListener, ClassPrepareRequestor, FilteredRequestor {
        private final DebugProcessImpl process;
        private final Target target;
        private boolean watching, armed;

        Stop(DebugProcessImpl process, Target target) {
            this.process = process;
            this.target = target;
        }

        @Override public void processAttached(DebugProcess attached) { watch(); }

        void watch() {
            if (watching || !process.isAttached()) return;
            watching = true;
            process.removeDebugProcessListener(this);
            process.getRequestsManager().callbackOnPrepareClasses(this, target.type());
            for (var type : process.getVirtualMachineProxy().classesByName(target.type()))
                if (type.isPrepared()) processClassPrepare(process, type);
        }

        @Override public void processClassPrepare(DebugProcess attached, ReferenceType type) {
            if (armed || !type.name().equals(target.type())) return;
            var line = location(type, target.method(), target.line());
            if (line == null) return;
            var requests = process.getRequestsManager();
            var breakpoint = requests.createBreakpointRequest(this, line);
            breakpoint.addCountFilter(1);
            requests.enableRequest(breakpoint);
            armed = true;
        }

        @Override public String getSuspendPolicy() { return DebuggerSettings.SUSPEND_ALL; }

        @Override public boolean processLocatableEvent(SuspendContextCommandImpl command, LocatableEvent event) {
            process.getRequestsManager().deleteRequest(this);
            return true;
        }
    }
}
