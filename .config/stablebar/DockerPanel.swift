import AppKit
import SwiftUI

private let home = FileManager.default.homeDirectoryForCurrentUser
private let backend = home.appendingPathComponent("dotfiles/.config/stablebar/docker.py")
private let tokens: [String: String] = {
    let file = home.appendingPathComponent(".config/stablebar/dotfiles-theme.json")
    guard let data = try? Data(contentsOf: file),
          let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else { return [:] }
    return json["tokens"] as? [String: String] ?? [:]
}()

private func color(_ key: String, _ fallback: Color) -> Color {
    guard let hex = tokens[key], let n = UInt64(hex.dropFirst().prefix(6), radix: 16) else { return fallback }
    return Color(red: Double(n >> 16) / 255, green: Double(n >> 8 & 255) / 255, blue: Double(n & 255) / 255)
}
private let surface = color("surface", .black), card = color("surfaceRaised", .gray)
private let text = color("text", .white), muted = color("textMuted", .secondary)
private let accent = color("accent", .blue), green = color("buildSuccess", .green)
private let warning = color("warning", .orange), red = color("critical", .red)

struct Counters: Decodable {
    let cpu, system, cores, memory: Double
    func percent(since old: Counters?) -> Double? {
        guard let old, system > old.system, cpu >= old.cpu, cores > 0 else { return nil }
        return (cpu - old.cpu) / (system - old.system) * cores * 100
    }
}

struct Container: Decodable, Identifiable {
    let id, title, state, status: String
    let warning: Bool
    let sample: Counters?
    var running: Bool { state == "running" }
}

struct Stack: Decodable, Identifiable {
    let id, title, target: String
    let compose, available, active, confirm: Bool
    let items: [Container]
    var running: Int { items.filter(\.running).count }
}

struct Snapshot: Decodable {
    let fields: [String: String]
    let groups: [Stack]
}

struct Trend {
    var values: [Double] = []
    var current: Double?
    mutating func append(_ sample: Double?) {
        current = sample
        guard let sample else { values.removeAll(); return }
        values = Array((values + [sample]).suffix(60))
    }
}

func invoke(_ arguments: [String]) throws -> Data {
    let task = Process(), output = Pipe()
    task.executableURL = URL(fileURLWithPath: "/usr/bin/python3")
    task.arguments = ["-B", backend.path] + arguments
    task.standardOutput = output
    try task.run()
    let data = output.fileHandleForReading.readDataToEndOfFile()
    task.waitUntilExit()
    if task.terminationStatus != 0 { throw CocoaError(.executableLoad) }
    return data
}

@MainActor final class Model: ObservableObject {
    @Published var snapshot: Snapshot?
    @Published var error = ""
    @Published var working = ""
    private var previous: [String: Counters] = [:]
    var cpu = Trend(), memory = Trend()
    var usage: [String: Double] = [:]
    var focused = false
    private var loading = false
    private var needsRefresh = false

    func update(_ data: Snapshot) {
        let running = data.groups.flatMap(\.items).filter(\.running)
        let samples = Dictionary(uniqueKeysWithValues: running.compactMap { item in
            item.sample.map { (item.id, $0) }
        })
        usage.removeAll(keepingCapacity: true)
        for (id, sample) in samples { usage[id] = sample.percent(since: previous[id]) }
        previous = samples
        cpu.append(usage.count == running.count ? usage.values.reduce(0, +) : nil)
        memory.append(samples.count == running.count ? samples.values.map(\.memory).reduce(0, +) : nil)
        error = data.fields["error"] ?? ""
        if samples.count < running.count && error.isEmpty { error = "Some containers did not report usage." }
        working = data.fields["busy"] ?? ""
        snapshot = data
    }

    func refresh() {
        guard focused else { return }
        guard !loading else { needsRefresh = true; return }
        loading = true
        Task {
            defer {
                loading = false
                if needsRefresh { needsRefresh = false; refresh() }
            }
            do {
                let value = try await Task.detached {
                    try JSONDecoder().decode(Snapshot.self, from: invoke(["panel"]))
                }.value
                update(value)
            } catch { self.error = "Could not read Docker status." }
        }
    }

    func perform(_ action: String, _ target: String) {
        guard working.isEmpty else { return }
        working = "Updating…"
        Task {
            do {
                _ = try await Task.detached { try invoke(["worker", action, target]) }.value
                working = ""
                refresh()
            } catch { working = ""; self.error = "Could not run Docker action." }
        }
    }
}

func formatCPU(_ n: Double?) -> String {
    guard let n else { return "—" }
    return String(format: "%.1f%%", n)
}

func formatMemory(_ n: Double?) -> String {
    guard let n else { return "—" }
    let mib = n / 1048576
    if mib >= 1024 { return String(format: "%.2f GiB", mib / 1024) }
    return String(format: mib < 10 ? "%.1f MiB" : "%.0f MiB", mib)
}

struct Metric: View {
    let title, value: String
    let trend: Trend
    let tint: Color

    var body: some View {
        HStack {
            VStack(alignment: .leading, spacing: 3) {
                Text(title).font(.system(size: 11, weight: .medium)).foregroundStyle(muted)
                Text(value).font(.system(size: 19, weight: .semibold)).monospacedDigit()
            }
            Spacer(minLength: 6)
            Canvas { context, size in
                let samples = trend.values
                guard let low = samples.min(), let high = samples.max() else { return }
                let span = max(high - low, high * 0.05, 0.01)
                var line = Path()
                for (i, v) in samples.enumerated() {
                    let x = samples.count == 1 ? size.width - 3 : 3 + (size.width - 6) * Double(i) / Double(samples.count - 1)
                    let y = size.height * (0.5 - 0.85 * (v - (high + low) / 2) / span)
                    if i == 0 { line.move(to: CGPoint(x: x, y: y)) }
                    else { line.addLine(to: CGPoint(x: x, y: y)) }
                }
                context.stroke(line, with: .color(tint), lineWidth: 1.8)
                if let p = line.currentPoint {
                    context.fill(Path(ellipseIn: CGRect(x: p.x-2.5, y: p.y-2.5, width: 5, height: 5)), with: .color(tint))
                }
            }.frame(width: 94, height: 28)
        }
        .padding(.horizontal, 13).frame(maxWidth: .infinity, minHeight: 63)
        .background(card, in: RoundedRectangle(cornerRadius: 11))
    }
}

struct Dashboard: View {
    @ObservedObject var model: Model
    @State private var expanded: [String: Bool] = [:]
    @State private var visible = Set<String>()
    private var groups: [Stack] { model.snapshot?.groups ?? [] }
    private var fields: [String: String] { model.snapshot?.fields ?? [:] }
    private var running: Int { groups.map(\.running).reduce(0, +) }
    private var busy: Bool { !model.working.isEmpty }

    var body: some View {
        VStack(spacing: 12) {
            HStack(spacing: 8) {
                Image(nsImage: NSWorkspace.shared.icon(forFile: "/Applications/Docker.app"))
                    .resizable().frame(width: 25, height: 25)
                Text("Docker").font(.system(size: 16, weight: .semibold))
                if !groups.isEmpty {
                    Text("\(running) running").foregroundStyle(green)
                        .padding(.horizontal, 7).padding(.vertical, 3).background(green.opacity(0.12), in: Capsule())
                }
                Spacer()
                Button { model.refresh() } label: { Image(systemName: "arrow.clockwise").frame(width: 22, height: 22) }
                    .help("Refresh")
            }
            if model.snapshot == nil && model.error.isEmpty {
                ProgressView().controlSize(.small).frame(maxHeight: .infinity)
            }
            if !model.error.isEmpty { Text(model.error).foregroundStyle(red).lineLimit(3).help(model.error) }
            if busy { Text(model.working).foregroundStyle(accent) }
            if let message = fields["message"], !message.isEmpty {
                Text(message).foregroundStyle(muted)
                if fields["start"]?.isEmpty == false {
                    Button("Open Docker Desktop") { NSWorkspace.shared.open(URL(fileURLWithPath: "/Applications/Docker.app")) }
                        .foregroundStyle(accent)
                }
            }
            if !groups.isEmpty {
                HStack(spacing: 10) {
                    Metric(title: model.cpu.current == nil && model.error.isEmpty ? "CPU · sampling…" : "CPU",
                           value: formatCPU(model.cpu.current), trend: model.cpu, tint: accent)
                        .help("Total across running containers. 100% = one CPU core.")
                    Metric(title: "Memory", value: formatMemory(model.memory.current), trend: model.memory, tint: green)
                        .help("Container memory excluding inactive file cache")
                }
                HStack(spacing: 6) {
                    Text("Container").frame(maxWidth: .infinity, alignment: .leading)
                    Text("CPU").frame(width: 63, alignment: .trailing)
                    Text("Memory").frame(width: 84, alignment: .trailing)
                    Color.clear.frame(width: 58, height: 1)
                }.padding(.horizontal, 10).font(.system(size: 11, weight: .medium)).foregroundStyle(muted)
                ScrollView {
                    VStack(spacing: 5) {
                        ForEach(groups) { group in
                            let open = expanded[group.id] ?? (group.running > 0)
                            VStack(spacing: 0) {
                                heading(group, open)
                                if group.confirm {
                                    HStack {
                                        Text("Remove containers and networks?").foregroundStyle(warning)
                                        Spacer()
                                        Button("Cancel") { model.perform("cancel", group.target) }
                                        Button("Confirm down") { model.perform("down", group.target) }.foregroundStyle(red)
                                    }.padding(9)
                                }
                                if open { ForEach(group.items) { item in container(item) } }
                            }
                        }
                    }
                }
                HStack {
                    Text("Updated every 5s · Up to 5 min of history")
                    Spacer()
                    Text("100% CPU = 1 core")
                }.font(.system(size: 10)).foregroundStyle(muted)
            } else { Spacer(minLength: 0) }
        }
        .padding(15).frame(maxWidth: .infinity, maxHeight: .infinity)
        .font(.system(size: 12)).foregroundStyle(text).buttonStyle(.plain)
        .background(surface).clipShape(RoundedRectangle(cornerRadius: 16))
        .overlay(RoundedRectangle(cornerRadius: 16).strokeBorder(muted.opacity(0.3)))
    }

    func heading(_ group: Stack, _ open: Bool) -> some View {
        HStack(spacing: 6) {
            Button {
                expanded[group.id] = !open
            } label: {
                HStack(spacing: 7) {
                    Image(systemName: open ? "chevron.down" : "chevron.right").font(.system(size: 10, weight: .bold))
                        .frame(width: 12).opacity(group.items.isEmpty ? 0 : 1)
                    Image(systemName: group.compose ? "square.stack.3d.up" : "shippingbox").foregroundStyle(accent)
                    Text(group.title).fontWeight(.semibold).lineLimit(1).help(group.title)
                    Spacer()
                    Text(group.items.isEmpty ? "Down" : "\(group.running)/\(group.items.count) running")
                        .foregroundStyle(muted).monospacedDigit()
                }.contentShape(Rectangle())
            }
            if group.compose {
                Menu {
                    if group.available {
                        Button("Start all") { model.perform("up", group.target) }
                        if group.active {
                            Button("Restart all") { model.perform("restart-project", group.target) }
                            Button("Force recreate all") { model.perform("recreate", group.target) }
                            Divider()
                            Button("Down…", role: .destructive) { model.perform("ask", group.target) }
                        }
                    } else { Text("Compose files unavailable") }
                    if !group.active { Button("Forget project") { model.perform("forget", group.target) } }
                } label: { Image(systemName: "ellipsis.circle").frame(width: 24, height: 24) }
                .menuStyle(.borderlessButton).menuIndicator(.hidden).fixedSize()
                .help("Compose actions for \(group.title)").disabled(busy)
            }
        }.padding(.horizontal, 10).frame(height: 34).background(card, in: RoundedRectangle(cornerRadius: 8))
    }

    func container(_ item: Container) -> some View {
        HStack(spacing: 6) {
            HStack(spacing: 7) {
                Circle().fill(item.warning ? warning : item.running ? green : muted).frame(width: 7, height: 7)
                Text(item.title).lineLimit(1).truncationMode(.middle)
                Text(item.status).font(.system(size: 10)).foregroundStyle(item.warning ? warning : muted).lineLimit(1).layoutPriority(-1)
            }.padding(.leading, 18).frame(maxWidth: .infinity, alignment: .leading)
                .help("\(item.title) · \(item.status)")
            Text(formatCPU(model.usage[item.id])).frame(width: 63, alignment: .trailing)
            Text(formatMemory(item.sample?.memory)).frame(width: 84, alignment: .trailing)
            HStack(spacing: 5) {
                Spacer(minLength: 0)
                if item.running {
                    Button { model.perform("shell", item.id) } label: {
                        Image(systemName: "terminal").foregroundStyle(accent).frame(width: 20, height: 24)
                    }.help("Open shell in \(item.title)")
                }
                Menu {
                    Button("Logs ↗") { model.perform("logs", item.id) }
                    if item.running {
                        Divider()
                        Button("Restart") { model.perform("restart", item.id) }
                        Button("Stop") { model.perform("stop", item.id) }
                    } else if ["exited", "created"].contains(item.state) {
                        Button("Start") { model.perform("start", item.id) }
                    }
                } label: { Image(systemName: "ellipsis").frame(width: 24, height: 24) }
                .menuStyle(.borderlessButton).menuIndicator(.hidden).fixedSize().help("Actions for \(item.title)")
            }.frame(width: 58).disabled(busy)
        }.monospacedDigit().foregroundStyle(item.running ? text : muted)
            .padding(.horizontal, 10).frame(height: 33)
            .background(visible.contains(item.id) ? card.opacity(0.7) : .clear, in: RoundedRectangle(cornerRadius: 7))
            .onHover { inside in
                if inside { visible.insert(item.id) } else { visible.remove(item.id) }
            }
    }
}

final class Panel: NSPanel {
    override var canBecomeKey: Bool { true }
    override func cancelOperation(_ sender: Any?) { close() }
}

@MainActor final class Delegate: NSObject, NSApplicationDelegate, NSWindowDelegate {
    let model = Model()
    var panel: Panel!
    var timer: Timer?
    var outside: Any?

    func applicationDidFinishLaunching(_ notification: Notification) {
        let mouse = NSEvent.mouseLocation
        let screen = NSScreen.screens.first { $0.frame.contains(mouse) } ?? NSScreen.screens[0]
        let frame = screen.visibleFrame
        let top = min(frame.maxY, screen.frame.maxY - 30) - 6
        let width = min(522, frame.width - 16), height = min(574, top - frame.minY - 10)
        let x = min(max(frame.minX + 8, mouse.x - width/2), frame.maxX - width - 8)
        panel = Panel(contentRect: NSRect(x: x, y: top-height, width: width, height: height),
                      styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
        panel.delegate = self
        panel.isOpaque = false
        panel.backgroundColor = .clear
        panel.hasShadow = true
        panel.level = .floating
        panel.isReleasedWhenClosed = false
        panel.contentView = NSHostingView(rootView: Dashboard(model: model))
        panel.makeKeyAndOrderFront(nil)
        outside = NSEvent.addGlobalMonitorForEvents(matching: [.leftMouseDown, .rightMouseDown]) { [weak self] _ in
            self?.panel.close()
        }
    }

    func windowDidBecomeKey(_ notification: Notification) {
        model.focused = true
        model.refresh()
        timer = Timer.scheduledTimer(withTimeInterval: 5, repeats: true) { [weak self] _ in
            MainActor.assumeIsolated { self?.model.refresh() }
        }
    }
    func windowDidResignKey(_ notification: Notification) {
        timer?.invalidate()
        model.focused = false
        panel.close()
    }
    func windowWillClose(_ notification: Notification) { NSApp.terminate(nil) }
}

let app = NSApplication.shared
let delegate = Delegate()
app.setActivationPolicy(.accessory)
app.delegate = delegate
app.run()
