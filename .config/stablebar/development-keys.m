// The editor remains the frontmost application while StableBar's panel has focus.
#import <AppKit/AppKit.h>
#import <Carbon/Carbon.h>
#import <QuartzCore/QuartzCore.h>
#import <notify.h>

static NSString * const bar = @"/Applications/StableBar.app/Contents/MacOS/StableBar";

static BOOL developmentOpen(void) {
    NSTask *query = [NSTask new];
    query.executableURL = [NSURL fileURLWithPath:bar];
    query.arguments = @[@"--query"];
    NSPipe *output = [NSPipe pipe];
    query.standardOutput = output;
    if (![query launchAndReturnError:NULL]) return NO;
    NSData *data = [output.fileHandleForReading readDataToEndOfFile];
    NSDictionary *status = [NSJSONSerialization JSONObjectWithData:data options:0 error:NULL];
    return [status[@"popup"] isEqual:@"build-status"];
}

static CGEventFlags shortcutFlags(CGEventRef event) {
    CGEventFlags modifiers = kCGEventFlagMaskCommand | kCGEventFlagMaskShift |
        kCGEventFlagMaskAlternate | kCGEventFlagMaskControl | kCGEventFlagMaskSecondaryFn;
    return CGEventGetFlags(event) & modifiers;
}

static NSString *toggleShortcut(CGEventRef event) {
    if (shortcutFlags(event) != (kCGEventFlagMaskAlternate | kCGEventFlagMaskShift)) return nil;
    switch (CGEventGetIntegerValueField(event, kCGKeyboardEventKeycode)) {
        case kVK_ANSI_B: return @"auto-build";
        case kVK_ANSI_T: return @"auto-tests";
        default: return nil;
    }
}

static NSString *shortcut(CGEventRef event) {
    CGEventFlags flags = shortcutFlags(event);
    int64_t code = CGEventGetIntegerValueField(event, kCGKeyboardEventKeycode);
    if (flags == (kCGEventFlagMaskCommand | kCGEventFlagMaskShift)) {
        if (code == kVK_Return) return @"auto-restart";
        if (code == kVK_ANSI_L) return @"app-logs";
    }
    if (flags != kCGEventFlagMaskCommand) return nil;
    switch (code) {
        case kVK_Return: return @"run-app";
        case kVK_ANSI_Period: return @"stop-app";
        case kVK_ANSI_D: return @"debug-test";
        case kVK_ANSI_B: return @"build";
        case kVK_ANSI_T: return @"test";
        case kVK_ANSI_P: return @"pinned";
        case kVK_ANSI_R: return @"retry";
        case kVK_ANSI_L: return @"log";
        default: return nil;
    }
}

// StableBar supports widget tooltips, but not help on individual popup blocks.
// Hit-test its actual SwiftUI buttons so hidden/disabled controls, scrolling
// and moving the popup between screens don't require a second layout.
static id attribute(id item, NSString *name) {
    if (!item) return nil;
    CFTypeRef value = NULL;
    AXUIElementCopyAttributeValue((__bridge AXUIElementRef)item, (__bridge CFStringRef)name, &value);
    return CFBridgingRelease(value);
}

static NSString *label(id item) {
    return attribute(item, @"AXTitle") ?: attribute(item, @"AXDescription") ?: attribute(item, @"AXValue");
}

static NSString *buttonHint(NSString *name, NSString *previous, NSString *next) {
    if ([name isEqual:@"Build"] && [previous isEqual:@"Development"]) return @"Build project   ⌘B";
    if ([name isEqual:@"Test"] && [previous isEqual:@"Build"]) return @"Run all tests   ⌘T";
    if ([name isEqual:@"Run pinned"]) return @"Run pinned tests   ⌘P";
    if ([previous isEqual:@"Auto-build"]) return @"Toggle auto-build   ⌥⇧B";
    // The pin picker sits between the Auto-tests label and its On/Off button.
    if (([name isEqual:@"On"] || [name isEqual:@"Off"]) &&
        ([previous isEqual:@"Pin class"] || [previous hasPrefix:@"Pins · "] || [previous hasPrefix:@"⚠ Pins "]))
        return @"Toggle auto-tests   ⌥⇧T";
    if ([previous isEqual:@"Auto-restart"]) return @"Toggle auto-restart   ⌘⇧↩";
    if ([name isEqual:@"terminal"]) return @"Open application logs in Ghostty   ⌘⇧L";
    if ([name isEqual:@"View log ↗"]) return @"⌘L opens the latest failure log";
    if ([next isEqual:@"IDEA ↗"]) return @"Stop application   ⌘.";
    if (([previous isEqual:@"Test"] || [previous isEqual:@"Development"]) && ![name isEqual:@"IDEA ↗"])
        return [name isEqual:@"Play"] ? @"Run application   ⌘↩" : @"Restart application   ⌘↩";
    return nil;
}

static NSString *hintAt(AXUIElementRef app, CGPoint point) {
    AXUIElementRef hit = NULL;
    if (AXUIElementCopyElementAtPosition(app, point.x, point.y, &hit) != kAXErrorSuccess) return nil;
    id button = CFBridgingRelease(hit);
    if (![attribute(button, @"AXRole") isEqual:@"AXButton"] ||
        ![attribute(attribute(button, @"AXWindow"), @"AXTitle") isEqual:@"build-status popup"]) return nil;
    NSArray *siblings = attribute(attribute(button, @"AXParent"), @"AXChildren");
    NSUInteger index = [siblings indexOfObject:button];
    if (index >= siblings.count) return nil;
    NSString *name = label(button);
    if ([name isEqual:@"Debug"]) {
        // ⌘D targets the first failure, not whichever row is under the pointer.
        for (NSUInteger i = 0; i < index; i++)
            if ([label(siblings[i]) isEqual:@"Trace ›"]) return nil;
        return @"Debug first failed test   ⌘D";
    }
    return buttonHint(name, index ? label(siblings[index - 1]) : nil,
                      index + 1 < siblings.count ? label(siblings[index + 1]) : nil);
}

static NSPanel *tip;
static NSTimer *pending;

static void dismissHint(void) {
    [pending invalidate];
    pending = nil;
    if (tip.visible) [tip orderOut:nil];
}

static void showHint(NSString *text, NSPoint mouse) {
    NSScreen *screen = nil;
    for (NSScreen *candidate in NSScreen.screens)
        if (NSPointInRect(mouse, candidate.frame)) { screen = candidate; break; }
    if (!screen) return;
    if (!tip) {
        tip = [[NSPanel alloc] initWithContentRect:NSZeroRect
            styleMask:NSWindowStyleMaskBorderless | NSWindowStyleMaskNonactivatingPanel
            backing:NSBackingStoreBuffered defer:NO];
        tip.level = NSPopUpMenuWindowLevel;
        tip.collectionBehavior = NSWindowCollectionBehaviorTransient | NSWindowCollectionBehaviorFullScreenAuxiliary;
        tip.ignoresMouseEvents = YES;
        tip.opaque = NO;
        tip.hasShadow = YES;
        tip.backgroundColor = NSColor.clearColor;
        NSVisualEffectView *background = [NSVisualEffectView new];
        background.material = NSVisualEffectMaterialToolTip;
        background.state = NSVisualEffectStateActive;
        background.wantsLayer = YES;
        background.layer.cornerRadius = 7;
        background.layer.masksToBounds = YES;
        tip.contentView = background;
    }
    NSTextField *caption = [NSTextField labelWithString:text];
    caption.font = [NSFont systemFontOfSize:12 weight:NSFontWeightMedium];
    [caption sizeToFit];
    [caption setFrameOrigin:NSMakePoint(9, 5)];
    NSRect bounds = NSInsetRect(screen.visibleFrame, 4, 4);
    NSSize size = NSMakeSize(NSWidth(caption.frame) + 18, NSHeight(caption.frame) + 10);
    CGFloat x = MAX(NSMinX(bounds), MIN(mouse.x + 10, NSMaxX(bounds) - size.width));
    CGFloat y = mouse.y - size.height - 18;
    if (y < NSMinY(bounds)) y = mouse.y + 14;
    [tip setFrame:NSMakeRect(x, y, size.width, size.height) display:NO];
    tip.contentView.subviews = @[caption];
    [tip orderFrontRegardless];
}

static void watchHover(pid_t pid) {
    id app = CFBridgingRelease(AXUIElementCreateApplication(pid));
    AXUIElementSetMessagingTimeout((__bridge AXUIElementRef)app, 0.15);
    NSEventMask events = NSEventMaskMouseMoved | NSEventMaskLeftMouseDown | NSEventMaskRightMouseDown |
                         NSEventMaskOtherMouseDown | NSEventMaskScrollWheel | NSEventMaskLeftMouseDragged;
    [NSEvent addGlobalMonitorForEventsMatchingMask:events handler:^(NSEvent *event) {
        dismissHint();
        if (event.type != NSEventTypeMouseMoved) return;
        pending = [NSTimer scheduledTimerWithTimeInterval:0.4 repeats:NO block:^(__unused NSTimer *timer) {
            NSPoint mouse = NSEvent.mouseLocation;
            // AX uses the top left of the primary display; AppKit uses its bottom left.
            CGPoint point = CGPointMake(mouse.x, NSMaxY(NSScreen.screens.firstObject.frame) - mouse.y);
            NSString *text = hintAt((__bridge AXUIElementRef)app, point);
            if (text) showHint(text, mouse);
        }];
    }];
}

static CGEventRef dispatchShortcut(CGEventRef event, NSString *action) {
    if (!CGEventGetIntegerValueField(event, kCGKeyboardEventAutorepeat)) {
        dispatch_async(dispatch_get_main_queue(), ^{
            dismissHint();
            if (!developmentOpen()) exit(0);
            NSTask *task = [NSTask new];
            task.executableURL = [NSURL fileURLWithPath:@"/usr/bin/python3"];
            task.arguments = @[@"-B", [@"~/dotfiles/.config/stablebar/builds.py" stringByExpandingTildeInPath],
                               @"--shortcut", action];
            [task launchAndReturnError:NULL];
        });
    }
    return NULL;
}

static CGEventRef key(CGEventTapProxy proxy, CGEventType type, CGEventRef event, void *context) {
    if (type != kCGEventKeyDown) return event;
    NSString *action = shortcut(event);
    if (action) return dispatchShortcut(event, action);
    dismissHint();
    return event;
}

// Rift consumes these two chords before a per-process tap ever sees them.
// Check the panel itself only for those chords; otherwise pass through to Rift.
static CFMachPortRef toggleTap;

static CGEventRef toggleKey(CGEventTapProxy proxy, CGEventType type, CGEventRef event, void *context) {
    if (type == kCGEventTapDisabledByTimeout || type == kCGEventTapDisabledByUserInput) {
        CGEventTapEnable(toggleTap, true);
        return event;
    }
    if (type != kCGEventKeyDown) return event;
    NSString *action = toggleShortcut(event);
    if (!action) return event;
    @autoreleasepool {
        id focused = attribute((__bridge id)context, @"AXFocusedWindow");
        if (![attribute(focused, @"AXTitle") isEqual:@"build-status popup"]) return event;
        return dispatchShortcut(event, action);
    }
}

static void watchToggles(pid_t pid) {
    // Keep the HID tap independent of AppKit, hover lookups and CLI queries.
    AXUIElementRef app = AXUIElementCreateApplication(pid);
    AXUIElementSetMessagingTimeout(app, 0.1);
    toggleTap = CGEventTapCreate(kCGHIDEventTap, kCGHeadInsertEventTap,
        kCGEventTapOptionDefault, CGEventMaskBit(kCGEventKeyDown), toggleKey, (void *)app);
    if (toggleTap) {
        CFRunLoopSourceRef source = CFMachPortCreateRunLoopSource(NULL, toggleTap, 0);
        CFRunLoopAddSource(CFRunLoopGetCurrent(), source, kCFRunLoopCommonModes);
        CFRunLoopRun();
        CFRelease(source);
        CFRelease(toggleTap);
    } else {
        fprintf(stderr, "Cannot attach Development toggle shortcuts\n");
    }
    CFRelease(app);
}

static void invalidated(CFMachPortRef port, void *info) { exit(0); }

int main(void) {
    @autoreleasepool {
        NSRunningApplication *app = [NSRunningApplication runningApplicationsWithBundleIdentifier:@"org.stablebar.app"].firstObject;
        if (!app) return 1;
        int token;
        notify_register_dispatch("local.dotfiles.development.closed", &token, dispatch_get_main_queue(),
                                 ^(int unused) { exit(0); });
        if (!developmentOpen()) return 0;
        [NSApplication sharedApplication];
        [NSApp setActivationPolicy:NSApplicationActivationPolicyAccessory];
        // A popup open refreshes settings and external test reports on demand.
        [@"1" writeToFile:[@"~/.local/state/dotfiles/idea/refresh" stringByExpandingTildeInPath]
                atomically:NO encoding:NSUTF8StringEncoding error:NULL];
        CFMachPortRef tap = CGEventTapCreateForPid(app.processIdentifier, kCGHeadInsertEventTap,
            kCGEventTapOptionDefault, CGEventMaskBit(kCGEventKeyDown), key, NULL);
        if (!tap) { fprintf(stderr, "Cannot attach Development shortcuts to StableBar\n"); return 1; }
        CFMachPortSetInvalidationCallBack(tap, invalidated);
        CFRunLoopSourceRef source = CFMachPortCreateRunLoopSource(NULL, tap, 0);
        CFRunLoopAddSource(CFRunLoopGetMain(), source, kCFRunLoopCommonModes);
        [NSThread detachNewThreadWithBlock:^{ watchToggles(app.processIdentifier); }];
        watchHover(app.processIdentifier);
        [NSApp run];
    }
    return 0;
}
