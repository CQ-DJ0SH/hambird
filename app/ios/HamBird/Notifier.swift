import Foundation
import UserNotifications

/// Local notifications for calls. They are raised by the app itself while it runs: nothing is sent
/// through Apple's push service.
final class Notifier: NSObject, UNUserNotificationCenterDelegate {
    static let shared = Notifier()
    private let center = UNUserNotificationCenter.current()

    func setUp() { center.delegate = self }

    /// Asks once for the permission; done: whether notifications may be shown.
    func ask(done: @escaping (Bool) -> Void = { _ in }) {
        center.requestAuthorization(options: [.alert, .sound]) { ok, _ in DispatchQueue.main.async { done(ok) } }
    }

    func allowed(done: @escaping (Bool) -> Void) {
        center.getNotificationSettings { s in DispatchQueue.main.async { done(s.authorizationStatus != .denied) } }
    }

    func clear() { center.removeAllDeliveredNotifications() }

    func call(_ c: Call) {
        let who = c.sourceName.isEmpty ? shownCall(c.source) : "\(shownCall(c.source)) (\(c.sourceName))"
        let content = UNMutableNotificationContent()
        content.title = c.test ? L("test_title") : L("call_title", who)
        content.body = L(c.test ? "test_text" : "call_text", shownCall(c.target))
        content.sound = .default
        // One notification per caller: a repeated call replaces the earlier one
        center.add(UNNotificationRequest(identifier: c.source, content: content, trigger: nil))
    }

    /// A station on the watch list was heard. One notification per station; a later hearing replaces it.
    func heard(_ h: Heard, repeater: String) {
        let content = UNMutableNotificationContent()
        content.title = L("heard_title", h.name.isEmpty ? shownCall(h.call) : "\(shownCall(h.call)) (\(h.name))")
        content.body = repeater.isEmpty ? L("heard_text") : L("heard_text_on", shownCall(repeater))
        content.sound = .default
        center.add(UNNotificationRequest(identifier: "heard-" + h.call, content: content, trigger: nil))
    }

    /// Show the banner also while the app is in front: that is when calls arrive.
    func userNotificationCenter(_ center: UNUserNotificationCenter, willPresent notification: UNNotification,
                                withCompletionHandler done: @escaping (UNNotificationPresentationOptions) -> Void) {
        done([.banner, .list, .sound])
    }
}

/// A text of the app in the language of the phone; args fill its placeholders.
func L(_ key: String, _ args: CVarArg...) -> String {
    let format = NSLocalizedString(key, comment: "")
    return args.isEmpty ? format : String(format: format, arguments: args)
}
