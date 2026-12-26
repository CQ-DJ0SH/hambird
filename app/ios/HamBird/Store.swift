import Foundation

/// Settings of the app and the lists it keeps, in its private storage. The counterpart of Store.kt.
struct Store {
    private let d = UserDefaults.standard

    private func string(_ key: String, _ fallback: String = "") -> String { d.string(forKey: key) ?? fallback }

    var server: String {
        get { string("hub", defaultServer) }
        nonmutating set { d.set(newValue, forKey: "hub") }
    }
    var callSign: String {
        get { string("callsign") }
        nonmutating set { d.set(newValue, forKey: "callsign") }
    }
    /// First name of the holder of the call sign, as the hub knows it from the register.
    var name: String {
        get { string("name") }
        nonmutating set { d.set(newValue, forKey: "name") }
    }
    /// Issued by the hub at registration; identifies this phone there. Empty: not registered.
    var token: String {
        get { string("token") }
        nonmutating set { d.set(newValue, forKey: "token") }
    }
    var notify: Bool {
        get { d.object(forKey: "notify") as? Bool ?? true }
        nonmutating set { d.set(newValue, forKey: "notify") }
    }
    /// Whether Apple may wake this iPhone for a call while the app is closed.
    var push: Bool {
        get { d.object(forKey: "push") as? Bool ?? true }
        nonmutating set { d.set(newValue, forKey: "push") }
    }
    /// Time stamp of the newest call already announced, so a reconnect does not announce it again.
    var lastSeen: Double {
        get { d.double(forKey: "last_seen") }
        nonmutating set { d.set(newValue, forKey: "last_seen") }
    }
    /// The calls received, kept on the phone so they are still there after a restart.
    var calls: [Call] {
        get { callsFromJson(string("calls", "[]")) }
        nonmutating set { d.set(callsToJson(newValue), forKey: "calls") }
    }
    /// Set when the user clears the list: calls up to this time stay away, also when the hub sends them again.
    var clearedUntil: Double {
        get { d.double(forKey: "cleared_until") }
        nonmutating set { d.set(newValue, forKey: "cleared_until") }
    }
    /// Keys of single calls the user removed; the hub may send them again for 24 hours.
    var deletedCalls: Set<String> {
        get { Set(d.stringArray(forKey: "deleted_calls") ?? []) }
        nonmutating set { d.set(Array(newValue), forKey: "deleted_calls") }
    }
    /// The call signs heard, per day and with a count, kept on the phone.
    var heardLog: [HeardEntry] {
        get { heardFromJson(string("heard", "[]")) }
        nonmutating set { d.set(heardToJson(newValue), forKey: "heard") }
    }
    var heardClearedUntil: Double {
        get { d.double(forKey: "heard_cleared_until") }
        nonmutating set { d.set(newValue, forKey: "heard_cleared_until") }
    }

    /// The two lists of the "Stations" tab; they stay when the registration changes.
    var watch: [Listed] {
        get { listedFromJson(string("watch", "[]")) }
        nonmutating set { d.set(listedToJson(newValue), forKey: "watch") }
    }
    var silent: [Listed] {
        get { listedFromJson(string("silent", "[]")) }
        nonmutating set { d.set(listedToJson(newValue), forKey: "silent") }
    }
    /// For the watched stations the hearing that was announced last, so it is not announced again at once.
    var heardAnnounced: [String: Double] {
        get { timesFromJson(string("heard_announced", "{}")) }
        nonmutating set { d.set(timesToJson(newValue), forKey: "heard_announced") }
    }

    var registered: Bool { !token.isEmpty && !callSign.isEmpty }
}
