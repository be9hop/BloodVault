// Render the existing vector mark on a dark macOS icon at each native scale.
import AppKit

let output = URL(fileURLWithPath: CommandLine.arguments[1])
let svg = try String(contentsOfFile: "docs/logo-dark.svg", encoding: .utf8)
    .replacingOccurrences(of: "=\"64\"", with: "=\"1024\"")
guard let mark = NSImage(data: Data(svg.utf8)) else { fatalError("Unreadable SVG logo") }
for size in [16, 32, 128, 256, 512] {
    for scale in [1, 2] {
        let pixels = size * scale
        let canvas = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: pixels,
            pixelsHigh: pixels, bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true,
            isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
        let side = CGFloat(pixels)
        NSGraphicsContext.saveGraphicsState()
        NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: canvas)!
        NSGraphicsContext.current?.imageInterpolation = .high
        let bounds = NSRect(x: 0, y: 0, width: side, height: side)
        let tile = bounds.insetBy(dx: side * 0.09, dy: side * 0.09)
        let radius = side * 0.185
        let path = NSBezierPath(roundedRect: tile, xRadius: radius, yRadius: radius)
        let top = NSColor(srgbRed: 0.19, green: 0.19, blue: 0.21, alpha: 1)
        let bottom = NSColor(srgbRed: 0.06, green: 0.06, blue: 0.075, alpha: 1)
        NSGradient(starting: bottom, ending: top)!.draw(in: path, angle: 90)
        mark.draw(in: bounds.insetBy(dx: side * 0.155, dy: side * 0.155))
        NSGraphicsContext.restoreGraphicsState()
        let suffix = scale == 2 ? "@2x" : ""
        let name = "icon_\(size)x\(size)\(suffix).png"
        try canvas.representation(using: .png, properties: [:])!.write(to: output.appendingPathComponent(name))
    }
}
