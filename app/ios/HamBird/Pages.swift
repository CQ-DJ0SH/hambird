import SwiftUI

/// A block of the settings and the info page.
struct Block<Content: View>: View {
    var title: String? = nil
    @ViewBuilder let content: Content

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            if let title { Text(title).font(.system(size: 17, weight: .semibold)) }
            content
        }
        .padding(16)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Theme.card, in: RoundedRectangle(cornerRadius: 12))
    }
}

private struct Note: View {
    let text: String

    var body: some View { Text(text).font(.system(size: 13)).foregroundStyle(Theme.muted) }
}

private func openSettings() {
    if let url = URL(string: UIApplication.openSettingsURLString) { UIApplication.shared.open(url) }
}

struct SettingsView: View {
    @EnvironmentObject private var link: HubLink
    @State private var callSign = ""
    @State private var server = Store().server.replacingOccurrences(of: "https://", with: "")
    @State private var notify = Store().notify
    @State private var push = Store().push
    @State private var allowed = true
    @State private var busy = false
    @State private var error: RegisterError?

    var body: some View {
        let call = normaliseCallSign(callSign)
        let address = normaliseServer(server)
        ScrollView {
            VStack(spacing: 14) {
                // the call sign block: the call sign, and the button that registers or unregisters it
                Block {
                    if link.registered {
                        Note(text: L("registered_as"))
                        Text(shownCall(link.callSign)).font(.system(size: 26, weight: .bold, design: .monospaced)).foregroundStyle(Theme.accent)
                        if !link.name.isEmpty { Text(link.name).font(.system(size: 16, weight: .semibold)) }
                        Note(text: L("registered_note", Store().server.components(separatedBy: "://").last ?? ""))
                        Button { link.unregister() } label: { Text(L("unregister")).frame(maxWidth: .infinity) }
                            .buttonStyle(.bordered).buttonBorderShape(.capsule).tint(Theme.muted)
                    } else {
                        TextField(L("callsign"), text: $callSign)
                            .textInputAutocapitalization(.characters).autocorrectionDisabled()
                            .textFieldStyle(.roundedBorder).font(.system(size: 18, design: .monospaced))
                            .onChange(of: callSign) { _, new in callSign = String(new.uppercased().prefix(9)); error = nil }
                        if !callSign.isEmpty && call == nil { Text(L("invalid_callsign")).font(.system(size: 13)).foregroundStyle(.red) }
                        TextField(L("server"), text: $server)
                            .textInputAutocapitalization(.never).autocorrectionDisabled().keyboardType(.URL)
                            .textFieldStyle(.roundedBorder)
                            .onChange(of: server) { _, _ in error = nil }
                        if let error { Text(L(message(error))).font(.system(size: 14)).foregroundStyle(.red) }
                        Button {
                            guard let call, let address else { return }
                            busy = true; error = nil
                            link.register(server: address, callSign: call) { failed in
                                busy = false; error = failed
                                if failed == nil { callSign = ""; Notifier.shared.ask { allowed = $0; link.syncPush() } }
                            }
                        } label: { Text(L(busy ? "registering" : "register")).frame(maxWidth: .infinity) }
                            .buttonStyle(.borderedProminent).buttonBorderShape(.capsule)
                            .disabled(call == nil || address == nil || busy)
                    }
                }
                Block(title: L("notify_title")) {
                    Toggle(L("notify"), isOn: $notify)
                        .onChange(of: notify) { _, on in
                            Store().notify = on
                            if on { Notifier.shared.ask { allowed = $0; link.syncPush() } } else { link.syncPush() }
                        }
                    if notify && !allowed {
                        Text(L("notify_denied")).font(.system(size: 13)).foregroundStyle(Theme.accent)
                        Button(L("open_settings"), action: openSettings).buttonStyle(.bordered).buttonBorderShape(.capsule)
                    }
                    Toggle(L("push"), isOn: $push)
                        .disabled(!notify)
                        .onChange(of: push) { _, on in Store().push = on; link.syncPush() }
                    if notify && push, link.registered, let note = link.pushNote, note != "push_active" {
                        // asked for, but not possible right now: say so instead of promising it
                        Text(L(note)).font(.system(size: 13)).foregroundStyle(Theme.accent)
                    } else {
                        Note(text: L(notify && push ? "push_note" : "background_note"))
                    }
                }
                Block(title: L("language")) {
                    Note(text: L("language_note"))
                    Button(L("open_settings"), action: openSettings).buttonStyle(.bordered).buttonBorderShape(.capsule).tint(Theme.muted)
                }
                Note(text: L("settings_note")).frame(maxWidth: .infinity, alignment: .leading)
            }
            .padding(16)
        }
        .background(Theme.background)
        .onAppear { Notifier.shared.allowed { allowed = $0 } }
    }

    private func message(_ e: RegisterError) -> String {
        switch e {
        case .invalid: "invalid_callsign"
        case .notListed: "error_not_listed"
        case .limit: "error_limit"
        case .tooMany: "error_too_many"
        case .outdated: "error_outdated"
        case .network: "error_network"
        }
    }
}

struct InfoView: View {
    private let version = Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? ""

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 14) {
                HStack(spacing: 14) {
                    Image("Logo").resizable().frame(width: 76, height: 76).clipShape(RoundedRectangle(cornerRadius: 17))
                    VStack(alignment: .leading, spacing: 3) {
                        Text("HamBird").font(.system(size: 24, weight: .bold))
                        Text(L("info_version", version)).foregroundStyle(Theme.muted)
                        Text(L("info_author")).foregroundStyle(Theme.muted)
                    }
                }
                Text(L("info_about")).font(.system(size: 14))
                // right below: what the recognition needs to hear
                HStack(alignment: .top, spacing: 0) {
                    Image(systemName: "mic.fill").font(.system(size: 18)).foregroundStyle(Theme.accent)
                        .padding(.leading, 12).padding(.top, 13).accessibilityHidden(true)
                    VStack(alignment: .leading, spacing: 4) {
                        Text(L("info_nato_title")).font(.system(size: 17, weight: .semibold))
                        Text(L("info_nato_text")).font(.system(size: 14))
                    }
                    .padding(.horizontal, 12).padding(.vertical, 12)
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .background(Theme.accent.opacity(0.16))
                .clipShape(RoundedRectangle(cornerRadius: 12))
                Block(title: L("info_privacy_title")) { Text(L("info_privacy_text")).font(.system(size: 14)).foregroundStyle(Theme.muted) }
                Block(title: L("info_register_title")) { Text(L("info_register_text")).font(.system(size: 14)).foregroundStyle(Theme.muted) }
                Block(title: L("info_source")) {
                    Link("hambird.de", destination: URL(string: "https://hambird.de")!)
                    Link("github.com/CQ-DJ0SH/hambird", destination: URL(string: "https://github.com/CQ-DJ0SH/hambird")!)
                }
            }
            .padding(16)
        }
        .background(Theme.background)
    }
}
