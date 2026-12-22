// macOS 原生：PDFKit 抽文本层；扫描件/照片用 Vision OCR 兜底。
// 用法：swift pdf_text.swift <pdf或图片路径>   → stdout 输出全文（UTF-8）
// 不依赖任何第三方库 / 网络 / 账号。
import Foundation
import PDFKit
import Vision
import AppKit

func ocr(_ cg: CGImage) -> String {
    let req = VNRecognizeTextRequest()
    req.recognitionLevel = .accurate
    req.recognitionLanguages = ["it-IT", "en-US"]
    req.usesLanguageCorrection = true
    let handler = VNImageRequestHandler(cgImage: cg, options: [:])
    do {
        try handler.perform([req])
        return (req.results ?? []).compactMap { $0.topCandidates(1).first?.string }
            .joined(separator: "\n")
    } catch {
        return ""
    }
}

let args = CommandLine.arguments
guard args.count >= 2 else {
    FileHandle.standardError.write("usage: pdf_text.swift <pdf|image>\n".data(using: .utf8)!)
    exit(2)
}
let url = URL(fileURLWithPath: args[1])

if url.pathExtension.lowercased() != "pdf" {
    // 照片 / 截图：直接 OCR
    guard let img = NSImage(contentsOf: url),
          let cg = img.cgImage(forProposedRect: nil, context: nil, hints: nil) else {
        FileHandle.standardError.write("cannot open image\n".data(using: .utf8)!)
        exit(3)
    }
    print(ocr(cg))
    exit(0)
}

guard let doc = PDFDocument(url: url) else {
    FileHandle.standardError.write("cannot open PDF\n".data(using: .utf8)!)
    exit(3)
}

// 设计排版型 PDF（标题字距拉开、文字竖排）的文本层会被 PDFKit 抽成大量
// 单字母/双字母碎片行。这类文本虽然很长，却完全没法按标签解析，必须走 OCR。
// 判据：非空行 >= 60 且「长度 <= 3 的行」占比 >= 25% 即视为碎片。
// 正常文本层 / OCR 结果该占比约 0~5%，不会被误伤。
func isFragmented(_ s: String) -> Bool {
    let lines = s.split(whereSeparator: \.isNewline)
        .map { $0.trimmingCharacters(in: .whitespaces) }
        .filter { !$0.isEmpty }
    guard lines.count >= 60 else { return false }
    let short = lines.filter { $0.count <= 3 }.count
    return Double(short) / Double(lines.count) >= 0.25
}

func ocrAllPages(_ doc: PDFDocument) -> String {
    var parts: [String] = []
    for i in 0..<doc.pageCount {
        guard let page = doc.page(at: i) else { continue }
        let box = page.bounds(for: .mediaBox)
        let scale: CGFloat = 2.0
        let size = NSSize(width: box.width * scale, height: box.height * scale)
        let img = page.thumbnail(of: size, for: .mediaBox)
        guard let cg = img.cgImage(forProposedRect: nil, context: nil, hints: nil) else { continue }
        let part = ocr(cg)
        if !part.isEmpty { parts.append(part) }
    }
    return parts.joined(separator: "\n\n")
}

var text = doc.string ?? ""
let tooShort = text.trimmingCharacters(in: .whitespacesAndNewlines).count < 40
if tooShort || isFragmented(text) {
    text = ocrAllPages(doc)
}

print(text)
