import AppKit
import Foundation

// Testable gate: metadata first, content only after explicit user paste and a
// changed ownership count. Unexpected text is never rendered or persisted.
func receive(baseline: Int, expected: String = "991102", count: () -> Int, text: () -> String?) -> String {
    let before = count()
    guard before != baseline else { return "unchanged" }
    guard let value = text() else { return "rejected" }
    guard count() == before, Array(value.utf8) == Array(expected.utf8) else {
        return "rejected"
    }
    return "matched"
}

let args = Array(CommandLine.arguments.dropFirst())
if args == ["--self-test"] {
    var reads = 0
    assert(receive(baseline: 4, count: { 4 }, text: { reads += 1; return "private" }) == "unchanged")
    assert(reads == 0)
    for bad in ["991102\n", " 991102", "PID 991102", "private", ""] {
        assert(receive(baseline: 4, count: { 5 }, text: { bad }) == "rejected")
    }
    assert(receive(baseline: 4, count: { 5 }, text: { "991102" }) == "matched")
    var n = 4
    assert(receive(baseline: 4, count: { n += 1; return n }, text: { "991102" }) == "rejected")
    assert(receive(baseline: 4, expected: "12345", count: { 5 }, text: { "12345" }) == "matched")
    assert(receive(baseline: 4, expected: "12345", count: { 5 }, text: { "991102" }) == "rejected")
    print("receiver gate tests passed; no pasteboard or native application accessed")
    exit(0)
}
let expected: String
if args.count == 1 {
    expected = "991102" // Backward-compatible synthetic-fixture receiver.
} else if args.count == 3, args[1] == "--expected-pid",
          let pid = Int32(args[2]), pid > 0, String(pid) == args[2] {
    expected = args[2] // Supplied only by the trusted owned-process verifier.
} else { exit(2) }
let destination = URL(fileURLWithPath: args[0])

final class Receiver: NSView {
    let baseline: Int
    let label = NSTextField(labelWithString: "After Copy PID in the owned verification app, press Command-V here.")
    init() {
        // Metadata only; do not read, clear, seed, back up or restore contents.
        baseline = NSPasteboard.general.changeCount
        super.init(frame: NSRect(x: 0, y: 0, width: 650, height: 190))
        label.frame = NSRect(x: 24, y: 95, width: 600, height: 60)
        label.maximumNumberOfLines = 3
        addSubview(label)
        let button = NSButton(title: "Paste copied PID", target: self, action: #selector(pasteCopied))
        button.frame = NSRect(x: 24, y: 35, width: 200, height: 40)
        addSubview(button)
    }
    required init?(coder: NSCoder) { fatalError("Not supported") }
    override var acceptsFirstResponder: Bool { true }
    override func performKeyEquivalent(with event: NSEvent) -> Bool {
        if event.modifierFlags.contains(.command), event.charactersIgnoringModifiers == "v" {
            pasteCopied(); return true
        }
        return super.performKeyEquivalent(with: event)
    }
    @objc func pasteCopied() {
        let result = receive(baseline: baseline, expected: expected,
                             count: { NSPasteboard.general.changeCount },
                             text: { NSPasteboard.general.string(forType: .string) })
        // Persist only a decision and, on exact match, the known fixture value.
        var record: [String: Any] = ["status": result, "user_paste": true,
                                   "at": Date().timeIntervalSince1970]
        if result == "matched" { record["expected_utf8"] = Array(expected.utf8) }
        do {
            let data = try JSONSerialization.data(withJSONObject: record, options: [.sortedKeys])
            try data.write(to: destination, options: .atomic)
            label.stringValue = result == "matched" ? "Exact copied PID matched: \(expected)" : "Paste refused. No unexpected text was displayed or saved."
        } catch { label.stringValue = "Cannot save verification decision." }
    }
}

let app = NSApplication.shared
app.setActivationPolicy(.regular)
let receiver = Receiver()
let window = NSWindow(contentRect: receiver.frame, styleMask: [.titled, .closable], backing: .buffered, defer: false)
window.title = "Copy PID verification — dedicated paste destination"
window.contentView = receiver
window.center()
window.makeKeyAndOrderFront(nil)
window.makeFirstResponder(receiver)
app.activate(ignoringOtherApps: true)
app.run()
