// Process only the selected camera crop. Return one unambiguous clock or no text.
import Foundation
import Vision

guard CommandLine.arguments.count == 2 else { exit(1) }
let request = VNRecognizeTextRequest()
request.recognitionLevel = .accurate
request.usesLanguageCorrection = false
request.recognitionLanguages = ["en-US"]
request.minimumTextHeight = 0.009
let frame = URL(fileURLWithPath: CommandLine.arguments[1])
let handler = VNImageRequestHandler(url: frame, options: [:])
do {
    try handler.perform([request])
    var clocks = Set<String>()
    let format = try NSRegularExpression(
        pattern: #"(?<!\d)(?:\d{4}[-/]\d\d[-/]\d\d[ T])?(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d(?!\d)"#)
    for row in request.results ?? [] {
        guard let best = row.topCandidates(1).first, best.confidence >= 0.7 else { continue }
        let text = best.string
        for hit in format.matches(in: text, range: NSRange(text.startIndex..., in:text)) {
            guard let range = Range(hit.range, in:text) else { continue }
            clocks.insert(String(text[range]).replacingOccurrences(of:"/",with:"-"))
        }
    }
    if clocks.count == 1, let clock = clocks.first { print(clock) }
} catch { exit(1) }
