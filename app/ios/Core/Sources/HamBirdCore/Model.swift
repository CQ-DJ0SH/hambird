// What the HamBird hub (svr.hambird.de) sends over /ws/app, and the checks on user input.
// The counterpart of Model.kt in the Android app: same types, same rules. Foundation only.
import Foundation

let defaultServer = "https://svr.hambird.de"

/// test: sent from the dashboard to try the alert, not heard on the repeater.
/// conf: how sure the recognition was, 0 to 1; 0 if the station did not say.
struct Call: Equatable {
    var ts: Double
    var target: String
    var source: String
    var sourceName: String
    var test = false
    var conf = 0.0
    var cls = ""        // the caller's licence class (A, E or N), empty if unknown
}

/// cls: the licence class from the register (A, E or N), empty if the station does not know it.
struct Heard: Equatable {
    var call: String
    var last: Double
    var conf = 0.0
    var cls = ""
    var name = ""       // first name, from the hub's list of call signs
}

/// What the app knows from the hub. online: the station is connected; listening: it hears the repeater;
/// repeater: the call sign of that repeater; frequency: in MHz as text. Both empty if the station has not said.
struct Feed: Equatable {
    var online = false
    var listening = false
    var repeater = ""
    var frequency = ""
    var calls: [Call] = []
    var heard: [Heard] = []
}

enum Event: Equatable {
    case hello(call: String, name: String, online: Bool, listening: Bool, repeater: String, frequency: String, calls: [Call], heard: [Heard])
    case status(online: Bool, listening: Bool, repeater: String, frequency: String)
    case heardList([Heard])
    case incoming(Call)
    /// The hub does not know the token (any more): the app has to register again.
    case unknown
}

private typealias Json = [String: Any]

private func text(_ o: Json, _ key: String) -> String { o[key] as? String ?? "" }
private func number(_ o: Json, _ key: String) -> Double { (o[key] as? NSNumber)?.doubleValue ?? 0 }
private func flag(_ o: Json, _ key: String) -> Bool { (o[key] as? NSNumber)?.boolValue ?? false }
private func objects(_ any: Any?) -> [Json] { (any as? [Any])?.compactMap { $0 as? Json } ?? [] }

private func call(_ o: Json) -> Call {
    Call(ts: number(o, "ts"), target: text(o, "target"), source: text(o, "source"), sourceName: text(o, "source_name"),
         test: flag(o, "test"), conf: number(o, "conf"), cls: text(o, "cls"))
}

private func heard(_ any: Any?) -> [Heard] {
    objects(any).map { Heard(call: text($0, "call"), last: number($0, "last"), conf: number($0, "conf"), cls: text($0, "cls"), name: text($0, "name")) }
}

private func parse(_ json: String) -> Any? { try? JSONSerialization.jsonObject(with: Data(json.utf8)) }

/// One message of the hub; nil for anything the app does not know.
func parseEvent(_ json: String) -> Event? {
    guard let o = parse(json) as? Json else { return nil }
    switch text(o, "t") {
    case "hello":
        return .hello(call: text(o, "call"), name: text(o, "name"), online: flag(o, "online"), listening: flag(o, "listening"),
                      repeater: text(o, "repeater"), frequency: text(o, "frequency"),
                      calls: objects(o["calls"]).map(call), heard: heard(o["heard"]))
    case "status":
        return .status(online: flag(o, "online"), listening: flag(o, "listening"), repeater: text(o, "repeater"), frequency: text(o, "frequency"))
    case "heard": return .heardList(heard(o["heard"]))
    case "call": return .incoming(call(o))
    case "unknown": return .unknown
    default: return nil
    }
}

func reduce(_ feed: Feed, _ e: Event) -> Feed {
    var f = feed
    switch e {
    case let .hello(_, _, online, listening, repeater, frequency, calls, heard):
        f = Feed(online: online, listening: listening, repeater: repeater, frequency: frequency,
                 calls: calls.sorted { $0.ts > $1.ts }, heard: heard)
    case let .status(online, listening, repeater, frequency):
        f.online = online; f.listening = listening; f.repeater = repeater; f.frequency = frequency
    case let .heardList(heard): f.heard = heard
    case let .incoming(call): f.calls = Array(([call] + f.calls).prefix(50))
    case .unknown: f = Feed()
    }
    return f
}

/// Ordinary amateur radio call signs: prefix, digit, suffix. The same rule as on the hub.
private let callSignRule = try! NSRegularExpression(pattern: "^(?:[A-Z]{1,2}|[0-9][A-Z]|[A-Z][0-9])[0-9][A-Z]{1,4}$")

func normaliseCallSign(_ input: String) -> String? {
    let c = input.trimmingCharacters(in: .whitespacesAndNewlines).uppercased()
    guard (3...9).contains(c.count) else { return nil }
    return callSignRule.firstMatch(in: c, range: NSRange(c.startIndex..., in: c)) != nil ? c : nil
}

/// "svr.hambird.de" or a full URL -> "https://svr.hambird.de"; empty -> the default; nil if it is not an address.
func normaliseServer(_ input: String) -> String? {
    var s = input.trimmingCharacters(in: .whitespacesAndNewlines)
    while s.hasSuffix("/") { s.removeLast() }
    if s.isEmpty { return defaultServer }
    if s.contains(where: \.isWhitespace) { return nil }
    if !s.hasPrefix("http://") && !s.hasPrefix("https://") { s = "https://" + s }
    let host = s.components(separatedBy: "://").dropFirst().joined(separator: "://")
    return host.isEmpty || host.hasPrefix(":") || host.contains("/") ? nil : s
}

func webSocketUrl(_ server: String) -> String { "ws" + server.dropFirst(4) + "/ws/app" }

/// The calls that came after the last one already shown, oldest first.
func newCalls(_ calls: [Call], lastSeen: Double) -> [Call] { calls.filter { $0.ts > lastSeen }.sorted { $0.ts < $1.ts } }

/// A call sign as it is shown: the zero with a slash, as hams write it. Only for display.
func shownCall(_ call: String) -> String { call.replacingOccurrences(of: "0", with: "Ø") }

let callsKept = 200
let heardKept = 400

func callKey(_ c: Call) -> String { "\(c.ts)|\(c.target)|\(c.source)" }

private func unique<T>(_ items: [T], by key: (T) -> String) -> [T] {
    var seen = Set<String>()
    return items.filter { seen.insert(key($0)).inserted }
}

/// The list kept on the phone: what was stored plus what the hub sent, without doubles, without the
/// calls the user removed (one by one, or all up to the moment the list was cleared), newest first.
func mergeCalls(stored: [Call], fromHub: [Call], clearedUntil: Double, deleted: Set<String> = []) -> [Call] {
    let kept = (fromHub + stored).filter { $0.ts > clearedUntil && !deleted.contains(callKey($0)) }
    return Array(unique(kept, by: callKey).sorted { $0.ts > $1.ts }.prefix(callsKept))
}

private func string(_ any: Any) -> String {
    (try? JSONSerialization.data(withJSONObject: any)).flatMap { String(data: $0, encoding: .utf8) } ?? "[]"
}

func callsToJson(_ calls: [Call]) -> String {
    string(calls.map { ["ts": $0.ts, "target": $0.target, "source": $0.source, "source_name": $0.sourceName, "test": $0.test, "conf": $0.conf, "cls": $0.cls] as Json })
}

func callsFromJson(_ json: String) -> [Call] { objects(parse(json)).map(call) }

/// One call sign heard on one day. count: how often that day; hidden: removed by the user, kept so
/// that the same hearing does not come back with the next list of the hub.
struct HeardEntry: Equatable {
    var call: String
    var last: Double
    var count = 1
    var hidden = false
    var conf = 0.0
    var cls = ""
    var name = ""
}

/// The letters in the round field of a heard station: the first two of the suffix (DO1YM: YM). The
/// app does not know the names of the stations heard, so it cannot show initials.
func avatarLetters(_ call: String) -> String {
    let c = Array(call.split(separator: "/", omittingEmptySubsequences: false).first ?? "")
    if let digit = c.lastIndex(where: { $0.isNumber }), digit < c.count - 1 { return String(c[(digit + 1)...].prefix(2)) }
    return String(c.prefix(2))
}

/// The hue (0 to 359) of that field: always the same for one call sign, spread over the colours.
func avatarHue(_ call: String) -> Int {
    call.unicodeScalars.reduce(7) { ($0 * 31 + Int($1.value)) % 360 }
}

/// Adds what the hub says it heard to the log on the phone. A call sign heard again on the same day
/// counts up and moves to the top; on another day it gets a new entry. dayOf: the local day of a time.
func mergeHeard(log: [HeardEntry], heard: [Heard], clearedUntil: Double, dayOf: (Double) -> Int) -> [HeardEntry] {
    var out = log
    for h in heard where h.last > clearedUntil && !h.call.isEmpty {
        if let i = out.firstIndex(where: { $0.call == h.call && dayOf($0.last) == dayOf(h.last) }) {
            if h.last > out[i].last { out[i] = HeardEntry(call: h.call, last: h.last, count: out[i].hidden ? 1 : out[i].count + 1, conf: h.conf, cls: h.cls.isEmpty ? out[i].cls : h.cls, name: h.name.isEmpty ? out[i].name : h.name) }
            else {      // the same hearing again: only what the entry does not know yet is filled in
                if out[i].cls.isEmpty { out[i].cls = h.cls }
                if out[i].name.isEmpty { out[i].name = h.name }
            }
        } else {
            out.append(HeardEntry(call: h.call, last: h.last, conf: h.conf, cls: h.cls, name: h.name))
        }
    }
    return Array(out.sorted { $0.last > $1.last }.prefix(heardKept))
}

func heardToJson(_ log: [HeardEntry]) -> String {
    string(log.map { ["call": $0.call, "last": $0.last, "count": $0.count, "hidden": $0.hidden, "conf": $0.conf, "cls": $0.cls, "name": $0.name] as Json })
}

func heardFromJson(_ json: String) -> [HeardEntry] {
    objects(parse(json)).map {
        HeardEntry(call: text($0, "call"), last: number($0, "last"), count: ($0["count"] as? NSNumber)?.intValue ?? 1,
                   hidden: flag($0, "hidden"), conf: number($0, "conf"), cls: text($0, "cls"), name: text($0, "name"))
    }
}

/// Calls of one caller on one day, shown as one row: the newest, how many, and the keys to remove them.
struct CallGroup: Equatable {
    var newest: Call
    var count: Int
    var keys: [String]
}

/// Items in the order given, collected under their key; the keys in the order they first appear.
private func grouped<T, K: Hashable>(_ items: [T], by key: (T) -> K) -> [(K, [T])] {
    var order: [K] = []
    var groups: [K: [T]] = [:]
    for item in items {
        let k = key(item)
        if groups[k] == nil { order.append(k) }
        groups[k, default: []].append(item)
    }
    return order.map { ($0, groups[$0]!) }
}

/// For the list: days newest first, in each day one row per caller with the latest call on top.
func groupCalls(_ calls: [Call], dayOf: (Double) -> Int) -> [(day: Int, groups: [CallGroup])] {
    grouped(calls.sorted { $0.ts > $1.ts }) { dayOf($0.ts) }.map { day, ofDay in
        (day, grouped(ofDay) { "\($0.source)|\($0.test)" }.map { CallGroup(newest: $1[0], count: $1.count, keys: $1.map(callKey)) })
    }
}

func groupHeard(_ log: [HeardEntry], dayOf: (Double) -> Int) -> [(day: Int, entries: [HeardEntry])] {
    grouped(log.filter { !$0.hidden }.sorted { $0.last > $1.last }) { dayOf($0.last) }.map { ($0, $1) }
}

/// The local day a time falls on, as a number that grows by one each day.
func localDay(_ ts: Double, zone: TimeZone = .current) -> Int {
    Int(((ts + Double(zone.secondsFromGMT(for: Date(timeIntervalSince1970: ts)))) / 86_400).rounded(.down))
}

/// A call sign on one of the two lists of the "Stations" tab, with the first name if it is known. The
/// lists live on the phone only: "watch" also alerts when the station is merely heard, "silent" never alerts.
struct Listed: Equatable {
    var call: String
    var name = ""
}

func listedToJson(_ list: [Listed]) -> String { string(list.map { ["call": $0.call, "name": $0.name] as Json }) }

func listedFromJson(_ json: String) -> [Listed] {
    objects(parse(json)).map { Listed(call: text($0, "call"), name: text($0, "name")) }.filter { !$0.call.isEmpty }
}

/// The list with this call sign on top; a name already known is kept when none is given.
func withListed(_ list: [Listed], _ call: String, name: String = "") -> [Listed] {
    [Listed(call: call, name: name.isEmpty ? list.first { $0.call == call }?.name ?? "" : name)] + list.filter { $0.call != call }
}

func withoutListed(_ list: [Listed], _ call: String) -> [Listed] { list.filter { $0.call != call } }

/// Fills in the names the stations heard came with, where a list has none yet.
func fillNames(_ list: [Listed], heard: [Heard]) -> [Listed] {
    var names: [String: String] = [:]
    for h in heard where !h.name.isEmpty && names[h.call] == nil { names[h.call] = h.name }
    return list.map { $0.name.isEmpty ? Listed(call: $0.call, name: names[$0.call] ?? "") : $0 }
}

let heardAlertFreshS = 120.0       // older hearings were missed while offline: no alarm
let heardAlertRepeatS = 900.0      // a station that keeps talking is announced once per quarter of an hour

/// The stations heard that are to be announced now: on the watch list, not silent, heard just now and
/// not announced within the last quarter of an hour. announced: call sign -> the hearing announced last.
func heardToAnnounce(_ heard: [Heard], watch: Set<String>, silent: Set<String>, announced: [String: Double], now: Double) -> [Heard] {
    heard.filter { watch.contains($0.call) && !silent.contains($0.call) && now - $0.last < heardAlertFreshS
        && $0.last - (announced[$0.call] ?? 0) >= heardAlertRepeatS }
}

func timesToJson(_ times: [String: Double]) -> String {
    (try? JSONSerialization.data(withJSONObject: times)).flatMap { String(data: $0, encoding: .utf8) } ?? "{}"
}

func timesFromJson(_ json: String) -> [String: Double] {
    (parse(json) as? Json)?.compactMapValues { ($0 as? NSNumber)?.doubleValue } ?? [:]
}
