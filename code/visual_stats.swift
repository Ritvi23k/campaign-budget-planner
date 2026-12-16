import Foundation
import AVFoundation
import ImageIO
import UniformTypeIdentifiers

// One input asset per line. Produce a preview and pixel statistics without delivery data.
func pixels(_ image: CGImage) -> [Double] {
    var buffer = [UInt8](repeating: 0, count: 64*64)
    let ctx = CGContext(data: &buffer, width: 64, height: 64, bitsPerComponent: 8,
                        bytesPerRow: 64, space: CGColorSpaceCreateDeviceGray(), bitmapInfo: 0)!
    ctx.draw(image, in: CGRect(x: 0,y: 0,width: 64,height: 64))
    return buffer.map { Double($0)/255 }
}

func process(_ path: String, _ output: String) throws {
    let url = URL(fileURLWithPath: path)
    var images = [CGImage]()
    var times = [Double]()
    var duration = 0.0
    if url.pathExtension.lowercased() == "mp4" {
        let asset = AVURLAsset(url: url)
        duration = asset.duration.seconds
        let gen = AVAssetImageGenerator(asset: asset)
        gen.appliesPreferredTrackTransform = true
        gen.maximumSize = CGSize(width: 640,height: 640)
        gen.requestedTimeToleranceBefore = .zero
        gen.requestedTimeToleranceAfter = .zero
        for fraction in [0.0,0.1,0.25,0.5,0.75,0.94] {
            var actual = CMTime.zero
            images.append(try gen.copyCGImage(at: CMTime(seconds: fraction*duration,preferredTimescale: 600),actualTime: &actual))
            times.append(actual.seconds)
        }
    } else {
        let src = CGImageSourceCreateWithURL(url as CFURL,nil)!
        images.append(CGImageSourceCreateImageAtIndex(src,0,nil)!)
    }
    let sheet = CGContext(data:nil,width:768,height:512,bitsPerComponent:8,bytesPerRow:0,
        space:CGColorSpaceCreateDeviceRGB(),bitmapInfo:CGImageAlphaInfo.noneSkipLast.rawValue)!
    var prior = [Double]()
    var edges = 0.0, change = 0.0
    let cols = images.count == 1 ? 1 : 3
    for (i,image) in images.enumerated() {
        let w = 768/cols, h = images.count == 1 ? 512 : 256
        let scale = min(Double(w)/Double(image.width),Double(h)/Double(image.height))
        let width = scale*Double(image.width), height = scale*Double(image.height)
        sheet.draw(image,in:CGRect(x:Double(i%cols*w)+(Double(w)-width)/2,
            y:512-Double((i/cols+1)*h)+(Double(h)-height)/2,width:width,height:height))
        let p = pixels(image)
        for j in 0..<4096 {
            if j%64 != 0 { edges += abs(p[j]-p[j-1]) }
            if j>=64 { edges += abs(p[j]-p[j-64]) }
            if i>0 { change += abs(p[j]-prior[j]) }
        }
        prior = p
    }
    let dest = CGImageDestinationCreateWithURL(URL(fileURLWithPath: output) as CFURL, UTType.jpeg.identifier as CFString,1,nil)!
    CGImageDestinationAddImage(dest,sheet.makeImage()!,nil)
    if !CGImageDestinationFinalize(dest) { exit(1) }
    let stats:[String:Any] = ["seconds":duration,"times":times,"edges":edges/Double(8064*images.count),
                              "change":change/Double(4096*max(1,images.count-1))]
    print(String(data:try JSONSerialization.data(withJSONObject:stats),encoding:.utf8)!)
}
while let line = readLine() {
    let pair = try JSONDecoder().decode([String].self,from:Data(line.utf8))
    try autoreleasepool { try process(pair[0],pair[1]) }
}
