// Native vector source for the app icon. No external packages required.
// Usage: swift assets/render_icon.swift assets/window-position-manager.png
import AppKit

func color(_ hex: UInt32, _ alpha: CGFloat = 1) -> NSColor {
    NSColor(srgbRed: CGFloat((hex >> 16) & 255) / 255,
            green: CGFloat((hex >> 8) & 255) / 255,
            blue: CGFloat(hex & 255) / 255, alpha: alpha)
}
func rounded(_ rect: NSRect, _ radius: CGFloat) -> NSBezierPath {
    NSBezierPath(roundedRect: rect, xRadius: radius, yRadius: radius)
}
func gradient(_ path: NSBezierPath, _ first: UInt32, _ second: UInt32, _ angle: CGFloat) {
    NSGradient(starting: color(first), ending: color(second))!.draw(in: path, angle: angle)
}
func line(_ points: [NSPoint], _ ink: NSColor, _ width: CGFloat) {
    let path = NSBezierPath()
    path.move(to: points[0])
    for point in points.dropFirst() { path.line(to: point) }
    path.lineWidth = width
    path.lineCapStyle = .round
    path.lineJoinStyle = .round
    ink.setStroke()
    path.stroke()
}

let pixels = 1024
let bitmap = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: pixels, pixelsHigh: pixels,
    bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
    colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
NSGraphicsContext.saveGraphicsState()
NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: bitmap)
NSGraphicsContext.current!.imageInterpolation = .high

// macOS-style inset tile, transparent beyond its rounded outline.
let tile = rounded(NSRect(x: 64, y: 64, width: 896, height: 896), 192)
gradient(tile, 0x143C82, 0x428BE8, 65)
NSGraphicsContext.saveGraphicsState()
tile.addClip()
let glow = NSBezierPath(ovalIn: NSRect(x: -100, y: 520, width: 1000, height: 720))
color(0x8CEFFF, 0.10).setFill(); glow.fill()
NSGraphicsContext.restoreGraphicsState()

// Rear screen, with a simple pane that remains legible at Finder sizes.
NSGraphicsContext.saveGraphicsState()
let rearShadow = NSShadow()
rearShadow.shadowColor = color(0x092044, 0.28)
rearShadow.shadowBlurRadius = 26
rearShadow.shadowOffset = NSSize(width: 0, height: -14)
rearShadow.set()
gradient(rounded(NSRect(x: 170, y: 418, width: 485, height: 340), 36), 0xB9DCFF, 0xF4FAFF, 90)
NSGraphicsContext.restoreGraphicsState()
gradient(rounded(NSRect(x: 192, y: 456, width: 441, height: 280), 18), 0x124A96, 0x3178CB, 75)
color(0xC9EAFF, 0.65).setFill()
rounded(NSRect(x: 220, y: 494, width: 163, height: 200), 12).fill()
color(0xC9EAFF, 0.27).setFill()
rounded(NSRect(x: 401, y: 494, width: 202, height: 200), 12).fill()

// Front screen: bright frame, dark workspace, and an outlined application window.
NSGraphicsContext.saveGraphicsState()
let frontShadow = NSShadow()
frontShadow.shadowColor = color(0x08244A, 0.4)
frontShadow.shadowBlurRadius = 35
frontShadow.shadowOffset = NSSize(width: 0, height: -18)
frontShadow.set()
gradient(rounded(NSRect(x: 342, y: 280, width: 510, height: 356), 36), 0xC8E1F7, 0xFFFFFF, 90)
NSGraphicsContext.restoreGraphicsState()
gradient(rounded(NSRect(x: 364, y: 318, width: 466, height: 296), 18), 0x0D2D61, 0x17509A, 90)
color(0x8DC0ED).setFill()
rounded(NSRect(x: 563, y: 228, width: 68, height: 52), 9).fill()
gradient(rounded(NSRect(x: 490, y: 207, width: 214, height: 24), 12), 0xA0C7EB, 0xE3F1FF, 90)

let window = rounded(NSRect(x: 426, y: 366, width: 342, height: 204), 17)
color(0x76C8FA, 0.17).setFill(); window.fill()
color(0xB0DEFF, 0.88).setStroke(); window.lineWidth = 7; window.stroke()
line([NSPoint(x: 431, y: 534), NSPoint(x: 763, y: 534)], color(0xB0DEFF, 0.75), 6)
for x in [451, 470, 489] {
    color(0xB0DEFF).setFill()
    NSBezierPath(ovalIn: NSRect(x: x, y: 548, width: 7, height: 7)).fill()
}

// Restore mark: a generous mint arc with an unambiguous arrowhead.
let restore = NSBezierPath()
restore.appendArc(withCenter: NSPoint(x: 596, y: 444), radius: 58,
                  startAngle: 42, endAngle: 315, clockwise: false)
restore.lineWidth = 22
restore.lineCapStyle = .round
color(0x63F0C5).setStroke(); restore.stroke()
let arrow = NSBezierPath()
arrow.move(to: NSPoint(x: 664, y: 465))
arrow.line(to: NSPoint(x: 637, y: 511))
arrow.line(to: NSPoint(x: 611, y: 466))
arrow.close()
color(0x63F0C5).setFill(); arrow.fill()

NSGraphicsContext.restoreGraphicsState()
let output = CommandLine.arguments.count > 1 ? CommandLine.arguments[1] : "assets/window-position-manager.png"
try bitmap.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: output))
print(output)
