package local.dotfiles;

import com.sun.jdi.Bootstrap;
import com.sun.jdi.IntegerValue;
import com.sun.jdi.event.*;
import com.sun.jdi.request.EventRequest;

/** Resolve real bytecode lines in a disposable JVM; no saved IDE breakpoints. */
public final class BreakpointCheck {
    public static void main(String[] args) throws Exception {
        var launcher = Bootstrap.virtualMachineManager().defaultConnector();
        var options = launcher.defaultArguments();
        options.get("main").setValue("ExampleTest");
        options.get("options").setValue("-cp .");
        var vm = launcher.launch(options);
        try {
            var requests = vm.eventRequestManager();
            var prepare = requests.createClassPrepareRequest();
            prepare.addClassFilter("ExampleTest");
            prepare.setSuspendPolicy(EventRequest.SUSPEND_ALL);
            prepare.enable();
            int hits = 0;
            while (true) {
                var events = vm.eventQueue().remove(8000);
                if (events == null) throw new AssertionError("Debug timeout");
                for (var event : events) {
                    if (event instanceof ClassPrepareEvent loaded) {
                        var type = loaded.referenceType();
                        var exact = FailureBreakpoint.location(type, "verify", 4);
                        var fallback = FailureBreakpoint.location(type, "verify", 999);
                        if (exact.lineNumber()!=4 || fallback.lineNumber()!=3)
                            throw new AssertionError("Wrong assertion or method entry");
                        var stop = requests.createBreakpointRequest(exact);
                        stop.addCountFilter(1);
                        stop.enable();
                    } else if (event instanceof BreakpointEvent stop) {
                        var frame = stop.thread().frame(0);
                        var actual = (IntegerValue)frame.getValue(frame.visibleVariableByName("actual"));
                        if (actual.value()!=3 || frame.location().lineNumber()!=4) throw new AssertionError();
                        hits++;
                    } else if (event instanceof VMDeathEvent) {
                        if (hits!=1) throw new AssertionError("Unexpected stop count "+hits);
                        System.out.println("CHECK one assertion stop with locals and method-entry fallback");
                        return;
                    }
                }
                events.resume();
            }
        } finally {
            vm.process().destroyForcibly();
        }
    }
}
