import XCTest
@testable import HamBirdCore

final class ModelTests: XCTestCase {
    private let utc = TimeZone(identifier: "UTC")!
    private func day(_ ts: Double) -> Int { localDay(ts, zone: utc) }
    private func call(_ ts: Double, _ source: String = "DL1ABC", test: Bool = false) -> Call {
        Call(ts: ts, target: "DJ0SH", source: source, sourceName: "", test: test)
    }

    func testHelloAndCall() {
        let hello = parseEvent(#"{"t":"hello","call":"DJ0SH","name":"Jörg","online":true,"listening":true,"repeater":"DB0SP","frequency":"439.425","calls":[{"ts":5,"target":"DJ0SH","source":"DL1ABC","source_name":"Anna","conf":0.9}],"heard":[{"call":"DL1ABC","last":5,"conf":0.9}]}"#)
        guard case let .hello(c, name, online, listening, repeater, frequency, calls, heard)? = hello else { return XCTFail("no hello") }
        XCTAssertEqual([c, name, repeater, frequency], ["DJ0SH", "Jörg", "DB0SP", "439.425"])
        XCTAssertTrue(online && listening)
        XCTAssertEqual(calls, [Call(ts: 5, target: "DJ0SH", source: "DL1ABC", sourceName: "Anna", conf: 0.9)])
        XCTAssertEqual(heard, [Heard(call: "DL1ABC", last: 5, conf: 0.9)])
        XCTAssertEqual(parseEvent(#"{"t":"unknown"}"#), .unknown)
        XCTAssertNil(parseEvent(#"{"t":"something"}"#))
        XCTAssertNil(parseEvent("not json"))
    }

    func testReduce() {
        var f = reduce(Feed(), .status(online: true, listening: true, repeater: "DB0SP", frequency: "439.425"))
        XCTAssertEqual(f.frequency, "439.425")
        f = reduce(f, .incoming(call(7)))
        f = reduce(f, .incoming(call(9)))
        XCTAssertEqual(f.calls.map(\.ts), [9, 7])
        XCTAssertEqual(reduce(f, .unknown), Feed())
    }

    func testCallSigns() {
        XCTAssertEqual(normaliseCallSign(" dj0sh "), "DJ0SH")
        XCTAssertEqual(normaliseCallSign("9A1AA"), "9A1AA")
        XCTAssertNil(normaliseCallSign("DJ0"))
        XCTAssertNil(normaliseCallSign("HELLO"))
        XCTAssertNil(normaliseCallSign("DJ0SH/P"))
    }

    func testServer() {
        XCTAssertEqual(normaliseServer(""), "https://svr.hambird.de")
        XCTAssertEqual(normaliseServer("svr.hambird.de/"), "https://svr.hambird.de")
        XCTAssertEqual(normaliseServer("http://10.0.0.2:8470"), "http://10.0.0.2:8470")
        XCTAssertNil(normaliseServer("two words"))
        XCTAssertNil(normaliseServer("host/path"))
        XCTAssertEqual(webSocketUrl("https://svr.hambird.de"), "wss://svr.hambird.de/ws/app")
        XCTAssertEqual(webSocketUrl("http://10.0.0.2:8470"), "ws://10.0.0.2:8470/ws/app")
    }

    func testZeroIsShownWithASlash() {
        XCTAssertEqual(shownCall("DJ0SH"), "DJØSH")
        XCTAssertEqual(shownCall(""), "")
    }

    func testCallsAreKeptAndRemoved() {
        let stored = [call(10), call(20)]
        let merged = mergeCalls(stored: stored, fromHub: [call(20), call(30)], clearedUntil: 0)
        XCTAssertEqual(merged.map(\.ts), [30, 20, 10])
        XCTAssertEqual(mergeCalls(stored: stored, fromHub: [call(30)], clearedUntil: 20).map(\.ts), [30])
        XCTAssertEqual(mergeCalls(stored: stored, fromHub: [], clearedUntil: 0, deleted: [callKey(call(10))]).map(\.ts), [20])
        XCTAssertEqual(callsFromJson(callsToJson(merged)), merged)
        XCTAssertEqual(newCalls(merged, lastSeen: 10).map(\.ts), [20, 30])
    }

    func testCallsByDayAndCaller() {
        let d = 86_400.0
        let days = groupCalls([call(d + 10), call(d + 500), call(d + 20, "DK5XYZ"), call(30), call(d + 40, "TEST", test: true)], dayOf: day)
        XCTAssertEqual(days.map(\.day), [1, 0])
        XCTAssertEqual(days[0].groups.map(\.newest.source), ["DL1ABC", "TEST", "DK5XYZ"])
        XCTAssertEqual(days[0].groups[0].count, 2)
        XCTAssertEqual(days[0].groups[0].keys.count, 2)
    }

    func testHeardCountsPerDay() {
        let d = 86_400.0
        var log = mergeHeard(log: [], heard: [Heard(call: "DL1ABC", last: 10)], clearedUntil: 0, dayOf: day)
        log = mergeHeard(log: log, heard: [Heard(call: "DL1ABC", last: 10)], clearedUntil: 0, dayOf: day)      // the same hearing again
        XCTAssertEqual(log.map(\.count), [1])
        log = mergeHeard(log: log, heard: [Heard(call: "DL1ABC", last: 50)], clearedUntil: 0, dayOf: day)
        XCTAssertEqual(log.map(\.count), [2])
        log = mergeHeard(log: log, heard: [Heard(call: "DL1ABC", last: d + 5)], clearedUntil: 0, dayOf: day)
        XCTAssertEqual(log.map(\.count), [1, 2])
        log[1].hidden = true
        XCTAssertEqual(groupHeard(log, dayOf: day).map(\.day), [1])
        XCTAssertEqual(mergeHeard(log: [], heard: [Heard(call: "DL1ABC", last: 10)], clearedUntil: 10, dayOf: day), [])
        XCTAssertEqual(heardFromJson(heardToJson(log)), log)
    }

    func testLocalDay() {
        let berlin = TimeZone(identifier: "Europe/Berlin")!
        // 2026-12-24 23:30 UTC is already the 25th in Berlin
        XCTAssertEqual(localDay(1_798_155_000, zone: berlin), localDay(1_798_155_000, zone: utc) + 1)
    }

    func testAvatarAndLicenceClass() {
        XCTAssertEqual(["DO1YM", "DN9PKH", "DA0A", "DJ0SH/P"].map(avatarLetters), ["YM", "PK", "A", "SH"])
        XCTAssertEqual(avatarHue("DO1YM"), avatarHue("DO1YM"))
        let log = mergeHeard(log: [], heard: [Heard(call: "DO1YM", last: 100, conf: 0.9, cls: "E")], clearedUntil: 0) { Int($0 / 86400) }
        XCTAssertEqual(log.first?.cls, "E")
        XCTAssertEqual(heardFromJson(heardToJson(log)).first?.cls, "E")
    }

    func testListsKeepNamesAndHaveNoDoubles() {
        var list = withListed([], "DO1YM", name: "Yvonne")
        list = withListed(list, "DL1ABC")
        list = withListed(list, "DO1YM")                       // again, without a name: the known one stays
        XCTAssertEqual(list, [Listed(call: "DO1YM", name: "Yvonne"), Listed(call: "DL1ABC")])
        XCTAssertEqual(listedFromJson(listedToJson(list)), list)
        XCTAssertEqual(fillNames(list, heard: [Heard(call: "DL1ABC", last: 1, name: "Max"), Heard(call: "DO1YM", last: 1, name: "Other")]),
                       [Listed(call: "DO1YM", name: "Yvonne"), Listed(call: "DL1ABC", name: "Max")])
        XCTAssertEqual(withoutListed(list, "DO1YM"), [Listed(call: "DL1ABC")])
        XCTAssertEqual(listedFromJson("broken"), [])
    }

    func testWatchedStationsAreAnnouncedWhenHeardButNotTheSilentOnes() {
        let heard = [Heard(call: "DO1YM", last: 1000), Heard(call: "DL1ABC", last: 1000), Heard(call: "DK5XYZ", last: 1000), Heard(call: "DG3TUV", last: 700)]
        let watch: Set = ["DO1YM", "DL1ABC", "DG3TUV"]
        // DL1ABC is silent, DK5XYZ is not watched, DG3TUV was heard too long ago
        XCTAssertEqual(heardToAnnounce(heard, watch: watch, silent: ["DL1ABC"], announced: [:], now: 1010).map(\.call), ["DO1YM"])
        // announced ten minutes ago: not again; a quarter of an hour ago: again
        XCTAssertEqual(heardToAnnounce(heard, watch: watch, silent: ["DL1ABC"], announced: ["DO1YM": 400], now: 1010), [])
        XCTAssertEqual(heardToAnnounce(heard, watch: watch, silent: ["DL1ABC"], announced: ["DO1YM": 100], now: 1010).map(\.call), ["DO1YM"])
        XCTAssertEqual(timesFromJson(timesToJson(["DO1YM": 1000])), ["DO1YM": 1000])
    }
}
