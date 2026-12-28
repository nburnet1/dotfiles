import AppKit
import SwiftUI

private struct Group {
    let title: String
    let rows: [(String, String)]
    init(_ title: String, _ rows: [(String, String)]) {
        self.title = title
        self.rows = rows
    }
}

private let groups = [
    Group("Quick access", [
        ("⌥ ⇧ ⌫", "Toggle keyboard shortcuts"),
        ("⌥ `", "Ghostty quick terminal"),
        ("⌥ ⇧ `", "Excalidraw sketchpad"),
        ("⌥ ↩", "New Ghostty window"),
        ("⌥ ;", "Development · builds and tests"),
        ("⌥ ⇧ Tab", "Application logs · open in Ghostty"),
        ("⌥ '", "Todos · quick entry"),
        ("⌃ ⌥ M", "Mission Control · window overview"),
    ]),
    Group("Windows", [
        ("⌥ H / J / K / L", "Focus left / down / up / right"),
        ("⌥ ⇧ H / J / K / L", "Move left / down / up / right"),
        ("⌥ − / =", "Shrink / grow focused tile"),
        ("⌥ ⇧ Space", "Float or retile focused window"),
    ]),
    Group("Wings", [
        ("⌥ 0", "Toggle wings on this workspace"),
        ("⌥ ⇧ [", "Tile left · repeat to return to center"),
        ("⌥ ⇧ ]", "Tile right · repeat to return to center"),
    ]),
    Group("Layouts", [
        ("⌥ /", "BSP · tiled splits"),
        ("⌥ ⇧ /", "Flip focused BSP split"),
        ("⌥ ,", "Stack"),
        ("⌥ .", "Scrolling"),
        ("⌥ \\", "Master stack"),
        ("⌥ ⇧ \\", "Promote to master"),
        ("⌥ Space", "Float entire workspace"),
    ]),
    Group("Workspaces · key = 1–9 or A–Z except H J K L", [
        ("⌥ key", "Switch to workspace"),
        ("⌥ ⇧ key", "Move window and follow"),
        ("⌥ Tab", "Previous workspace"),
    ]),
    Group("Service mode · press ⌥ ⇧ ; first", [
        ("Esc", "Reload Rift configuration"),
        ("R", "Balance tiles"),
        ("F", "Float or retile focused window"),
        ("⌥ ⇧ H / J / K / L", "Join left / down / up / right"),
    ]),
    Group("Development · popup focused", [
        ("⌘ ↩", "Run or restart selected configuration"),
        ("⌘ .", "Stop selected configuration"),
        ("⌥ ⇧ B", "Toggle auto-build"),
        ("⌥ ⇧ T", "Toggle auto-tests"),
        ("⌘ ⇧ R", "Toggle application auto-restart"),
        ("⌘ ⇧ L", "Open application logs in Ghostty"),
        ("⌘ D", "Debug first failed test"),
        ("⌘ B", "Build project"),
        ("⌘ T", "Run all tests"),
        ("⌘ P", "Run pinned test classes"),
        ("⌘ R", "Retry unresolved failures"),
        ("⌘ L", "Open latest failure log"),
        ("Esc", "Go back or close"),
    ]),
    Group("Todos · popup focused", [
        ("↩", "Add todo"),
        ("Esc", "Go back or close"),
    ]),
    Group("Neovim · Markdown normal mode", [
        ("Space m i", "Paste clipboard image"),
        ("Space c p", "Toggle browser preview"),
        ("Space u m", "Toggle inline rendering"),
    ]),
]

private struct Shortcuts: View {
    @State private var query = ""
    @FocusState private var searching: Bool

    private var matches: [Group] {
        let words = query.lowercased().split(whereSeparator: \.isWhitespace)
        return groups.compactMap { group in
            let rows = group.rows.filter { keys, action in
                var text = "\(group.title) \(keys) \(action)".lowercased()
                for (symbol, name) in [("⌥", "option alt"), ("⇧", "shift"), ("⌘", "command cmd"),
                                       ("⌃", "control ctrl"), ("⌫", "backspace delete"), ("↩", "return enter"),
                                       ("`", "grave backtick"), ("−", "- minus")] where text.contains(symbol) {
                    text += " " + name
                }
                return words.allSatisfy { text.contains($0) }
            }
            return rows.isEmpty ? nil : Group(group.title, rows)
        }
    }

    var body: some View {
        let results = matches
        VStack(spacing: 0) {
            HStack(spacing: 12) {
                Image(systemName: "magnifyingglass").foregroundStyle(.secondary)
                TextField("Search shortcuts…", text: $query)
                    .textFieldStyle(.plain).focused($searching)
                Image(systemName: "keyboard").foregroundStyle(.secondary)
            }.font(.title3).padding(18)
            Divider()
            ScrollView {
                VStack(alignment: .leading, spacing: 14) {
                    ForEach(results, id: \.title) { group in
                        VStack(alignment: .leading, spacing: 6) {
                            Text(group.title).font(.headline).foregroundStyle(.secondary)
                            ForEach(group.rows, id: \.0) { keys, action in
                                HStack {
                                    Text(action)
                                    Spacer()
                                    Text(keys).font(.system(.body, design: .rounded).weight(.medium))
                                        .padding(.horizontal, 8).padding(.vertical, 3)
                                        .background(.primary.opacity(0.08), in: RoundedRectangle(cornerRadius: 5))
                                }
                            }
                        }
                    }
                }.padding(18)
            }
            .id(query)
            .overlay {
                if results.isEmpty { Text("No matching shortcuts").foregroundStyle(.secondary) }
            }
            Divider()
            HStack {
                Text("⌥ Option     ⇧ Shift     ⌃ Control     ⌘ Command")
                Spacer()
                Text("Esc to close")
            }.font(.caption).foregroundStyle(.secondary).padding(.horizontal, 18).padding(.vertical, 10)
        }
        .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 16))
        .overlay(RoundedRectangle(cornerRadius: 16).strokeBorder(.primary.opacity(0.14)))
        .onAppear { searching = true }
    }
}

private final class Panel: NSPanel {
    override var canBecomeKey: Bool { true }
    override func sendEvent(_ event: NSEvent) {
        if event.type == .keyDown && event.keyCode == 53 { close(); return }
        super.sendEvent(event)
    }
}

@MainActor private final class Delegate: NSObject, NSApplicationDelegate, NSWindowDelegate {
    private var panel: Panel!
    private var outside: Any?

    func applicationDidFinishLaunching(_ notification: Notification) {
        let screen = NSScreen.screens.first { $0.frame.contains(NSEvent.mouseLocation) } ?? NSScreen.screens[0]
        let area = screen.visibleFrame
        let width = min(570, area.width - 32), height = min(720, area.height - 88)
        let frame = NSRect(x: area.midX - width / 2, y: area.midY - height / 2, width: width, height: height)
        panel = Panel(contentRect: frame, styleMask: [.borderless, .nonactivatingPanel],
                      backing: .buffered, defer: false)
        panel.delegate = self
        panel.isOpaque = false
        panel.backgroundColor = .clear
        panel.hasShadow = true
        panel.level = .popUpMenu
        panel.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .ignoresCycle]
        panel.isReleasedWhenClosed = false
        panel.contentView = NSHostingView(rootView: Shortcuts().frame(width: width, height: height))
        panel.makeKeyAndOrderFront(nil)
        outside = NSEvent.addGlobalMonitorForEvents(matching: [.leftMouseDown, .rightMouseDown]) { [weak self] _ in
            self?.panel.close()
        }
    }

    func windowDidResignKey(_ notification: Notification) { panel.close() }
    func windowWillClose(_ notification: Notification) { NSApp.terminate(nil) }
}

private let app = NSApplication.shared
private let delegate = Delegate()
app.setActivationPolicy(.accessory)
app.delegate = delegate
app.run()
