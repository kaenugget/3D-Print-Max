// Fill only the focused Go to Folder text field. Never confirm a dialog.
import AppKit
import ApplicationServices

func stop(_ reason: String) -> Never {
    FileHandle.standardError.write(Data((reason + "\n").utf8))
    exit(1)
}

func attribute(_ item: AXUIElement, _ key: String) -> CFTypeRef? {
    var value: CFTypeRef?
    guard AXUIElementCopyAttributeValue(item, key as CFString, &value) == .success else { return nil }
    return value
}

guard CommandLine.arguments.count == 2 else { stop("Supply one absolute file path.") }
let path = CommandLine.arguments[1]
guard path.hasPrefix("/"), !path.contains("\n"), FileManager.default.isReadableFile(atPath: path)
    else { stop("Choose a readable existing file.") }
guard let app = NSWorkspace.shared.frontmostApplication,
      app.bundleIdentifier == "com.bambulab.bambu-studio",
      AXIsProcessTrusted() else { stop("Studio must be frontmost with Accessibility available.") }
let studio = AXUIElementCreateApplication(app.processIdentifier)
guard let item = attribute(studio, kAXFocusedUIElementAttribute),
      CFGetTypeID(item) == AXUIElementGetTypeID() else { stop("No focused field.") }
let field = item as! AXUIElement
guard attribute(field, kAXRoleAttribute) as? String == kAXTextFieldRole,
      attribute(field, kAXSubroleAttribute) as? String != kAXSecureTextFieldSubrole
    else { stop("Focus the Go to Folder text field first.") }
var current = field
var sheet = false
for _ in 0..<12 {
    if attribute(current, kAXRoleAttribute) as? String == kAXSheetRole {
        sheet = true
        break
    }
    guard let parent = attribute(current, kAXParentAttribute),
          CFGetTypeID(parent) == AXUIElementGetTypeID() else { break }
    current = parent as! AXUIElement
}
guard sheet, NSWorkspace.shared.frontmostApplication?.processIdentifier == app.processIdentifier,
      attribute(field, kAXFocusedAttribute) as? Bool == true else { stop("Expected a focused sheet field.") }
guard AXUIElementSetAttributeValue(field, kAXValueAttribute as CFString, path as CFString) == .success,
      attribute(field, kAXValueAttribute) as? String == path else { stop("Path could not be verified.") }
print("Path set and read back. Check the selection before opening.")
