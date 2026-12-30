// Independent wall-clock and system statistics timers for SketchyBar.
#import <AppKit/AppKit.h>
#import <SystemConfiguration/SystemConfiguration.h>
#include <mach/mach.h>
#include <net/if.h>
#include <net/route.h>
#include <sys/sysctl.h>

static NSString *color(NSString *key) {
    return NSProcessInfo.processInfo.environment[key];
}

static void sendBar(NSArray *args) {
    NSTask *task = [NSTask new];
    task.executableURL = [NSURL fileURLWithPath:color(@"BAR_EXECUTABLE")];
    task.arguments = args;
    NSError *error = nil;
    if (![task launchAndReturnError:&error]) NSLog(@"%@", error);
}

static dispatch_source_t clockTimer;
static void updateClock(void) {
    NSTimeInterval now = NSDate.date.timeIntervalSince1970;
    struct timespec next = { ((time_t)now / 60 + 1) * 60, 0 };
    dispatch_source_set_timer(clockTimer, dispatch_walltime(&next, 0),
                              DISPATCH_TIME_FOREVER, 0);
    // Re-read local time instead of incrementing a counter after sleep or a clock change.
    time_t seconds = time(NULL);
    struct tm local;
    localtime_r(&seconds, &local);
    char label[80];
    strftime(label, sizeof label, "label=%a %b %d  %H:%M", &local);
    sendBar(@[@"--set", @"clock", @(label)]);
}

static mach_port_t host;
static double cpuUsage(void) {
    static host_cpu_load_info_data_t prev;
    host_cpu_load_info_data_t load;
    mach_msg_type_number_t count = HOST_CPU_LOAD_INFO_COUNT;
    if (host_statistics(host, HOST_CPU_LOAD_INFO, (host_info_t)&load,
                        &count) != KERN_SUCCESS) return 0;
    double total = 0, idle = 0;
    for (int i = 0; i < CPU_STATE_MAX; i++) {
        uint32_t ticks = load.cpu_ticks[i] - prev.cpu_ticks[i];
        total += ticks;
        if (i == CPU_STATE_IDLE) idle = ticks;
    }
    prev = load;
    return total ? 1 - idle / total : 0;
}

static void memory(NSMutableArray *args) {
    vm_statistics64_data_t vm;
    mach_msg_type_number_t count = HOST_VM_INFO64_COUNT;
    if (host_statistics64(host, HOST_VM_INFO64, (host_info64_t)&vm,
                          &count) != KERN_SUCCESS) return;
    double pages = (double)vm.internal_page_count + vm.wire_count + vm.compressor_page_count;
    int percent = MIN(100, round(100 * pages * vm_kernel_page_size / NSProcessInfo.processInfo.physicalMemory));
    NSString *key = percent > 85 ? @"RED" : percent > 70 ? @"ORANGE" :
                    percent > 50 ? @"YELLOW" : @"ACCENT_COLOR";
    [args addObjectsFromArray:@[@"--set", @"ram", [NSString stringWithFormat:@"label=%d%%", percent],
                                [@"icon.color=" stringByAppendingString:color(key)]]];
}

static unsigned primaryInterface(void) {
    for (NSString *key in @[@"State:/Network/Global/IPv4", @"State:/Network/Global/IPv6"]) {
        NSDictionary *info = CFBridgingRelease(SCDynamicStoreCopyValue(NULL, (__bridge CFStringRef)key));
        NSString *name = info[@"PrimaryInterface"];
        if (name.length) return if_nametoindex(name.UTF8String);
    }
    return 0;
}

static BOOL counters(unsigned index, uint64_t *rx, uint64_t *tx) {
    int mib[] = {CTL_NET, PF_ROUTE, 0, 0, NET_RT_IFLIST2, (int)index};
    size_t size = 0;
    if (!index || sysctl(mib, 6, NULL, &size, NULL, 0) || !size) return NO;
    NSMutableData *data = [NSMutableData dataWithLength:size];
    if (sysctl(mib, 6, data.mutableBytes, &size, NULL, 0)) return NO;
    for (size_t off = 0; off + sizeof(struct if_msghdr2) <= size;) {
        struct if_msghdr2 *msg = (void *)((char *)data.mutableBytes + off);
        if (!msg->ifm_msglen) break;
        if (msg->ifm_type == RTM_IFINFO2 && msg->ifm_index == index) {
            *rx = msg->ifm_data.ifi_ibytes;
            *tx = msg->ifm_data.ifi_obytes;
            return YES;
        }
        off += msg->ifm_msglen;
    }
    return NO;
}

static void network(NSMutableArray *args) {
    static uint64_t lastRx, lastTx;
    static unsigned lastIndex;
    static double lastTime;
    unsigned index = primaryInterface();
    uint64_t rx = 0, tx = 0;
    double now = NSProcessInfo.processInfo.systemUptime, elapsed = now - lastTime;
    double down = 0, up = 0;
    if (!counters(index, &rx, &tx)) index = 0;
    if (index && index == lastIndex && elapsed > 0 && rx >= lastRx && tx >= lastTx) {
        down = (rx - lastRx) / elapsed;
        up = (tx - lastTx) / elapsed;
    }
    lastIndex = index; lastTime = now; lastRx = rx; lastTx = tx;
    double rate = MAX(up, down);
    NSString *speed = @"offline";
    if (index) {
        NSString *value = rate >= (1<<30) ? [NSString stringWithFormat:@"%.1fG", rate/(1<<30)] :
                          rate >= (1<<20) ? [NSString stringWithFormat:@"%.1fM", rate/(1<<20)] :
                          rate >= 1024 ? [NSString stringWithFormat:@"%.0fK", rate/1024] :
                          [NSString stringWithFormat:@"%.0fB", rate];
        speed = [NSString stringWithFormat:@"%@%@/s", !rate ? @"" : down >= up ? @"↓" : @"↑", value];
    }
    [args addObjectsFromArray:@[@"--set", @"net.speed", [@"label=" stringByAppendingString:speed],
                                @"--push", @"net.down", @(MIN(1., down/5000000)).stringValue,
                                @"--push", @"net.up", @(MIN(1., up/5000000)).stringValue]];
}

static void updateStats(void) {
    double cpu = cpuUsage();
    int percent = round(100 * cpu);
    NSString *key = percent >= 80 ? @"RED" : percent >= 60 ? @"ORANGE" :
                    percent >= 40 ? @"YELLOW" : @"ACCENT";
    NSMutableArray *args = [NSMutableArray arrayWithArray:@[
        @"--set", @"cpu.percent", [NSString stringWithFormat:@"label=%d%%", percent],
        [@"label.color=" stringByAppendingString:color(percent < 40 ? @"LABEL_COLOR" : key)],
        @"--set", @"cpu.sys", [@"graph.color=" stringByAppendingString:color(percent < 40 ? @"ACCENT_COLOR" : key)],
        [@"graph.fill_color=" stringByAppendingString:color([key stringByAppendingString:@"_FILL_COLOR"])],
        @"--push", @"cpu.sys", @(cpu).stringValue]];
    memory(args);
    network(args);
    sendBar(args);
}

int main(int argc, char **argv) {
    @autoreleasepool {
        // End the sampling timers with SketchyBar, even when it exits unexpectedly.
        pid_t pid = argc == 2 ? atoi(argv[1]) : 0;
        if (pid <= 0) return 0;
        static dispatch_source_t barExit;
        barExit = dispatch_source_create(DISPATCH_SOURCE_TYPE_PROC, pid, DISPATCH_PROC_EXIT,
                                         dispatch_get_main_queue());
        if (!barExit) return 1;
        dispatch_source_set_event_handler(barExit, ^{ exit(0); });
        dispatch_resume(barExit);
        if (kill(pid, 0) != 0) return 0;

        clockTimer = dispatch_source_create(DISPATCH_SOURCE_TYPE_TIMER, 0, DISPATCH_TIMER_STRICT,
                                             dispatch_get_main_queue());
        dispatch_source_set_event_handler(clockTimer, ^{ @autoreleasepool { updateClock(); } });
        dispatch_resume(clockTimer);
        updateClock();
        for (NSNotificationName name in @[NSSystemClockDidChangeNotification,
                                          NSSystemTimeZoneDidChangeNotification,
                                          NSWorkspaceDidWakeNotification]) {
            NSNotificationCenter *center = [name isEqual:NSWorkspaceDidWakeNotification]
                ? NSWorkspace.sharedWorkspace.notificationCenter : NSNotificationCenter.defaultCenter;
            [center addObserverForName:name object:nil queue:NSOperationQueue.mainQueue
                           usingBlock:^(NSNotification *note) { tzset(); updateClock(); }];
        }
        host = mach_host_self();
        static dispatch_source_t stats;
        stats = dispatch_source_create(DISPATCH_SOURCE_TYPE_TIMER, 0, 0,
            dispatch_queue_create("dotfiles.stats", DISPATCH_QUEUE_SERIAL));
        dispatch_source_set_timer(stats, DISPATCH_TIME_NOW, 2 * NSEC_PER_SEC, 100 * NSEC_PER_MSEC);
        dispatch_source_set_event_handler(stats, ^{ @autoreleasepool { updateStats(); } });
        dispatch_resume(stats);
        // Drain autoreleased objects created by main-thread task completions.
        for (;;) {
            @autoreleasepool {
                [NSRunLoop.mainRunLoop runMode:NSDefaultRunLoopMode beforeDate:NSDate.distantFuture];
            }
        }
    }
    return 0;
}
