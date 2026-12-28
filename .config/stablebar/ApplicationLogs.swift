import AppKit
import SwiftUI

private struct Packet: Decodable, Sendable {
    let id: String?
    let title, state, text: String
    let reset: Bool
}

@MainActor private final class Feed: ObservableObject {
    @Published var title = "Application logs"
    @Published var state = "Connecting…"
    @Published var target: String?
    @Published var text = ""
    private(set) var generation = 0
    @Published var query = ""
    @Published var follow = true
    @Published var errors = false
    @Published var opening = false
    @Published var clearing = false
    private let process = Process()
    private let script = FileManager.default.homeDirectoryForCurrentUser
        .appendingPathComponent(".local/share/dotfiles/log-feed.py").path

    func start() {
        let pipe = Pipe()
        process.executableURL = URL(fileURLWithPath: "/usr/bin/python3")
        process.arguments = ["-B", script, "--follow-logs"] + Array(CommandLine.arguments.dropFirst().prefix(1))
        process.standardOutput = pipe
        process.standardInput = FileHandle.nullDevice
        do { try process.run() } catch { state = "Could not open feed"; return }
        let reader = pipe.fileHandleForReading
        DispatchQueue.global(qos: .userInitiated).async {
            var buffer = Data()
            while true {
                let chunk = reader.availableData
                if chunk.isEmpty { break }
                buffer.append(chunk)
                while let newline = buffer.firstIndex(of: 10) {
                    let line = buffer[..<newline]
                    buffer.removeSubrange(...newline)
                    if let packet = try? JSONDecoder().decode(Packet.self, from: line) {
                        // Backpressure the pipe rather than queue unbounded UI updates.
                        DispatchQueue.main.sync { self.receive(packet) }
                    }
                }
            }
            DispatchQueue.main.async { self.state = "Disconnected" }
        }
    }

    func stop() {
        if process.isRunning { process.terminate() }
    }

    private func receive(_ packet: Packet) {
        if title != packet.title { title = packet.title }
        if target != packet.id { target = packet.id }
        if state != packet.state { state = packet.state }
        guard packet.reset || !packet.text.isEmpty else { return }
        var updated = packet.reset ? packet.text : text + packet.text
        if packet.reset { generation += 1 }
        if updated.utf8.count > 300_000 {
            updated = String(decoding: updated.utf8.suffix(200_000).drop(while: { $0 & 0xc0 == 0x80 }), as: UTF8.self)
            generation += 1
        }
        text = updated
    }

    private func run(_ action: String, target: String, completion: @escaping @MainActor @Sendable (Bool) -> Void) {
        let command = Process()
        command.executableURL = URL(fileURLWithPath: "/usr/bin/python3")
        command.arguments = ["-B", script, action, target]
        command.standardOutput = FileHandle.nullDevice
        command.terminationHandler = { proc in
            DispatchQueue.main.async { completion(proc.terminationStatus == 0) }
        }
        do { try command.run() } catch { completion(false) }
    }

    func clear() {
        guard let target, !opening, !clearing else { return }
        clearing = true
        // The feed delivers the reset in order with output from the application.
        run("--clear-logs", target: target) { success in
            self.clearing = false
            if !success { self.state = "Could not clear log" }
        }
    }

    func ghostty() {
        guard let target, !opening, !clearing else { return }
        opening = true
        run("--ghostty", target: target) { success in
            if success { NSApp.terminate(nil) }
            else { self.state = "Could not open Ghostty" }
            self.opening = false
        }
    }
}

struct Output: NSViewRepresentable {
    let text, query: String
    let follow, errors: Bool
    let generation: Int

    final class Cursor {
        var generation = -1
        var query = ""
        var errors = false
        var source = 0
        var rendered = 0
    }

    func makeCoordinator() -> Cursor { Cursor() }

    func makeNSView(context: Context) -> NSScrollView {
        let scroll = NSTextView.scrollableTextView()
        let view = scroll.documentView as! NSTextView
        view.isEditable = false
        view.isSelectable = true
        view.isRichText = false
        view.drawsBackground = false
        view.textContainerInset = .init(width: 12, height: 9)
        scroll.drawsBackground = false
        scroll.hasHorizontalScroller = false
        scroll.autohidesScrollers = true
        return scroll
    }

    func updateNSView(_ scroll: NSScrollView, context: Context) {
        guard let view = scroll.documentView as? NSTextView, let storage = view.textStorage else { return }
        render(storage, cursor: context.coordinator)
        if follow && view.selectedRange().length == 0 {
            view.scrollRangeToVisible(NSRange(location: storage.length, length: 0))
        }
    }

    func render(_ storage: NSMutableAttributedString, cursor: Cursor) {
        if cursor.generation != generation || cursor.query != query || cursor.errors != errors {
            cursor.generation = generation
            cursor.query = query
            cursor.errors = errors
            cursor.source = 0
            cursor.rendered = 0
        }
        // A packet may split a line (and even the search term or severity).
        // Only re-filter that unfinished line and newly appended lines.
        let chunk = (text as NSString).substring(from: cursor.source)
        let changed = NSRange(location: cursor.rendered, length: storage.length - cursor.rendered)
        let output = NSMutableAttributedString()
        let font = NSFont.monospacedSystemFont(ofSize: 12, weight: .regular)
        if !chunk.isEmpty {
            chunk.enumerateSubstrings(in: chunk.startIndex..., options: .byLines) { line, _, range, _ in
                if let line, query.isEmpty || line.localizedCaseInsensitiveContains(query) {
                    let bad = ["error", "exception", "failed", "fatal"].contains { line.localizedCaseInsensitiveContains($0) }
                    if !errors || bad {
                        let color: NSColor = bad ? .systemRed : line.localizedCaseInsensitiveContains("warn") ? .systemOrange :
                            line.hasPrefix("──") ? .controlAccentColor : .labelColor
                        output.append(NSAttributedString(string: String(chunk[range]), attributes: [.font: font, .foregroundColor: color]))
                    }
                }
                if range.upperBound < chunk.endIndex || chunk[range].last?.isNewline == true {
                    cursor.source += chunk[range].utf16.count
                    cursor.rendered = changed.location + output.length
                }
            }
        }
        if changed.length > 0 || output.length > 0 { storage.replaceCharacters(in: changed, with: output) }
    }
}

private struct ToolbarButton: ButtonStyle {
    var selected = false
    var tint = Color.accentColor

    func makeBody(configuration: Configuration) -> some View {
        configuration.label.modifier(Highlight(selected: selected, tint: tint, pressed: configuration.isPressed))
    }

    private struct Highlight: ViewModifier {
        let selected: Bool
        let tint: Color
        let pressed: Bool
        @Environment(\.isEnabled) private var enabled
        @State private var hovering = false

        func body(content: Content) -> some View {
            let highlighted = enabled && (hovering || pressed)
            content
                .foregroundStyle(selected || highlighted ? tint : Color.primary)
                .padding(.horizontal, 7)
                .frame(minWidth: 28, minHeight: 26)
                .background {
                    RoundedRectangle(cornerRadius: 6)
                        .fill(tint.opacity(pressed ? 0.32 : highlighted ? 0.23 : selected ? 0.14 : 0))
                }
                .contentShape(Rectangle())
                .opacity(enabled ? 1 : 0.4)
                .onHover { hovering = $0 }
        }
    }
}

private struct ConsoleView: View {
    @ObservedObject var feed: Feed
    @FocusState var searching: Bool
    var body: some View {
        VStack(spacing: 0) {
            HStack(spacing: 12) {
                Image(systemName: "terminal").foregroundStyle(.secondary)
                Text(feed.title).font(.headline).lineLimit(1).truncationMode(.middle)
                Text(feed.state).font(.caption).foregroundStyle(.secondary).lineLimit(1)
                Spacer()
                TextField("Filter output", text: $feed.query)
                    .textFieldStyle(.roundedBorder).frame(width: 170).focused($searching)
                    .help("Filter output   ⌘F")
                HStack(spacing: 4) {
                    Button { feed.errors.toggle() } label: { Image(systemName: "exclamationmark.triangle") }
                        .buttonStyle(ToolbarButton(selected: feed.errors))
                        .accessibilityLabel("Errors only").accessibilityValue(feed.errors ? "On" : "Off")
                        .help(feed.errors ? "Show all output" : "Show only error lines")
                    Button { feed.follow.toggle() } label: { Image(systemName: "arrow.down.to.line") }
                        .buttonStyle(ToolbarButton(selected: feed.follow))
                        .accessibilityLabel("Auto-scroll").accessibilityValue(feed.follow ? "On" : "Off")
                        .help(feed.follow ? "Pause auto-scroll" : "Follow new output")
                    Button { feed.clear() } label: { Image(systemName: "trash") }
                        .buttonStyle(ToolbarButton(tint: .red))
                        .disabled(feed.target == nil || feed.text.isEmpty || feed.opening || feed.clearing)
                        .accessibilityLabel("Clear application log")
                        .help("Clear all output for this configuration")
                }
                Divider().frame(height: 17)
                Button { feed.ghostty() } label: { Label("Open in Ghostty", systemImage: "arrow.up.forward.square") }
                    .disabled(feed.target == nil || feed.opening || feed.clearing)
                    .help("Follow this log in a new Ghostty window")
                Button { NSApp.terminate(nil) } label: { Image(systemName: "xmark") }
                    .accessibilityLabel("Close").help("Close   Esc or ⌘W")
            }
            .buttonStyle(ToolbarButton()).controlSize(.small)
            .padding(.horizontal, 18).padding(.vertical, 9)
            Divider()
            ZStack {
                Output(text: feed.text, query: feed.query, follow: feed.follow, errors: feed.errors, generation: feed.generation)
                if feed.text.isEmpty {
                    Text(feed.target == nil ? feed.state : "Waiting for output…")
                        .foregroundStyle(.secondary)
                }
            }
        }
        .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 16))
        .overlay(RoundedRectangle(cornerRadius: 16).strokeBorder(.primary.opacity(0.12)))
        .onReceive(NotificationCenter.default.publisher(for: .init("FocusLogFilter"))) { _ in searching = true }
    }
}

private final class Panel: NSPanel {
    override var canBecomeKey: Bool { true }
    override func sendEvent(_ event: NSEvent) {
        if event.type == .keyDown {
            if event.keyCode == 53 { close(); return }
            if event.modifierFlags.intersection(.deviceIndependentFlagsMask) == .command,
               let key = event.charactersIgnoringModifiers {
                if key == "f" { NotificationCenter.default.post(name: .init("FocusLogFilter"), object: nil); return }
                if key == "w" { close(); return }
                if let action = ["a": "selectAll:", "c": "copy:", "v": "paste:", "x": "cut:"][key],
                   tryToPerform(Selector(action), with: nil) || firstResponder?.tryToPerform(Selector(action), with: nil) == true {
                    return
                }
            }
        }
        super.sendEvent(event)
    }
}

@MainActor private final class Delegate: NSObject, NSApplicationDelegate, NSWindowDelegate {
    let feed = Feed()
    private var panel: Panel!
    private var outside: Any?
    func applicationDidFinishLaunching(_ notification: Notification) {
        let screen = NSScreen.screens.first { $0.frame.contains(NSEvent.mouseLocation) } ?? NSScreen.screens[0]
        let area = screen.visibleFrame
        let width = round(area.width * 0.90), height = round(area.height * 0.56)
        let top = min(area.maxY, screen.frame.maxY - 30) - 6
        let frame = NSRect(x: round(area.midX - width / 2), y: top - height, width: width, height: height)
        panel = Panel(contentRect: frame.offsetBy(dx: 0, dy: 36), styleMask: [.borderless, .nonactivatingPanel],
                      backing: .buffered, defer: false)
        panel.delegate = self
        panel.acceptsMouseMovedEvents = true
        panel.isOpaque = false
        panel.backgroundColor = .clear
        panel.level = .floating
        panel.hasShadow = true
        panel.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .ignoresCycle]
        panel.isReleasedWhenClosed = false
        panel.contentView = NSHostingView(rootView: ConsoleView(feed: feed).frame(width: width, height: height))
        panel.alphaValue = 0
        panel.makeKeyAndOrderFront(nil)
        NSAnimationContext.runAnimationGroup { context in
            context.duration = NSWorkspace.shared.accessibilityDisplayShouldReduceMotion ? 0 : 0.12
            panel.animator().setFrame(frame, display: true)
            panel.animator().alphaValue = 1
        }
        outside = NSEvent.addGlobalMonitorForEvents(matching: [.leftMouseDown, .rightMouseDown]) { [weak self] _ in
            if self?.feed.opening == false { self?.panel.close() }
        }
        feed.start()
    }
    func windowDidResignKey(_ notification: Notification) { if !feed.opening { panel.close() } }
    func windowWillClose(_ notification: Notification) { NSApp.terminate(nil) }
    func applicationWillTerminate(_ notification: Notification) { feed.stop() }
}

#if !LOG_RENDER_TEST
@main
private struct ApplicationLogs {
    @MainActor static func main() {
        let app = NSApplication.shared
        let delegate = Delegate()
        app.setActivationPolicy(.accessory)
        app.delegate = delegate
        withExtendedLifetime(delegate) { app.run() }
    }
}
#endif
