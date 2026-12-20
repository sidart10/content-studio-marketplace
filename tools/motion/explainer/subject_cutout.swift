// Cut the people (foreground subjects) out of a photo with Apple Vision, on device; nothing is uploaded.
//
//     swift subject_cutout.swift <photo> <out-subject.png> [<out-mask.png>]
//
// Writes the subject on transparency at the photo's full size (so it stacks exactly over the original for 2.5D
// parallax) and, optionally, the soft mask. Needs macOS 14+ (VNGenerateForegroundInstanceMaskRequest).
import AppKit
import CoreImage
import Vision

let args = CommandLine.arguments
guard args.count >= 3 else { print("usage: subject_cutout.swift <photo> <out.png> [<mask.png>]"); exit(2) }
guard let src = CIImage(contentsOf: URL(fileURLWithPath: args[1]), options: [.applyOrientationProperty: true]) else {
    print("cannot read \(args[1])"); exit(1)
}
let handler = VNImageRequestHandler(ciImage: src)
let req = VNGenerateForegroundInstanceMaskRequest()
try handler.perform([req])
guard let obs = req.results?.first, !obs.allInstances.isEmpty else { print("no subject found"); exit(3) }
let maskBuf = try obs.generateScaledMaskForImage(forInstances: obs.allInstances, from: handler)
let mask = CIImage(cvPixelBuffer: maskBuf)
let cut = src.applyingFilter("CIBlendWithMask", parameters: [kCIInputBackgroundImageKey: CIImage.empty(), kCIInputMaskImageKey: mask])
let ctx = CIContext()
func save(_ img: CIImage, _ path: String) throws {
    try ctx.writePNGRepresentation(of: img, to: URL(fileURLWithPath: path), format: .RGBA8,
                                   colorSpace: CGColorSpace(name: CGColorSpace.sRGB)!)
}
try save(cut.cropped(to: src.extent), args[2])
if args.count >= 4 { try save(mask.cropped(to: src.extent), args[3]) }
print("ok \(obs.allInstances.count) subject(s) -> \(args[2])")
