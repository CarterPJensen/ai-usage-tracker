// The Mac app: a window around the dashboard, which runs the tracker while the app is open.
import Cocoa
import WebKit

let dashboard = URL(string: "http://127.0.0.1:8765")!

final class App: NSObject, NSApplicationDelegate, WKNavigationDelegate {
    let web = WKWebView()
    let window = NSWindow(
        contentRect: NSRect(x: 0, y: 0, width: 1040, height: 760),
        styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
    var tracker: Process?

    func applicationDidFinishLaunching(_ note: Notification) {
        web.navigationDelegate = self
        window.title = "AI Usage Tracker"
        window.contentView = web
        window.contentMinSize = NSSize(width: 360, height: 400)
        window.isReleasedWhenClosed = false
        window.center()
        window.setFrameAutosaveName("main")
        window.makeKeyAndOrderFront(nil)
        startTracker()
        web.load(URLRequest(url: dashboard))
    }

    func startTracker() {
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/usr/bin/python3")
        // -B: writing .pyc files into the app would break its signature
        process.arguments = ["-B", Bundle.main.resourcePath! + "/app.py", "--app"]
        // The tracker stops when this pipe closes, so it can't outlive the app even after a crash
        process.standardInput = Pipe()
        process.terminationHandler = { ended in
            DispatchQueue.main.async {
                if ended.terminationStatus == 0 {
                    // Another copy already has the port. Use it, and take over if it stops.
                    DispatchQueue.main.asyncAfter(deadline: .now() + 10) { self.startTracker() }
                } else {
                    self.showFailure()
                }
            }
        }
        do {
            try process.run()
            tracker = process
        } catch {
            showFailure()
        }
    }

    func showFailure() {
        let alert = NSAlert()
        alert.messageText = "The tracker couldn't run"
        alert.informativeText = "It needs Python 3, which comes with Apple's Command Line Tools. "
            + "To install them, run xcode-select --install in Terminal, then open this app again."
        alert.addButton(withTitle: "Quit")
        alert.runModal()
        NSApp.terminate(nil)
    }

    // The page can be asked for before the tracker is ready
    func webView(_ web: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) { web.load(URLRequest(url: dashboard)) }
    }

    func webViewWebContentProcessDidTerminate(_ web: WKWebView) {
        web.load(URLRequest(url: dashboard))
    }

    // Closing the window keeps recording; clicking the Dock icon brings it back
    func applicationShouldHandleReopen(_ app: NSApplication, hasVisibleWindows: Bool) -> Bool {
        window.makeKeyAndOrderFront(nil)
        return true
    }
}

func menu(_ title: String, _ items: [(String, Selector, String)]) -> NSMenuItem {
    let item = NSMenuItem(), menu = NSMenu(title: title)
    for (name, action, key) in items { menu.addItem(withTitle: name, action: action, keyEquivalent: key) }
    item.submenu = menu
    return item
}

let app = NSApplication.shared
let delegate = App()
app.delegate = delegate
app.setActivationPolicy(.regular)
app.mainMenu = NSMenu()
app.mainMenu!.items = [
    menu("AI Usage Tracker", [
        ("Hide AI Usage Tracker", #selector(NSApplication.hide(_:)), "h"),
        ("Quit AI Usage Tracker", #selector(NSApplication.terminate(_:)), "q"),
    ]),
    menu("Edit", [
        ("Copy", #selector(NSText.copy(_:)), "c"),
        ("Select All", #selector(NSText.selectAll(_:)), "a"),
    ]),
    menu("Window", [
        ("Close", #selector(NSWindow.performClose(_:)), "w"),
        ("Minimize", #selector(NSWindow.performMiniaturize(_:)), "m"),
    ]),
]
app.run()
