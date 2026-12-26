import SwiftUI

/// An empty list: the bird as a light grey shape in the background, the name and what is missing.
struct Empty: View {
    let text: String

    var body: some View {
        VStack(spacing: 6) {
            Image("Bird").resizable().scaledToFit().frame(width: 210).foregroundStyle(Theme.muted.opacity(0.22))
            Text("HamBird").font(.system(size: 30, weight: .bold)).foregroundStyle(Theme.muted.opacity(0.35)).padding(.top, 8)
            Text(text).foregroundStyle(Theme.muted).multilineTextAlignment(.center)
        }
        .padding(32)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(Theme.background)
    }
}

private func dayTitle(_ ts: Double) -> String {
    Date(timeIntervalSince1970: ts).formatted(.dateTime.weekday(.wide).day().month(.wide).year())
}

/// The time of day and, if the station said so, how sure the recognition was.
private struct WhenAndConfidence: View {
    let ts: Double
    let conf: Double

    var body: some View {
        VStack(alignment: .trailing, spacing: 3) {
            Text(Date(timeIntervalSince1970: ts).formatted(.dateTime.hour().minute())).font(.system(size: 17))
            if conf > 0 { Text(L("confidence", Int((conf * 100).rounded()))).font(.system(size: 12)).foregroundStyle(Theme.muted) }
        }
        .frame(minWidth: 50, alignment: .trailing)
    }
}

/// How often on that day, shown from the second time on.
/// Round field with the first letters of the suffix, in a colour of the call sign's own.
private struct Avatar: View {
    let call: String
    var body: some View {
        Text(avatarLetters(call)).font(.system(size: 13, weight: .bold)).foregroundStyle(.white)
            .frame(width: 34, height: 34)
            .background(Circle().fill(Color(hue: Double(avatarHue(call)) / 360, saturation: 0.55, brightness: 0.78)))
    }
}

/// The licence classes A, E and N in a frame, the one of this call sign set off; nothing if unknown.
private struct LicenceClass: View {
    let cls: String
    var body: some View {
        if !cls.isEmpty {
            HStack(spacing: 4) {
                ForEach(["A", "E", "N"], id: \.self) { c in
                    Text(c).font(.system(size: 11, weight: c == cls ? .bold : .regular, design: .monospaced))
                        .foregroundStyle(c == cls ? Color.primary : Color.primary.opacity(0.3))
                }
            }
            .padding(.horizontal, 5).padding(.vertical, 1)
            .overlay(RoundedRectangle(cornerRadius: 5).stroke(Color.primary.opacity(0.3), lineWidth: 1))
        }
    }
}

private struct Times: View {
    let count: Int

    var body: some View {
        // a fixed width at the end of the line of the call sign, pushed there by a spacer: the count is at
        // the same place in every row, and the line of the name below keeps the full width
        ZStack {
            if count > 1 {
                Text("×\(count)").font(.system(size: 13, weight: .bold)).foregroundStyle(Theme.accent).lineLimit(1).fixedSize()
                    .padding(.horizontal, 8).padding(.vertical, 3).background(Theme.accent.opacity(0.18), in: Capsule())
            }
        }
        .frame(width: 46)
    }
}

private struct CallSign: View {
    let call: String

    var body: some View {
        Text(shownCall(call)).font(.system(size: 22, weight: .bold, design: .monospaced))
    }
}

/// The bell of a station: orange when it is on the list "notify when heard", crossed out with the word
/// "silent" when it is on the silent list, faint when it is on neither. A tap switches the notification
/// on or off; the silent list is filled in the Stations tab.
private struct Bell: View {
    @EnvironmentObject private var link: HubLink
    let call: String
    let name: String

    var body: some View {
        let watched = link.watched.contains(call), silent = link.muted.contains(call)
        Button { link.cycleBell(call, name: name) } label: {
            HStack(spacing: 4) {
                Image(systemName: silent ? "bell.slash.fill" : "bell.fill").font(.system(size: 14))
                    .foregroundStyle(watched ? Theme.accent : Theme.muted.opacity(silent ? 0.9 : 0.4))
                if silent { Text(L("silent")).font(.system(size: 12)).foregroundStyle(Theme.muted) }
            }
            .padding(4).contentShape(Rectangle())
        }
        .buttonStyle(.borderless)       // in a list row only the bell itself reacts to the tap
        .accessibilityLabel(L(watched ? "bell_on" : silent ? "bell_silent" : "bell_off"))
    }
}

/// One of the two lists of the "Stations" tab: a field to add a call sign, and the entries with their names.
private struct StationList: View {
    @EnvironmentObject private var link: HubLink
    let title: String
    let text: String
    let entries: [Listed]
    let add: (String, String) -> Void
    let remove: (String) -> Void
    @State private var input = ""

    private func enter() {
        guard let call = normaliseCallSign(input) else { return }
        let name = link.knownName(call)
        add(call, name)
        if name.isEmpty { link.fetchName(call) }      // the first name comes from the register, via the hub
        input = ""
    }

    var body: some View {
        Block(title: L(title)) {
            Text(L(text)).font(.system(size: 14)).foregroundStyle(Theme.muted)
            HStack(spacing: 10) {
                TextField(L("station_callsign"), text: $input)
                    .textInputAutocapitalization(.characters).autocorrectionDisabled()
                    .textFieldStyle(.roundedBorder).font(.system(size: 18, design: .monospaced))
                    .submitLabel(.done).onSubmit(enter)
                    .onChange(of: input) { _, new in input = String(new.uppercased().prefix(9)) }
                Button(L("station_add"), action: enter).buttonStyle(.borderedProminent).buttonBorderShape(.capsule)
                    .disabled(normaliseCallSign(input) == nil)
            }
            if entries.isEmpty { Text(L("station_none")).font(.system(size: 13)).foregroundStyle(Theme.muted) }
            ForEach(entries, id: \.call) { e in
                HStack(spacing: 10) {
                    Avatar(call: e.call)
                    VStack(alignment: .leading, spacing: 2) {
                        HStack(spacing: 6) {
                            Text(shownCall(e.call)).font(.system(size: 19, weight: .bold, design: .monospaced))
                            Bell(call: e.call, name: e.name)
                        }
                        if !e.name.isEmpty { Text(e.name).font(.system(size: 14)).foregroundStyle(Theme.muted).lineLimit(1) }
                    }
                    Spacer()
                    Button { remove(e.call) } label: { Image(systemName: "xmark").font(.system(size: 14, weight: .semibold)).padding(8) }
                        .buttonStyle(.borderless).tint(Theme.muted).accessibilityLabel(L("station_remove", shownCall(e.call)))
                }
            }
        }
    }
}

/// The tab with the two lists the user keeps on the phone: stations that also alert when they are merely
/// heard, and stations that never alert.
struct StationsView: View {
    @EnvironmentObject private var link: HubLink

    var body: some View {
        ScrollView {
            VStack(spacing: 14) {
                StationList(title: "watch_title", text: "watch_text", entries: link.watch,
                            add: { link.setWatched($0, true, name: $1) }, remove: { link.setWatched($0, false) })
                StationList(title: "silent_title", text: "silent_text", entries: link.silent,
                            add: { link.setSilent($0, true, name: $1) }, remove: { link.setSilent($0, false) })
                Text(L("stations_note")).font(.system(size: 12)).foregroundStyle(Theme.muted).padding(.horizontal, 4)
            }
            .padding(16)
        }
        .scrollDismissesKeyboard(.interactively)
        .background(Theme.background)
    }
}

/// A row of a list as a card; with `edge` it carries a bell in the orange of the pager (a test call).
private struct Card<Content: View>: View {
    var edge = false
    @ViewBuilder let content: Content

    var body: some View {
        HStack(spacing: 0) {
            if edge {
                Image(systemName: "bell.fill").font(.system(size: 16)).foregroundStyle(Theme.accent)
                    .frame(width: 36, height: 36).background(Theme.accent.opacity(0.18), in: Circle())
                    .padding(.leading, 12).accessibilityHidden(true)
            }
            content.padding(.horizontal, edge ? 12 : 14).padding(.vertical, 12)
        }
        .background(Theme.card)
        .clipShape(RoundedRectangle(cornerRadius: 12))
        .listRowSeparator(.hidden)
        .listRowBackground(Color.clear)
        .listRowInsets(EdgeInsets(top: 4, leading: 14, bottom: 4, trailing: 14))
    }
}

/// End of a list: the button that removes all entries after asking, and how to remove a single one.
private struct ListEnd: View {
    let question: String
    let explanation: String
    let clear: () -> Void
    @State private var ask = false

    var body: some View {
        VStack(spacing: 6) {
            Button(L("clear_list")) { ask = true }.buttonStyle(.bordered).buttonBorderShape(.capsule).tint(Theme.muted)
            Text(L("swipe_hint")).font(.system(size: 12)).foregroundStyle(Theme.muted)
        }
        .frame(maxWidth: .infinity).padding(.top, 10)
        .listRowSeparator(.hidden).listRowBackground(Color.clear)
        .alert(L(question), isPresented: $ask) {
            Button(L("clear_yes"), role: .destructive, action: clear)
            Button(L("clear_no"), role: .cancel) {}
        } message: { Text(L(explanation)) }
    }
}

private struct DayHeader: View {
    let ts: Double

    var body: some View {
        Text(dayTitle(ts)).font(.system(size: 13, weight: .semibold)).foregroundStyle(Theme.muted).textCase(nil)
            .listRowInsets(EdgeInsets(top: 10, leading: 18, bottom: 2, trailing: 14))
    }
}

/// The calls for the own call sign: by day, one row per caller with a count.
struct CallsView: View {
    @EnvironmentObject private var link: HubLink

    var body: some View {
        let days = groupCalls(link.feed.calls) { localDay($0) }
        if !link.registered {
            Empty(text: L("no_callsign"))
        } else if days.isEmpty {
            Empty(text: L("no_calls", shownCall(link.callSign)))
        } else {
            List {
                ForEach(days, id: \.day) { day in
                    Section {
                        ForEach(day.groups, id: \.keys) { group in
                            let c = group.newest
                            Card(edge: c.test) {
                                HStack(spacing: 8) {
                                    if !c.test { Avatar(call: c.source) }
                                    VStack(alignment: .leading, spacing: 3) {
                                        if c.test {
                                            Text(L("test_title")).font(.system(size: 18, weight: .semibold))
                                            Text(L("test_note")).font(.system(size: 13)).foregroundStyle(Theme.muted)
                                        } else {
                                            HStack(spacing: 8) {
                                                CallSign(call: c.source)
                                                // the bell says that this was a call for you, the one you were notified of;
                                                // a caller on the silent list did not alert: the crossed-out bell says so
                                                if link.muted.contains(c.source) { Bell(call: c.source, name: c.sourceName) }
                                                else { Image(systemName: "bell.fill").font(.system(size: 14)).foregroundStyle(Theme.accent).accessibilityHidden(true) }
                                                Spacer(minLength: 0)
                                                Times(count: group.count)
                                            }
                                            if !c.cls.isEmpty || !c.sourceName.isEmpty {
                                                HStack(spacing: 8) {
                                                    LicenceClass(cls: c.cls)
                                                    if !c.sourceName.isEmpty { Text(c.sourceName).font(.system(size: 14)).foregroundStyle(Theme.muted).lineLimit(1) }
                                                }
                                            }
                                        }
                                    }
                                    WhenAndConfidence(ts: c.ts, conf: c.conf)
                                }
                            }
                            .swipeActions { Button(L("clear_yes"), role: .destructive) { link.deleteCalls(group.keys) } }
                        }
                    } header: { DayHeader(ts: day.groups[0].newest.ts) }
                }
                ListEnd(question: "clear_title", explanation: "clear_text") { link.clearCalls() }
            }
            .listStyle(.plain).scrollContentBackground(.hidden).background(Theme.background)
        }
    }
}

/// The call signs the station recognised: by day, counted.
struct HeardView: View {
    @EnvironmentObject private var link: HubLink

    var body: some View {
        let days = groupHeard(link.heardLog) { localDay($0) }
        if days.isEmpty {
            Empty(text: L(link.registered ? "no_heard" : "no_callsign"))
        } else {
            List {
                ForEach(days, id: \.day) { day in
                    Section {
                        ForEach(day.entries, id: \.call) { entry in
                            Card {
                                HStack(spacing: 8) {
                                    Avatar(call: entry.call)
                                    VStack(alignment: .leading, spacing: 3) {
                                        HStack(spacing: 8) {
                                            CallSign(call: entry.call)
                                            if entry.call != link.callSign { Bell(call: entry.call, name: entry.name) }
                                            Spacer(minLength: 0)
                                            Times(count: entry.count)
                                        }
                                        if !entry.cls.isEmpty || !entry.name.isEmpty {
                                            HStack(spacing: 8) {
                                                LicenceClass(cls: entry.cls)
                                                if !entry.name.isEmpty {
                                                    Text(entry.name).font(.system(size: 14)).foregroundStyle(Theme.muted).lineLimit(1)
                                                }
                                            }
                                        }
                                    }
                                    WhenAndConfidence(ts: entry.last, conf: entry.conf)
                                }
                            }
                            .swipeActions { Button(L("clear_yes"), role: .destructive) { link.deleteHeard(entry) } }
                        }
                    } header: { DayHeader(ts: day.entries[0].last) }
                }
                ListEnd(question: "clear_heard_title", explanation: "clear_heard_text") { link.clearHeard() }
            }
            .listStyle(.plain).scrollContentBackground(.hidden).background(Theme.background)
        }
    }
}
