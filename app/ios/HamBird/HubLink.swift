import Foundation
import Security
import UIKit

enum LinkState { case idle, connecting, connected, offline }

/// Why a registration failed, for the message in the settings.
enum RegisterError { case invalid, notListed, limit, tooMany, outdated, network }

/// The one connection to the HamBird hub: a WebSocket that is reopened whenever it drops.
/// The counterpart of Link.kt. Everything here runs on the main thread except the callbacks of
/// URLSession, which hop back to it.
final class HubLink: NSObject, ObservableObject, URLSessionDelegate {
    static let shared = HubLink()

    /// What became of push: nil while unknown or switched off, else the key of the text for the settings.
    @Published private(set) var pushNote: String?
    @Published private(set) var state = LinkState.idle
    @Published private(set) var feed = Feed()
    @Published private(set) var heardLog: [HeardEntry] = []
    @Published private(set) var callSign = ""
    @Published private(set) var name = ""
    @Published private(set) var registered = false
    /// The two lists of the "Stations" tab: notify when heard, and never notify.
    @Published private(set) var watch: [Listed] = []
    @Published private(set) var silent: [Listed] = []
    var watched: Set<String> { Set(watch.map(\.call)) }
    var muted: Set<String> { Set(silent.map(\.call)) }

    private let store = Store()
    private var socket: URLSessionWebSocketTask?
    private var generation = 0
    private var ping: Timer?
    private lazy var session = URLSession(configuration: .ephemeral, delegate: self, delegateQueue: nil)

    /// The certificate the app shows to the hub, which lets only apps with it register and connect.
    /// It is the file app_cert.p12 in the bundle; without the file the app connects without one.
    private let identity: SecIdentity? = {
        guard let url = Bundle.main.url(forResource: "app_cert", withExtension: "p12"), let data = try? Data(contentsOf: url) else { return nil }
        var items: CFArray?
        let password = "hambird-app"      // not a secret: the file is what counts, and it is not in the repository
        guard SecPKCS12Import(data as CFData, [kSecImportExportPassphrase as String: password] as CFDictionary, &items) == errSecSuccess,
              let first = (items as? [[String: Any]])?.first, let id = first[kSecImportItemIdentity as String] else { return nil }
        return (id as! SecIdentity)
    }()

    override init() {
        super.init()
        watch = store.watch; silent = store.silent
        show()
    }

    private func saveLists(watch: [Listed], silent: [Listed]) {
        store.watch = watch; store.silent = silent
        self.watch = watch; self.silent = silent
    }

    /// Puts a call sign on the watch list ("notify when heard") or takes it off. A call sign is on one
    /// list at most: going onto one takes it off the other.
    func setWatched(_ call: String, _ on: Bool, name: String = "") {
        if on { saveLists(watch: withListed(watch, call, name: name.isEmpty ? silent.first { $0.call == call }?.name ?? "" : name), silent: withoutListed(silent, call)) }
        else { saveLists(watch: withoutListed(watch, call), silent: silent) }
    }

    /// Puts a call sign on the silent list (never notify) or takes it off.
    func setSilent(_ call: String, _ on: Bool, name: String = "") {
        if on { saveLists(watch: withoutListed(watch, call), silent: withListed(silent, call, name: name.isEmpty ? watch.first { $0.call == call }?.name ?? "" : name)) }
        else { saveLists(watch: watch, silent: withoutListed(silent, call)) }
    }

    /// A tap on the bell of a station switches "notify when heard" on or off. A station on the silent list
    /// (entered in the Stations tab) is taken off it.
    func cycleBell(_ call: String, name: String) {
        if watched.contains(call) { setWatched(call, false) }
        else if muted.contains(call) { setSilent(call, false) }
        else { setWatched(call, true, name: name) }
    }

    /// The name the app already has for a call sign, from the stations heard and the calls.
    func knownName(_ call: String) -> String {
        heardLog.first { $0.call == call && !$0.name.isEmpty }?.name ?? feed.calls.first { $0.source == call && !$0.sourceName.isEmpty }?.sourceName ?? ""
    }

    /// Asks the hub for the name that goes with a call sign and writes it into the lists. The hub asks
    /// the station's register and keeps nothing. No answer: the entry stays without a name for now.
    func fetchName(_ call: String) {
        guard store.registered else { return }
        post(store.server, "/api/name", ["token": store.token, "call": call]) { [self] code, answer in
            guard code == 200, let name = answer["name"] as? String, !name.isEmpty else { return }
            let fill = { (list: [Listed]) in list.map { $0.call == call ? Listed(call: call, name: name) : $0 } }
            saveLists(watch: fill(watch), silent: fill(silent))
        }
    }

    private func show() {
        callSign = store.callSign; name = store.name; registered = store.registered
    }

    // The hub asks for the certificate of the app; servers themselves are checked as usual
    func urlSession(_ session: URLSession, didReceive challenge: URLAuthenticationChallenge,
                    completionHandler: @escaping (URLSession.AuthChallengeDisposition, URLCredential?) -> Void) {
        if challenge.protectionSpace.authenticationMethod == NSURLAuthenticationMethodClientCertificate, let identity {
            completionHandler(.useCredential, URLCredential(identity: identity, certificates: nil, persistence: .forSession))
        } else {
            completionHandler(.performDefaultHandling, nil)
        }
    }

    private func post(_ server: String, _ path: String, _ body: [String: Any], done: @escaping (Int, [String: Any]) -> Void) {
        guard let url = URL(string: server + path) else { return done(0, [:]) }
        var request = URLRequest(url: url, timeoutInterval: 20)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.httpBody = try? JSONSerialization.data(withJSONObject: body)
        session.dataTask(with: request) { data, response, error in
            var code = (response as? HTTPURLResponse)?.statusCode ?? 0
            // iOS turns a 403 on a connection that asked for a certificate into an error of its own
            // and drops the answer. Without the certificate the hub says 426, so this was a 403.
            let rejected = [NSURLErrorClientCertificateRequired, NSURLErrorClientCertificateRejected]
            if code == 0, let error = error as? URLError, rejected.contains(error.errorCode) { code = 403 }
            let answer = data.flatMap { try? JSONSerialization.jsonObject(with: $0) } as? [String: Any] ?? [:]
            DispatchQueue.main.async { done(code, answer) }
        }.resume()
    }

    /// Registers the call sign at the hub. On success the token is stored and the link starts.
    func register(server: String, callSign: String, done: @escaping (RegisterError?) -> Void) {
        post(server, "/api/register", ["call": callSign]) { [self] code, answer in
            let token = code == 201 ? answer["token"] as? String ?? "" : ""
            if !token.isEmpty {
                if store.registered { post(store.server, "/api/unregister", ["token": store.token]) { _, _ in } }
                store.server = server; store.callSign = callSign; store.name = answer["name"] as? String ?? ""
                store.token = token; store.lastSeen = 0
                wipe()
                feed = Feed(); heardLog = []
                show()
                start()
                syncPush()
                return done(nil)
            }
            switch code {
            case 400, 422: done(.invalid)
            case 403: done(.notListed)
            case 409: done(.limit)
            case 426: done(.outdated)      // the hub wants the certificate of a current app
            case 429: done(.tooMany)
            default: done(.network)
            }
        }
    }

    /// Removes the registration at the hub and on this phone.
    func unregister() {
        if store.registered { post(store.server, "/api/unregister", ["token": store.token]) { _, _ in } }
        forget()
    }

    private func forget() {
        store.token = ""
        wipe()
        stop()
        feed = Feed(); heardLog = []
        show()
    }

    // ---- push through Apple ------------------------------------------------------------------
    /// Brings push in line with the settings: asks Apple for the address of this iPhone and hands
    /// it to the hub, or takes it back there. Called at the start and whenever a switch changes.
    func syncPush() {
        guard store.registered else { pushNote = nil; return }
        if store.notify && store.push {
            UIApplication.shared.registerForRemoteNotifications()      // answers through the app delegate
        } else {
            pushNote = nil
            post(store.server, "/api/push", ["token": store.token, "apns": ""]) { _, _ in }
        }
    }

    /// Apple issued the address of this iPhone: the hub gets it and says whether it sends push at all.
    func pushAddress(_ apns: String) {
        guard store.registered, store.notify, store.push else { return }
        var sandbox = false
        #if DEBUG
        sandbox = true          // a build from Xcode is known to Apple's test service only
        #endif
        post(store.server, "/api/push", ["token": store.token, "apns": apns, "sandbox": sandbox]) { [self] code, answer in
            pushNote = code == 200 ? (answer["push"] as? Bool == true ? "push_active" : "push_server_off") : "push_unavailable"
        }
    }

    /// Apple gave no address: no developer account behind this build, or no network.
    func pushFailed() { pushNote = "push_unavailable" }

    private func wipe() {
        store.calls = []; store.clearedUntil = 0; store.deletedCalls = []
        store.heardLog = []; store.heardClearedUntil = 0
    }

    private var now: Double { Date().timeIntervalSince1970 }

    /// Removes single calls from this phone; they stay away when the hub sends them again.
    func deleteCalls(_ keys: [String]) {
        // the hub keeps calls for 24 hours: keys older than two days are no longer needed
        let limit = now - 2 * 86_400
        store.deletedCalls = store.deletedCalls.union(keys).filter { (Double($0.prefix { $0 != "|" }) ?? 0) > limit }
        feed.calls.removeAll { keys.contains(callKey($0)) }
        store.calls = feed.calls
    }

    /// Removes one call sign of one day from the list of stations heard.
    func deleteHeard(_ entry: HeardEntry) {
        for i in heardLog.indices where heardLog[i].call == entry.call && heardLog[i].last == entry.last { heardLog[i].hidden = true }
        store.heardLog = heardLog
    }

    func clearHeard() {
        store.heardClearedUntil = max(now, heardLog.map(\.last).max() ?? 0)
        store.heardLog = []
        heardLog = []
    }

    /// Empties the list of calls on this phone. Calls the hub still has do not come back.
    func clearCalls() {
        store.clearedUntil = max(now, feed.calls.map(\.ts).max() ?? 0)
        store.calls = []
        feed.calls = []
    }

    /// (Re)connects with the current settings.
    func start() {
        stop()
        guard store.registered else { return }
        if feed.calls.isEmpty && heardLog.isEmpty {      // shown at once, before the hub answers
            feed.calls = store.calls; heardLog = store.heardLog
        }
        generation += 1
        open(generation)
    }

    func stop() {
        generation += 1
        ping?.invalidate(); ping = nil
        socket?.cancel(with: .goingAway, reason: nil)
        socket = nil
        state = .idle
    }

    private func open(_ gen: Int) {
        state = .connecting
        guard let url = URL(string: webSocketUrl(store.server)) else { state = .offline; return }
        let task = session.webSocketTask(with: url)
        socket = task
        task.resume()
        let hello = (try? JSONSerialization.data(withJSONObject: ["token": store.token])).flatMap { String(data: $0, encoding: .utf8) } ?? "{}"
        task.send(.string(hello)) { [weak self] error in
            if error != nil { DispatchQueue.main.async { self?.retry(gen) } }
        }
        receive(task, gen)
        ping = Timer.scheduledTimer(withTimeInterval: 25, repeats: true) { [weak self] _ in
            task.sendPing { error in if error != nil { DispatchQueue.main.async { self?.retry(gen) } } }
        }
    }

    private func receive(_ task: URLSessionWebSocketTask, _ gen: Int) {
        task.receive { [weak self] result in
            DispatchQueue.main.async {
                guard let self, gen == self.generation else { return }
                switch result {
                case .failure: self.retry(gen)
                case let .success(message):
                    if case let .string(text) = message, let event = parseEvent(text) { self.take(event) }
                    if gen == self.generation { self.receive(task, gen) }
                }
            }
        }
    }

    private func take(_ event: Event) {
        if case .unknown = event { return forget() }      // registration removed at the hub
        var isHello = false, isCall = false, isHeard = false
        switch event {
        case let .hello(_, name, _, _, _, _, _, _): isHello = true; store.name = name; self.name = name
        case .incoming: isCall = true
        case .heardList: isHeard = true
        default: break
        }
        let before = feed
        var next = reduce(before, event)
        if isHello || isCall {      // the phone keeps its own list; the hub only adds to it
            next.calls = mergeCalls(stored: isHello ? store.calls : before.calls, fromHub: next.calls,
                                    clearedUntil: store.clearedUntil, deleted: store.deletedCalls)
            store.calls = next.calls
        }
        if isHello || isHeard {
            heardLog = mergeHeard(log: isHello ? store.heardLog : heardLog, heard: next.heard,
                                  clearedUntil: store.heardClearedUntil) { localDay($0) }
            store.heardLog = heardLog
        }
        feed = next
        state = .connected
        if isHello || isHeard {
            // names the stations heard came with fill the gaps in the two lists
            let named = (fillNames(watch, heard: next.heard), fillNames(silent, heard: next.heard))
            if named.0 != watch || named.1 != silent { saveLists(watch: named.0, silent: named.1) }
            // a watched station was heard: announce it, but not our own voice and not over and over
            let announced = store.heardAnnounced
            let due = heardToAnnounce(next.heard, watch: watched.subtracting([store.callSign]), silent: muted, announced: announced, now: now)
            if !due.isEmpty {
                store.heardAnnounced = announced.merging(due.map { ($0.call, $0.last) }) { $1 }.filter { watched.contains($0.key) }
                if store.notify { due.forEach { Notifier.shared.heard($0, repeater: next.repeater) } }
            }
        }
        let fresh = newCalls(next.calls, lastSeen: store.lastSeen)
        guard let last = fresh.last else { return }
        store.lastSeen = last.ts
        // Calls older than two minutes were missed while the app was closed: listed, but no alarm.
        // A caller on the silent list is listed as well, without an alarm.
        if store.notify { fresh.filter { now - $0.ts < 120 && !muted.contains($0.source) }.forEach(Notifier.shared.call) }
    }

    private func retry(_ gen: Int) {
        guard gen == generation else { return }
        generation += 1
        let next = generation
        ping?.invalidate(); ping = nil
        socket?.cancel(); socket = nil
        state = .offline
        feed.online = false; feed.listening = false; feed.repeater = ""; feed.frequency = ""
        DispatchQueue.main.asyncAfter(deadline: .now() + 5) { [weak self] in
            if let self, next == self.generation { self.open(next) }
        }
    }
}
