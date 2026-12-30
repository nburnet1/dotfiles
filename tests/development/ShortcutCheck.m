// Exercise actual event translation without installing an event tap.
#define main developmentMain
#import "../../.config/stablebar/development-keys.m"
#undef main

int main(void) {
    @autoreleasepool {
        NSArray *actions = @[@"build", @"test", @"pinned", @"retry", @"log", @"debug-test",
                             @"run-app", @"stop-app", @"auto-restart", @"app-logs"];
        CGKeyCode codes[] = {kVK_ANSI_B, kVK_ANSI_T, kVK_ANSI_P, kVK_ANSI_R, kVK_ANSI_L, kVK_ANSI_D,
                             kVK_Return, kVK_ANSI_Period, kVK_Return, kVK_ANSI_L};
        for (NSUInteger i = 0; i < actions.count; i++) {
            CGEventRef event = CGEventCreateKeyboardEvent(NULL, codes[i], true);
            CGEventFlags flags = kCGEventFlagMaskCommand | (i >= 8 ? kCGEventFlagMaskShift : 0);
            CGEventSetFlags(event, flags);
            if (![shortcut(event) isEqual:actions[i]]) return 1;
            CGEventSetFlags(event, flags | kCGEventFlagMaskAlternate);
            if (shortcut(event)) return 2;
            CGEventSetFlags(event, 0);
            if (shortcut(event)) return 3;
            CFRelease(event);
        }
        CGEventRef oldRestart = CGEventCreateKeyboardEvent(NULL, kVK_ANSI_R, true);
        CGEventSetFlags(oldRestart, kCGEventFlagMaskCommand | kCGEventFlagMaskShift);
        if (shortcut(oldRestart)) return 12;
        CFRelease(oldRestart);
        CGEventFlags optionShift = kCGEventFlagMaskAlternate | kCGEventFlagMaskShift;
        for (int i = 0; i < 2; i++) {
            CGEventRef event = CGEventCreateKeyboardEvent(NULL, codes[i], true);
            CGEventSetFlags(event, optionShift);
            if (![toggleShortcut(event) isEqual:(i ? @"auto-tests" : @"auto-build")] || shortcut(event)) return 6;
            // No focused Development window: the original event must reach Rift.
            if (toggleKey(NULL, kCGEventKeyDown, event, NULL) != event) return 7;
            CGEventFlags excluded[] = {kCGEventFlagMaskAlternate, kCGEventFlagMaskShift,
                optionShift | kCGEventFlagMaskCommand, optionShift | kCGEventFlagMaskControl,
                optionShift | kCGEventFlagMaskSecondaryFn};
            for (int j = 0; j < sizeof(excluded)/sizeof(excluded[0]); j++) {
                CGEventSetFlags(event, excluded[j]);
                if (toggleShortcut(event)) return 8;
            }
            CFRelease(event);
        }
        CGEventRef other = CGEventCreateKeyboardEvent(NULL, kVK_ANSI_C, true);
        CGEventSetFlags(other, optionShift);
        if (toggleShortcut(other)) return 9;
        CFRelease(other);
        puts("CHECK 12 Development shortcuts, Rift pass-through and modifier exclusions");
        if (buttonHint(@"Pin class", @"Auto-tests", nil) || buttonHint(@"Pins · 2", @"Run pinned", nil) ||
            buttonHint(@"IDEA ↗", @"Development", nil) || buttonHint(@"Pin", @"Debug", nil)) return 4;
        for (NSString *state in @[@"On", @"Off"]) {
            if (![buttonHint(state, @"Auto-build", nil) containsString:@"⌥⇧B"]) return 10;
            for (NSString *pins in @[@"Pin class", @"Pins · 2", @"⚠ Pins 2"])
                if (![buttonHint(state, pins, nil) containsString:@"⌥⇧T"]) return 11;
        }
        if (![buttonHint(@"Idle", @"Auto-restart", nil) containsString:@"⌘⇧↩"] ||
            ![buttonHint(@"Play", @"Test", @"Stop") containsString:@"Run application   ⌘↩"] ||
            ![buttonHint(@"Refresh", @"Test", @"Stop") containsString:@"Restart application   ⌘↩"] ||
            ![buttonHint(@"Stop", @"Refresh", @"IDEA ↗") containsString:@"⌘."] ||
            ![buttonHint(@"Run pinned", @"Pinned classes", nil) containsString:@"⌘P"]) return 5;
        puts("CHECK contextual shortcut hints");
    }
}
