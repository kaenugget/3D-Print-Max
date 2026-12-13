// Local window for opt-in ScreenCaptureKit tests. No network, camera or user data.
import AppKit
final class Demo: NSView {
    override var isFlipped: Bool { true }
    var blank = false
    var away = false
    override func draw(_ dirtyRect: NSRect) {
        NSColor.systemPink.setFill()
        bounds.fill()
        let video = NSRect(x:100,y:100,width:480,height:270)
        if blank { NSColor.black.setFill(); video.fill(); return }
        if away { NSColor.white.setFill(); video.fill(); NSColor.gray.setFill(); NSRect(x:120,y:120,width:100,height:50).fill(); return }
        NSColor(calibratedRed:0.06,green:0.25,blue:0.27,alpha:1).setFill()
        video.fill()
        NSColor(calibratedRed:0.13,green:0.52,blue:0.56,alpha:1).setFill()
        NSRect(x:100,y:100,width:240,height:270).fill()
        NSColor.white.setFill()
        NSRect(x:140,y:128,width:60,height:25).fill()
        NSRect(x:150,y:191,width:370,height:6).fill()
        NSRect(x:210,y:168,width:48,height:52).fill()
        NSRect(x:276,y:232,width:130,height:66).fill()
        NSRect(x:167,y:298,width:345,height:12).fill()
    }
}
let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let window = NSWindow(contentRect:NSRect(x:100,y:120,width:680,height:465),styleMask:[.borderless],backing:.buffered,defer:false)
let demo = Demo(frame:NSRect(origin:.zero,size:window.frame.size))
window.contentView=demo
window.orderFrontRegardless()
let root = URL(fileURLWithPath: CommandLine.arguments[1])
Timer.scheduledTimer(withTimeInterval:0.1,repeats:true) { _ in
    guard let action = try? String(contentsOf:root.appendingPathComponent("action"),encoding:.utf8) else { return }
    if action == "resize" { window.setContentSize(NSSize(width:650,height:430)) }
    if action == "move" { window.setFrameOrigin(NSPoint(x:205,y:190)) }
    demo.blank = action == "blank"
    demo.away = action == "away"
    demo.needsDisplay=true
}
app.run()
