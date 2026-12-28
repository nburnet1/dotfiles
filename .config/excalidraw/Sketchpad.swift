import AppKit
import WebKit

final class Panel: NSPanel {
    override var canBecomeKey: Bool { true }

    // WebKit forwards tool keys that the canvas handles without preventDefault().
    // Don't let those fall through to AppKit's default alert sound.
    override func keyDown(with event: NSEvent) {
        if event.modifierFlags.intersection([.command, .control, .option, .function]).isEmpty,
           let key = event.charactersIgnoringModifiers, key.count == 1,
           key.rangeOfCharacter(from: .controlCharacters) == nil {
            return
        }
        super.keyDown(with: event)
    }
}

@MainActor final class Pad: NSObject, NSApplicationDelegate, NSWindowDelegate,
    WKURLSchemeHandler, WKScriptMessageHandlerWithReply, WKNavigationDelegate, WKUIDelegate, WKDownloadDelegate {
    let panel = Panel(contentRect: .zero, styleMask: [.borderless, .nonactivatingPanel],
                      backing: .buffered, defer: false)
    var web: WKWebView!
    var outside: Any?
    var picking = false
    let smoke = CommandLine.arguments.contains("--smoke")
    let scene = FileManager.default.homeDirectoryForCurrentUser
        .appendingPathComponent(".local/state/dotfiles/sketchpad.excalidraw")

    func applicationDidFinishLaunching(_ notification: Notification) {
        let config = WKWebViewConfiguration()
        config.setURLSchemeHandler(self, forURLScheme: "sketchpad")
        config.userContentController.addScriptMessageHandler(self, contentWorld: .page, name: "pad")
        web = WKWebView(frame: NSRect(x: 0, y: 0, width: 1024, height: 720), configuration: config)
        web.navigationDelegate = self
        web.uiDelegate = self
        web.wantsLayer = true
        web.layer?.cornerRadius = 16
        web.layer?.masksToBounds = true
        panel.contentView = web
        panel.delegate = self
        panel.level = .floating
        panel.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .ignoresCycle]
        panel.isOpaque = false
        panel.backgroundColor = .clear
        panel.hasShadow = true
        panel.isReleasedWhenClosed = false
        let menu = NSMenu()
        let edit = NSMenu(title: "Edit")
        for (title, action, key) in [("Cut", "cut:", "x"), ("Copy", "copy:", "c"),
                                     ("Paste", "paste:", "v"), ("Select All", "selectAll:", "a")] {
            edit.addItem(withTitle: title, action: Selector(action), keyEquivalent: key)
        }
        let item = NSMenuItem()
        item.submenu = edit
        menu.addItem(item)
        NSApp.mainMenu = menu
        web.load(URLRequest(url: URL(string: "sketchpad://local/index.html")!))
        if smoke {
            DispatchQueue.main.asyncAfter(deadline: .now() + 4) {
                self.web.evaluateJavaScript("!!window.padAPI && !!document.querySelector('canvas') && !document.getElementById('error').textContent") { result, error in
                    print("Canvas ready:", result ?? "no", error as Any)
                    exit(result as? Bool == true ? 0 : 1)
                }
            }
        } else {
            show()
            outside = NSEvent.addGlobalMonitorForEvents(matching: [.leftMouseDown, .rightMouseDown]) { [weak self] _ in
                self?.hide()
            }
        }
    }

    func show() {
        let screen = NSScreen.screens.first { $0.frame.contains(NSEvent.mouseLocation) } ?? NSScreen.screens[0]
        let area = screen.visibleFrame
        let top = min(area.maxY, screen.frame.maxY - 30) - 6
        let width = round(area.width * 0.9), height = round(area.height * 0.8)
        let frame = NSRect(x: round(area.midX - width / 2), y: top - height, width: width, height: height)
        panel.setFrame(frame.offsetBy(dx: 0, dy: 32), display: false)
        panel.alphaValue = 0
        panel.makeKeyAndOrderFront(nil)
        panel.makeFirstResponder(web)
        NSAnimationContext.runAnimationGroup { context in
            context.duration = NSWorkspace.shared.accessibilityDisplayShouldReduceMotion ? 0 : 0.12
            panel.animator().setFrame(frame, display: true)
            panel.animator().alphaValue = 1
        }
    }

    func hide() {
        guard panel.isVisible, !picking else { return }
        web.evaluateJavaScript("window.flushScene?.()")
        panel.orderOut(nil)
    }

    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        if panel.isVisible { hide() } else { show() }
        return false
    }

    func windowDidResignKey(_ notification: Notification) { hide() }

    func webView(_ webView: WKWebView, start task: WKURLSchemeTask) {
        guard let url = task.request.url, url.host == "local",
              let root = Bundle.main.resourceURL?.appendingPathComponent("web"),
              case let file = root.appendingPathComponent(url.path).standardizedFileURL,
              file.path.hasPrefix(root.path + "/"), let data = try? Data(contentsOf: file)
        else { task.didFailWithError(URLError(.fileDoesNotExist)); return }
        let mime = ["js": "text/javascript", "css": "text/css", "html": "text/html", "woff2": "font/woff2"]
        task.didReceive(URLResponse(url: url, mimeType: mime[file.pathExtension] ?? "application/octet-stream",
                                    expectedContentLength: data.count, textEncodingName: nil))
        task.didReceive(data)
        task.didFinish()
    }
    func webView(_ webView: WKWebView, stop task: WKURLSchemeTask) {}

    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage,
                               replyHandler reply: @escaping @MainActor @Sendable (Any?, String?) -> Void) {
        guard message.frameInfo.isMainFrame, message.frameInfo.request.url?.host == "local",
              let body = message.body as? [String: String], let value = body["value"]
        else { reply(nil, "Invalid message"); return }
        do {
            switch body["action"] {
            case "load":
                if !smoke && FileManager.default.fileExists(atPath: scene.path) {
                    reply(try String(contentsOf: scene, encoding: .utf8), nil)
                } else { reply("", nil) }
                return
            case "save":
                if !smoke {
                    try FileManager.default.createDirectory(at: scene.deletingLastPathComponent(), withIntermediateDirectories: true)
                    try Data(value.utf8).write(to: scene, options: .atomic)
                }
            case "png":
                guard let data = Data(base64Encoded: value), data.starts(with: [137,80,78,71,13,10,26,10])
                else { reply(nil, "Invalid PNG"); return }
                if !smoke {
                    NSPasteboard.general.clearContents()
                    NSPasteboard.general.setData(data, forType: .png)
                }
            case "text":
                if !smoke {
                    NSPasteboard.general.clearContents()
                    NSPasteboard.general.setString(value, forType: .string)
                }
            case "error": NSLog("Sketchpad: %@", value)
            default: reply(nil, "Invalid action"); return
            }
            reply(true, nil)
        } catch { reply(nil, error.localizedDescription) }
    }

    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping @MainActor (WKNavigationActionPolicy) -> Void) {
        let url = action.request.url
        if action.shouldPerformDownload || url?.scheme == "blob" {
            decisionHandler(.download)
        } else if url?.scheme == "sketchpad" && url?.host == "local" {
            decisionHandler(.allow)
        } else {
            if let url, action.navigationType == .linkActivated, ["https","http"].contains(url.scheme) {
                NSWorkspace.shared.open(url)
            }
            decisionHandler(.cancel)
        }
    }

    func webView(_ webView: WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload) {
        download.delegate = self
    }
    func download(_ download: WKDownload, decideDestinationUsing response: URLResponse,
                  suggestedFilename: String, completionHandler: @escaping @MainActor @Sendable (URL?) -> Void) {
        picking = true
        let save = NSSavePanel()
        save.nameFieldStringValue = suggestedFilename
        completionHandler(save.runModal() == .OK ? save.url : nil)
        picking = false
        panel.makeKey()
    }
    func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping @MainActor @Sendable ([URL]?) -> Void) {
        picking = true
        let open = NSOpenPanel()
        open.allowsMultipleSelection = parameters.allowsMultipleSelection
        completionHandler(open.runModal() == .OK ? open.urls : nil)
        picking = false
        panel.makeKey()
    }
}

umask(0o077)
let app = NSApplication.shared
let delegate = Pad()
app.setActivationPolicy(.accessory)
app.delegate = delegate
app.run()
