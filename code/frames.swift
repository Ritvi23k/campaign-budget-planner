import Foundation
import AVFoundation
import ImageIO
import UniformTypeIdentifiers

// Arguments are master file, output directory and requested milliseconds.
let args = CommandLine.arguments
let generator = AVAssetImageGenerator(asset: AVURLAsset(url: URL(fileURLWithPath: args[1])))
generator.appliesPreferredTrackTransform = true
generator.maximumSize = CGSize(width: 768, height: 768)
generator.requestedTimeToleranceBefore = .zero
generator.requestedTimeToleranceAfter = .zero
for time in args.dropFirst(3) {
    var actual = CMTime.zero
    let frame = try generator.copyCGImage(at: CMTime(value: Int64(time)!, timescale: 1000), actualTime: &actual)
    let name = String(Int((actual.seconds * 1000).rounded())) + ".jpg"
    let url = URL(fileURLWithPath: args[2]).appendingPathComponent(name)
    let dest = CGImageDestinationCreateWithURL(url as CFURL, UTType.jpeg.identifier as CFString, 1, nil)!
    CGImageDestinationAddImage(dest, frame, nil)
    if !CGImageDestinationFinalize(dest) { exit(1) }
}
