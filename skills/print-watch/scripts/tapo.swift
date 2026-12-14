// macOS 14+. Select one region of a camera window. No display capture or camera controls.
import AppKit
import ScreenCaptureKit

let studio = CommandLine.arguments.dropFirst().first == "--studio"
let cameraID = studio ? "com.bambulab.bambu-studio" : "com.tplink.tapo"
let cameraName = studio ? "Bambu Studio" : "Tapo"

func stop(_ message: String) -> Never {
    FileHandle.standardError.write(Data(("PrintMax: " + message + "\n").utf8))
    exit(1)
}

struct Binding: Codable {
    let pid: pid_t
    let id: CGWindowID
    let launch: UInt64
    let width: Int
    let height: Int
    var crop: [Int] = []
    var signature: [Int] = []
}

func emit<T: Encodable>(_ value: T) throws -> Never {
    FileHandle.standardOutput.write(try JSONEncoder().encode(value))
    exit(0)
}

func launchTime(_ pid: pid_t) -> UInt64? {
    // launchDate can be nil for a wrapped or directly launched app.
    var info = proc_bsdinfo()
    let size = Int32(MemoryLayout<proc_bsdinfo>.stride)
    guard proc_pidinfo(pid, PROC_PIDTBSDINFO, 0, &info, size) == size else { return nil }
    return info.pbi_start_tvsec * 1_000_000 + info.pbi_start_tvusec
}

func matches(_ window: SCWindow, _ binding: Binding) -> Bool {
    guard let app = window.owningApplication,
          app.bundleIdentifier.lowercased() == cameraID,
          app.processID == binding.pid, window.windowID == binding.id,
          let process = NSRunningApplication(processIdentifier: app.processID),
          !process.isHidden, launchTime(app.processID) == binding.launch,
          window.isOnScreen, window.windowLayer == 0 else { return false }
    return Int(window.frame.width) == binding.width && Int(window.frame.height) == binding.height
}

func windows() async throws -> [SCWindow] {
    let apps = NSWorkspace.shared.runningApplications.filter { $0.bundleIdentifier?.lowercased() == cameraID }
    // Wrapped iOS apps can share their bundle ID with a launcher. Pin the live process.
    let wrapped = apps.filter { app in
        [app.bundleURL, app.executableURL?.deletingLastPathComponent()].contains {
            $0?.standardizedFileURL.path.hasSuffix("/Wrapper/Tapo.app") == true
        }
    }
    let candidates = studio || wrapped.isEmpty ? apps : wrapped
    guard !candidates.isEmpty else {
        stop("Open \(cameraName) Live View on this Mac first.")
    }
    guard candidates.count == 1, let selected = candidates.first else {
        stop("Multiple \(cameraName) processes. Keep a single Live View open.")
    }
    guard CGPreflightScreenCaptureAccess() else {
        stop("Screen Recording permission is missing for the app running Print Max. Check macOS Privacy & Security.")
    }
    let content = try await SCShareableContent.excludingDesktopWindows(true, onScreenWindowsOnly: true)
    return content.windows.filter {
        $0.owningApplication?.processID == selected.processIdentifier &&
        $0.owningApplication?.bundleIdentifier.lowercased() == cameraID && $0.isOnScreen &&
        $0.windowLayer == 0 && $0.frame.width >= 160 && $0.frame.height >= 100
    }
}

func validatedRect(_ b: Binding) -> CGRect {
    let c = b.crop
    guard c.count == 4, c.allSatisfy({ $0 >= 0 && $0 < 65536 }),
          c[2] >= 96, c[3] >= 64, c[0] + c[2] <= b.width, c[1] + c[3] <= b.height,
          Double(c[2]*c[3]) < Double(b.width*b.height)*0.96 else {
        stop("Drag inside the video only. The selection must be at least 96 × 64 points and exclude the window controls.")
    }
    return CGRect(x: c[0], y: c[1], width: c[2], height: c[3])
}

// A coarse scene check helps reject navigation away from Live View or a locked player.
// It cannot authenticate a camera or distinguish every in-app overlay.
func signature(_ image: CGImage) -> [Int] {
    let w = 16, h = 10
    guard let context = CGContext(data: nil, width: w, height: h, bitsPerComponent: 8,
                                  bytesPerRow: w, space: CGColorSpaceCreateDeviceGray(), bitmapInfo: 0)
        else { stop("Cannot check the camera area.") }
    context.interpolationQuality = .high
    context.draw(image, in: CGRect(x: 0,y: 0,width: w,height: h))
    let pixels = context.data!.assumingMemoryBound(to: UInt8.self)
    let values = (0..<(w*h)).map { Int(pixels[$0]) }
    guard values.max()! - values.min()! >= 12 && values.filter({$0 > 10}).count >= 12 else {
        stop("Image is blank or too dark. Check \(cameraName) Live View.")
    }
    return values
}

func capture(_ window: SCWindow, _ binding: Binding) async throws -> (CGImage,[Int]) {
    let rect = validatedRect(binding)
    let filter = SCContentFilter(desktopIndependentWindow: window)
    let config = SCStreamConfiguration()
    config.showsCursor = false
    config.ignoreShadowsSingleWindow = true
    if #available(macOS 14.2, *) { config.includeChildWindows = false }
    config.sourceRect = rect
    let scale = min(CGFloat(filter.pointPixelScale), 1920 / rect.width, 1080 / rect.height)
    config.width = Int(rect.width * scale)
    config.height = Int(rect.height * scale)
    let image = try await SCScreenshotManager.captureImage(contentFilter: filter, configuration: config)
    guard image.width == config.width, image.height == config.height,
          try await windows().contains(where: {matches($0, binding)}) else {
        stop("Window changed while capturing. Check Live View and reselect.")
    }
    let values = signature(image)
    if !binding.signature.isEmpty {
        guard binding.signature.count == values.count,
              zip(values,binding.signature).reduce(0,{ $0 + abs($1.0 - $1.1) }) < values.count*48 else {
            stop("Scene changed substantially. Check for another page, camera or lighting change.")
        }
    }
    return (image,values)
}

@MainActor
final class Selection: NSView {
    var origin: NSPoint?
    var selected = CGRect.zero
    var done: (([Int])->Void)?
    override var isFlipped: Bool { true }
    override var acceptsFirstResponder: Bool { true }
    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }
    override func resetCursorRects() { addCursorRect(bounds,cursor:.crosshair) }
    override func keyDown(with event:NSEvent) {
        if event.keyCode == 53 { stop("Selection cancelled.") }
    }
    override func mouseDown(with event:NSEvent) {
        origin = convert(event.locationInWindow,from:nil)
    }
    override func mouseDragged(with event:NSEvent) {
        guard let start = origin else { return }
        let point = convert(event.locationInWindow,from:nil)
        selected = CGRect(x:min(point.x,start.x),y:min(point.y,start.y),
                          width:abs(point.x-start.x),height:abs(point.y-start.y)).intersection(bounds).integral
        needsDisplay = true
    }
    override func mouseUp(with event:NSEvent) {
        mouseDragged(with:event)
        guard !selected.isEmpty else { return }
        done?([selected.minX, selected.minY, selected.width, selected.height].map{Int($0)})
    }
    override func draw(_ dirtyRect: NSRect) {
        NSColor.black.withAlphaComponent(0.47).setFill()
        bounds.fill()
        if !selected.isEmpty {
            NSColor.clear.setFill()
            selected.fill(using:.copy)
            NSColor.systemMint.setStroke()
            let outline = NSBezierPath(rect:selected.insetBy(dx:1,dy:1))
            outline.lineWidth = 2
            outline.stroke()
        }
        let text = "Drag around the printer video   ·   Esc to cancel" as NSString
        let style: [NSAttributedString.Key:Any] = [.font:NSFont.systemFont(ofSize: bounds.width < 335 ? 10 : 13,weight:.semibold),.foregroundColor:NSColor.white]
        let size = text.size(withAttributes:style)
        let box = NSRect(x:(bounds.width-size.width)/2,y:22,width:size.width,height:size.height)
        NSColor(white:0.09,alpha:0.94).setFill()
        NSBezierPath(roundedRect:box.insetBy(dx:-11,dy:-7),xRadius:8,yRadius:8).fill()
        text.draw(in:box,withAttributes:style)
    }
}
final class Panel: NSPanel {
    override var canBecomeKey: Bool { true }
}

@MainActor
func pick(_ frame: CGRect, app:NSRunningApplication) async -> [Int] {
    guard let screen = NSScreen.screens.first, frame.width >= 260 else { stop("Enlarge \(cameraName) Live View first.") }
    app.activate(options:[])
    let box = CGRect(x:frame.minX,y:screen.frame.maxY-frame.maxY,width:frame.width,height:frame.height)
    let panel = Panel(contentRect:box, styleMask:[.borderless],backing:.buffered,defer:false)
    panel.isOpaque = false
    panel.backgroundColor = .clear
    panel.level = .floating
    panel.hidesOnDeactivate = false
    panel.hasShadow = false
    let view = Selection(frame:CGRect(origin:.zero,size:box.size))
    panel.contentView = view
    defer { panel.orderOut(nil) }
    return await withCheckedContinuation { continuation in
        view.done = { result in
            view.done = nil
            continuation.resume(returning:result)
        }
        NSApp.activate(ignoringOtherApps:true)
        panel.makeKeyAndOrderFront(nil)
        panel.makeFirstResponder(view)
    }
}

@MainActor
func run() async throws {
    let args = Array(CommandLine.arguments.dropFirst(studio ? 2 : 1))
    let available = try await windows()
    if args.first == "photo", args.count == 2 {
        guard !studio || available.count == 1 else { stop("Keep only the Bambu Studio Device window visible.") }
        let b = try JSONDecoder().decode(Binding.self,from:Data(args[1].utf8))
        guard let window = available.first(where:{ matches($0,b) }) else {
            stop("\(cameraName) window hidden, closed, resized or replaced. Return to the same Live View or reselect.")
        }
        let (image,_) = try await capture(window,b)
        let bitmap = NSBitmapImageRep(cgImage:image)
        guard let jpg = bitmap.representation(using:.jpeg,properties:[.compressionFactor:0.92])
            else { stop("Cannot encode camera image.") }
        FileHandle.standardOutput.write(jpg)
        exit(0)
    }
    guard available.count == 1, let window = available.first, let owner = window.owningApplication,
          let app = NSRunningApplication(processIdentifier:owner.processID), let launch = launchTime(owner.processID) else {
        stop("Keep one \(cameraName) window visible with the printer Live View open.")
    }
    var binding = Binding(pid:owner.processID,id:window.windowID,launch:launch,
                          width:Int(window.frame.width),height:Int(window.frame.height))
    if args.first == "status" { try emit(["width":binding.width,"height":binding.height]) }
    guard args.first == "bind" else { stop("Unknown capture action.") }
    if args.count == 2 {
        binding.crop = try JSONDecoder().decode([Int].self,from:Data(args[1].utf8))
    } else {
        binding.crop = await pick(window.frame,app:app)
    }
    guard let current = try await windows().first(where:{ matches($0,binding) }), current.frame == window.frame else {
        stop("\(cameraName) moved during selection. Try again.")
    }
    binding.signature = try await capture(current,binding).1
    try emit(binding)
}

if #available(macOS 14.0, *) {
    let app = NSApplication.shared
    app.setActivationPolicy(.accessory)
    Task { @MainActor in
        do { try await run() } catch { stop("Unable to capture \(cameraName). Check Live View and Screen Recording access.") }
    }
    app.run()
} else { stop("\(cameraName) window capture requires macOS 14 or newer.") }
