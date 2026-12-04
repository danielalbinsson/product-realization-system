import Foundation
import ApplicationServices
import CoreGraphics
import Vision

func emit(_ value: Any) {
    do {
        let data = try JSONSerialization.data(withJSONObject: value, options: [.sortedKeys])
        print(String(decoding: data, as: UTF8.self))
    } catch {
        fputs("Cannot encode native observation.\n", stderr)
        exit(2)
    }
}

let arguments = Array(CommandLine.arguments.dropFirst())
guard let command = arguments.first else { exit(2) }
switch command {
case "preflight":
    emit(["accessibility": AXIsProcessTrusted(),
          "post_events": CGPreflightPostEventAccess(),
          "screen_capture": CGPreflightScreenCaptureAccess()])
case "window":
    guard arguments.count == 2, let pid = Int(arguments[1]) else { exit(2) }
    let windows = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as? [[String: Any]] ?? []
    let candidates = windows.filter {
        ($0[kCGWindowOwnerPID as String] as? Int) == pid &&
        ($0[kCGWindowLayer as String] as? Int) == 0
    }.sorted {
        let a = $0[kCGWindowBounds as String] as? [String: Double] ?? [:]
        let b = $1[kCGWindowBounds as String] as? [String: Double] ?? [:]
        return (a["Width"] ?? 0) * (a["Height"] ?? 0) > (b["Width"] ?? 0) * (b["Height"] ?? 0)
    }
    guard let window = candidates.first, let number = window[kCGWindowNumber as String] as? Int else {
        emit(["available": false]); break
    }
    emit(["available": true, "window_id": number, "owner_pid": pid,
          "bounds": window[kCGWindowBounds as String] ?? [:]])
case "ocr":
    guard arguments.count == 2 else { exit(2) }
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    request.recognitionLanguages = ["en-US"]
    request.usesLanguageCorrection = false
    do {
        try VNImageRequestHandler(url: URL(fileURLWithPath: arguments[1])).perform([request])
        let rows: [[String: Any]] = (request.results ?? []).prefix(160).compactMap { observation in
            guard let candidate = observation.topCandidates(1).first else { return nil }
            let box = observation.boundingBox
            return ["text": String(candidate.string.prefix(1000)), "confidence": candidate.confidence,
                    "x": box.origin.x, "y": box.origin.y, "width": box.width, "height": box.height]
        }
        // Isolate the existing desktop toolbar's search field. A changed search
        // must not make a filtered-empty view count as observed process removal.
        let query = VNRecognizeTextRequest()
        query.recognitionLevel = .accurate
        query.recognitionLanguages = ["en-US"]
        query.usesLanguageCorrection = false
        // Keep the entire first glyph in shadowless window captures. The text
        // starts near x=.240; x=.246 clipped its leading character. Preserve
        // the right edge and retain exact query matching in the adapter.
        query.regionOfInterest = CGRect(x: 0.236, y: 0.875, width: 0.616, height: 0.08)
        try VNImageRequestHandler(url: URL(fileURLWithPath: arguments[1])).perform([query])
        let queryLines = (query.results ?? []).prefix(8).compactMap { $0.topCandidates(1).first?.string }
        emit(["lines": rows, "query_lines": queryLines])
    } catch {
        fputs("Native text observation failed: \(error.localizedDescription)\n", stderr)
        exit(2)
    }
default:
    exit(2)
}
