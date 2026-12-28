import AppKit

@main
struct RenderCheck {
    @MainActor static func main() {
        let storage = NSMutableAttributedString()
        let cursor = Output.Cursor()
        var text = ""
        func check(_ chunk: String, _ expected: String, query: String = "", errors: Bool = false, reset: Bool = false) {
            text = reset ? chunk : text + chunk
            let view = Output(text: text, query: query, follow: false, errors: errors, generation: reset ? 1 : 0)
            view.render(storage, cursor: cursor)
            precondition(storage.string == expected, "Expected \(expected), received \(storage.string)")
        }
        check("ready 🏔\n\nerr", "ready 🏔\n\nerr")
        check("or: missing key", "ready 🏔\n\nerror: missing key")
        precondition(storage.attribute(.foregroundColor, at: storage.length-1, effectiveRange: nil) as? NSColor == .systemRed)
        check("\nwarn: low\nEXC", "error: missing key\n", errors: true)
        check("EPTION\n", "error: missing key\nEXCEPTION\n", errors: true)
        check("other\npe", "", query: "pet")
        check("t clinic\n", "pet clinic\n", query: "pet")
        check("", text)
        check("", "", reset: true)
        check("after clear", "after clear")
        print("CHECK incremental rendering, Unicode, partial lines, filters, styles and reset")
    }
}
