import Foundation
import Vision

struct Line: Encodable {
    let text: String
    let yFromTop: Double
}

struct Frame: Encodable {
    let seconds: Double
    let lines: [Line]
}

let folder = URL(fileURLWithPath: CommandLine.arguments[1])
let files = try FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil)
    .filter { $0.pathExtension == "jpg" }
    .sorted { $0.lastPathComponent < $1.lastPathComponent }
let encoder = JSONEncoder()
for (index, file) in files.enumerated() {
    try autoreleasepool {
        let request = VNRecognizeTextRequest()
        request.recognitionLevel = .accurate
        request.recognitionLanguages = ["zh-Hans", "en-US"]
        request.usesLanguageCorrection = false
        try VNImageRequestHandler(url: file).perform([request])
        let lines = (request.results ?? []).compactMap { result -> Line? in
            guard let text = result.topCandidates(1).first?.string else { return nil }
            return Line(text: text, yFromTop: 1 - result.boundingBox.midY)
        }
        let frame = Frame(seconds: Double(index) / 2, lines: lines)
        print(String(decoding: try encoder.encode(frame), as: UTF8.self))
    }
}
