// Runs locally: EXIF, size, text through Apple Vision. Arguments: input list, output file, OCR languages (comma separated).
import Foundation
import ImageIO
import Vision
let a = CommandLine.arguments
let paths = try JSONSerialization.jsonObject(with: Data(contentsOf: URL(fileURLWithPath: a[1]))) as! [String]
var out: [[String: Any]] = []
func now() -> Double { CFAbsoluteTimeGetCurrent() }
func thumb(_ s: CGImageSource, _ n: Int) -> CGImage? {
  CGImageSourceCreateThumbnailAtIndex(s, 0, [kCGImageSourceCreateThumbnailFromImageAlways: true,
    kCGImageSourceCreateThumbnailWithTransform: true, kCGImageSourceThumbnailMaxPixelSize: n] as CFDictionary)
}
for p in paths { autoreleasepool {
  var r: [String: Any] = ["path": p]
  let t0 = now()
  guard let s = CGImageSourceCreateWithURL(URL(fileURLWithPath: p) as CFURL, nil),
        let m = CGImageSourceCopyPropertiesAtIndex(s, 0, nil) as? [String: Any] else { r["error"] = "unreadable"; out.append(r); return }
  if let e = m["{Exif}"] as? [String: Any], let d = e["DateTimeOriginal"] as? String { r["taken"] = d }
  if let g = m["{GPS}"] as? [String: Any], let la = g["Latitude"] as? Double, let lo = g["Longitude"] as? Double {
    r["lat"] = (g["LatitudeRef"] as? String) == "S" ? -la : la; r["lon"] = (g["LongitudeRef"] as? String) == "W" ? -lo : lo }
  r["w"] = m["PixelWidth"]; r["h"] = m["PixelHeight"]
  let t1 = now(); r["t_exif"] = t1 - t0
  guard thumb(s, 720) != nil else { r["error"] = "decode"; out.append(r); return }
  let t2 = now(); r["t_resize"] = t2 - t1
  guard let big = thumb(s, 2400) else { r["error"] = "decode"; out.append(r); return }
  let q = VNRecognizeTextRequest(); q.recognitionLevel = .accurate; q.recognitionLanguages = a[3].split(separator: ",").map(String.init)
  q.usesLanguageCorrection = true
  do { try VNImageRequestHandler(cgImage: big).perform([q])
    let c = (q.results ?? []).compactMap { $0.topCandidates(1).first }.filter { $0.confidence >= 0.3 }
    r["ocr"] = c.map { $0.string }.joined(separator: "\n") } catch { r["error"] = "ocr" }
  r["t_ocr"] = now() - t2
  out.append(r)
}}
try JSONSerialization.data(withJSONObject: out).write(to: URL(fileURLWithPath: a[2]))
