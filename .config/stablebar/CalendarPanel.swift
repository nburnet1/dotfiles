import AppKit
import SwiftUI

// The graphical macOS picker has a fixed intrinsic size. Scale its coordinate
// system as well as its frame so clicks still land on the displayed day.
private struct MonthPicker: NSViewRepresentable {
    @Binding var selection: Date
    static let width: CGFloat = 236
    static let nativeSize = makePicker().frame.size
    static let height = ceil(width * nativeSize.height / nativeSize.width)

    final class Coordinator: NSObject {
        let selection: Binding<Date>
        init(_ selection: Binding<Date>) { self.selection = selection }
        @MainActor @objc func changed(_ sender: NSDatePicker) {
            selection.wrappedValue = sender.dateValue
        }
    }

    func makeCoordinator() -> Coordinator { Coordinator($selection) }

    private static func makePicker() -> NSDatePicker {
        let picker = NSDatePicker()
        picker.datePickerStyle = .clockAndCalendar
        picker.datePickerElements = .yearMonthDay
        picker.sizeToFit()
        return picker
    }

    func makeNSView(context: Context) -> NSView {
        let picker = Self.makePicker()
        picker.dateValue = selection
        picker.target = context.coordinator
        picker.action = #selector(Coordinator.changed(_:))
        let container = NSView(frame: NSRect(x: 0, y: 0, width: Self.width, height: Self.height))
        container.addSubview(picker)
        container.bounds = picker.frame
        container.wantsLayer = true
        container.layer?.cornerRadius = 12 * picker.frame.width / Self.width
        container.layer?.cornerCurve = .continuous
        container.layer?.masksToBounds = true
        return container
    }

    func updateNSView(_ nsView: NSView, context: Context) {
        if let picker = nsView.subviews.first as? NSDatePicker, picker.dateValue != selection {
            picker.dateValue = selection
        }
    }
}

private struct CalendarView: View {
    @State private var selection = Date()
    private let pacific = TimeZone(identifier: "America/Los_Angeles")!

    var body: some View {
        VStack(spacing: 12) {
            TimelineView(.everyMinute) { tick in
                HStack(spacing: 22) {
                    clock("Local", tick.date, .autoupdatingCurrent)
                    Spacer(minLength: 0)
                    clock("Pacific", tick.date, pacific)
                }
            }
            Divider()
            MonthPicker(selection: $selection)
                .frame(width: MonthPicker.width, height: MonthPicker.height)
            Divider()
            HStack {
                Button("Today") { selection = Date() }
                Spacer()
                Button("Open Calendar") {
                    NSWorkspace.shared.open(URL(fileURLWithPath: "/System/Applications/Calendar.app"))
                    NSApp.terminate(nil)
                }
            }
            .controlSize(.small)
        }
        .frame(width: MonthPicker.width)
        .fixedSize(horizontal: true, vertical: true)
        .padding(16)
        .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 18))
        .overlay(RoundedRectangle(cornerRadius: 18).strokeBorder(.primary.opacity(0.12)))
    }

    private func clock(_ title: String, _ now: Date, _ zone: TimeZone) -> some View {
        VStack(alignment: .leading, spacing: 2) {
            Text("\(title) · \(zone.abbreviation(for: now) ?? zone.identifier)")
                .font(.caption).foregroundStyle(.secondary)
            Text(now.formatted(Date.FormatStyle(timeZone: zone).hour().minute()))
                .font(.title2.monospacedDigit())
        }
    }
}

private final class Panel: NSPanel {
    override var canBecomeKey: Bool { true }
    override func cancelOperation(_ sender: Any?) { close() }
}

@MainActor private final class Delegate: NSObject, NSApplicationDelegate, NSWindowDelegate {
    private var panel: Panel!
    private var outside: Any?

    func applicationDidFinishLaunching(_ notification: Notification) {
        let mouse = NSEvent.mouseLocation
        let screen = NSScreen.screens.first { $0.frame.contains(mouse) } ?? NSScreen.screens[0]
        let frame = screen.visibleFrame
        let view = NSHostingView(rootView: CalendarView())
        let size = view.fittingSize
        let x = min(max(frame.minX + 8, mouse.x - size.width / 2), frame.maxX - size.width - 8)
        let top = min(frame.maxY, screen.frame.maxY - 30) - 6
        panel = Panel(contentRect: NSRect(x: x, y: top - size.height, width: size.width, height: size.height),
                      styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
        panel.delegate = self
        panel.isOpaque = false
        panel.backgroundColor = .clear
        panel.hasShadow = true
        panel.level = .popUpMenu
        panel.isReleasedWhenClosed = false
        panel.contentView = view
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
