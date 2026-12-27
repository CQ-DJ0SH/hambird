import SwiftUI

/// Receives from iOS the address Apple issued for this iPhone.
final class AppDelegate: NSObject, UIApplicationDelegate {
    func application(_ application: UIApplication, didRegisterForRemoteNotificationsWithDeviceToken token: Data) {
        HubLink.shared.pushAddress(token.map { String(format: "%02x", $0) }.joined())
    }

    func application(_ application: UIApplication, didFailToRegisterForRemoteNotificationsWithError error: Error) {
        HubLink.shared.pushFailed()
    }
}

@main
struct HamBirdApp: App {
    @UIApplicationDelegateAdaptor(AppDelegate.self) private var delegate
    @StateObject private var link = HubLink.shared
    @Environment(\.scenePhase) private var phase

    init() { Notifier.shared.setUp() }

    var body: some Scene {
        WindowGroup {
            ContentView()
                .environmentObject(link)
                .tint(Theme.accent)
                .preferredColorScheme(.dark)       // always dark, whatever the iPhone is set to; Info.plist says the same for the launch
        }
        // iOS suspends the app in the background and the connection ends: open it again in front
        .onChange(of: phase) { _, now in
            if now == .active {
                link.start()
                link.syncPush()
                Notifier.shared.clear()      // opened: what a notification announced is in the list now
            } else if now == .background {
                link.stop()
            }
        }
    }
}

enum Theme {
    static let header = Color(red: 0x23 / 255, green: 0x28 / 255, blue: 0x2E / 255)
    static let accent = Color(red: 0xE8 / 255, green: 0x82 / 255, blue: 0x1E / 255)
    static let green = Color(red: 0x5F / 255, green: 0xE0 / 255, blue: 0x9B / 255)
    static let orange = Color(red: 0xFF / 255, green: 0xB3 / 255, blue: 0x47 / 255)
    static let red = Color(red: 0xFF / 255, green: 0x7B / 255, blue: 0x86 / 255)
    static let grey = Color(red: 0x9A / 255, green: 0xA7 / 255, blue: 0xB8 / 255)
    static let lineGreen = Color(red: 0x2F / 255, green: 0xBF / 255, blue: 0x6E / 255)
    static let lineOrange = Color(red: 0xF0 / 255, green: 0xA0 / 255, blue: 0x30 / 255)
    static let lineRed = Color(red: 0xE5 / 255, green: 0x48 / 255, blue: 0x4D / 255)
    static let lineGrey = Color(red: 0x6B / 255, green: 0x74 / 255, blue: 0x80 / 255)
    static let background = dynamic(light: 0xE9EAE6, dark: 0x121416)
    static let card = dynamic(light: 0xFBFBF9, dark: 0x1B1E21)
    static let muted = dynamic(light: 0x6D7680, dark: 0x8E969E)

    private static func dynamic(light: Int, dark: Int) -> Color {
        func colour(_ hex: Int) -> UIColor {
            UIColor(red: CGFloat(hex >> 16 & 0xFF) / 255, green: CGFloat(hex >> 8 & 0xFF) / 255, blue: CGFloat(hex & 0xFF) / 255, alpha: 1)
        }
        return Color(UIColor { $0.userInterfaceStyle == .dark ? colour(dark) : colour(light) })
    }
}

struct ContentView: View {
    @EnvironmentObject private var link: HubLink
    @State private var tab = 0
    @State private var typing = false

    var body: some View {
        VStack(spacing: 0) {
            TopBar()
            // The pages and a tab bar of our own that floats above them like the system's: the lists run on
            // under it. The system bar marks the chosen tab with a large glass capsule and swells under the
            // finger; here the chosen tab only changes its colour.
            Group {
                switch tab {
                case 0: CallsView()
                case 1: HeardView()
                case 2: StationsView()
                case 3: SettingsView()
                default: InfoView()
                }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            // while the keyboard is open the page gets the room
            .safeAreaInset(edge: .bottom, spacing: 0) { if !typing { TabBar(tab: $tab) } }
        }
        .background(Theme.background)
        .onAppear { if !link.registered { tab = 3 } }
        .onReceive(NotificationCenter.default.publisher(for: UIResponder.keyboardWillShowNotification)) { _ in typing = true }
        .onReceive(NotificationCenter.default.publisher(for: UIResponder.keyboardWillHideNotification)) { _ in typing = false }
    }
}

/// The five tabs at the foot, in a rounded field that floats above the page: icon and title, the chosen
/// one in the orange of the pager.
private struct TabBar: View {
    @Binding var tab: Int
    private let tabs = [("tab_calls", "bell.fill"), ("tab_heard", "list.bullet"), ("tab_stations", "person.fill"),
                        ("tab_settings", "gearshape.fill"), ("tab_info", "info.circle.fill")]

    var body: some View {
        HStack(spacing: 0) {
            ForEach(Array(tabs.enumerated()), id: \.offset) { i, item in
                Button { tab = i } label: {
                    VStack(spacing: 4) {
                        Image(systemName: item.1).font(.system(size: 20)).frame(height: 24)
                        Text(L(item.0)).font(.system(size: 11)).lineLimit(1).minimumScaleFactor(0.8)
                    }
                    .foregroundStyle(tab == i ? Theme.accent : Theme.muted)
                    .frame(maxWidth: .infinity).padding(.vertical, 8)
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .accessibilityAddTraits(tab == i ? [.isSelected] : [])
            }
        }
        .padding(.horizontal, 8)
        .modifier(Floating())
        .padding(.horizontal, 16).padding(.top, 6)
    }
}

/// The field of the floating tab bar: the glass of the system where it has it, else its blurred material.
private struct Floating: ViewModifier {
    func body(content: Content) -> some View {
        if #available(iOS 26.0, *) {
            content.glassEffect(.regular, in: Capsule())
        } else {
            content.background(.regularMaterial, in: Capsule())
                .overlay(Capsule().stroke(Theme.muted.opacity(0.25), lineWidth: 0.5))
                .shadow(color: .black.opacity(0.18), radius: 12, y: 4)
        }
    }
}

/// The own call sign with the first name, what HamBird does on the repeater, and the link as a line below.
struct TopBar: View {
    @EnvironmentObject private var link: HubLink

    var body: some View {
        let (line, label): (Color, String) = switch link.state {
        case .connected: (Theme.lineGreen, "state_connected")
        case .connecting: (Theme.lineOrange, "state_connecting")
        case .offline: (Theme.lineRed, "state_offline")
        case .idle: (Theme.lineGrey, "state_idle")
        }
        VStack(alignment: .leading, spacing: 8) {
            HStack(alignment: .lastTextBaseline, spacing: 10) {
                if link.registered {
                    // the own call sign is the title: this phone is the pager of that call sign
                    Text(shownCall(link.callSign)).font(.system(size: 26, weight: .bold, design: .monospaced)).foregroundStyle(Theme.accent)
                    Text(link.name).font(.system(size: 18, weight: .semibold)).foregroundStyle(.white).lineLimit(1)
                } else {
                    Text("HamBird").font(.system(size: 22, weight: .bold)).foregroundStyle(.white)
                }
            }
            let feed = link.feed
            let place = [shownCall(feed.repeater), feed.frequency.isEmpty ? "" : L("mhz", feed.frequency)].filter { !$0.isEmpty }.joined(separator: " · ")
            let (text, colour): (String, Color) =
                link.state != .connected ? (L("app_not_connected"), Theme.red)
                : feed.listening && !place.isEmpty ? (L("radio_listening_on", place), Theme.green)
                : feed.listening ? (L("radio_listening"), Theme.green)
                : (L("radio_offline"), Theme.orange)
            HStack(spacing: 8) {
                Image(systemName: "antenna.radiowaves.left.and.right").foregroundStyle(colour).accessibilityHidden(true)
                Text(text).font(.system(size: 14)).foregroundStyle(Color(white: 0.9)).lineLimit(1)
            }
        }
        .padding(.horizontal, 16).padding(.vertical, 12)
        .frame(maxWidth: .infinity, alignment: .leading)
        // the bird as a faint shape at the right edge, larger than the bar and cut off by it: a background only
        .background(alignment: .trailing) {
            Image("Bird").resizable().scaledToFit().frame(width: 150, height: 150).fixedSize()
                .foregroundStyle(Color.white.opacity(0.09)).offset(x: 14).accessibilityHidden(true)
        }
        .clipped()
        .background(Theme.header.ignoresSafeArea(edges: .top))
        // The link to the server as a line under the title: green connected, orange connecting, red no connection
        .overlay(alignment: .bottom) { line.frame(height: 3).accessibilityLabel(L(label)) }
    }
}
