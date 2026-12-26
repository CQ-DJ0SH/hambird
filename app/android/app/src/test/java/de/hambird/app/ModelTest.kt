package de.hambird.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class ModelTest {
    // Messages as the hub sends them
    private val hello = """{"t": "hello", "call": "DJ0SH", "name": "Jörg", "online": true, "listening": false,
        "calls": [{"ts": 900.0, "target": "DJ0SH", "source": "DL1ABC", "source_name": ""},
                  {"ts": 990.0, "target": "DJ0SH", "source": "DL3QRS", "source_name": "Anna"}],
        "heard": [{"call": "DL3QRS", "last": 990.0}]}"""

    @Test fun helloFillsTheFeedNewestCallFirst() {
        val feed = reduce(Feed(), parseEvent(hello)!!)
        assertTrue(feed.online)
        assertFalse(feed.listening)
        assertEquals(Call(990.0, "DJ0SH", "DL3QRS", "Anna"), feed.calls[0])
        assertEquals(listOf(Heard("DL3QRS", 990.0)), feed.heard)
    }

    @Test fun eventsUpdateTheFeed() {
        var feed = reduce(Feed(), parseEvent(hello)!!)
        assertEquals("", feed.repeater)
        val test = parseEvent("""{"t": "call", "ts": 5, "target": "DJ0SH", "source": "TEST", "source_name": "Dashboard", "test": true}""")
        assertTrue((test as Event.Incoming).call.test)
        assertFalse(feed.calls[0].test)
        feed = reduce(feed, parseEvent("""{"t": "status", "online": true, "listening": true, "repeater": "DB0SP"}""")!!)
        assertTrue(feed.listening)
        assertEquals("DB0SP", feed.repeater)
        feed = reduce(feed, parseEvent("""{"t": "call", "ts": 1000.0, "target": "DJ0SH", "source": "DB0SP", "source_name": ""}""")!!)
        assertEquals(listOf("DB0SP", "DL3QRS", "DL1ABC"), feed.calls.map { it.source })
        feed = reduce(feed, parseEvent("""{"t": "heard", "heard": [{"call": "DB0SP", "last": 1000.0}, {"call": "DL3QRS", "last": 990.0}]}""")!!)
        assertEquals(2, feed.heard.size)
        assertEquals(3, feed.calls.size)
        assertEquals(Feed(), reduce(feed, parseEvent("""{"t": "unknown"}""")!!))
    }

    @Test fun whatTheAppDoesNotKnowIsSkipped() {
        assertNull(parseEvent("not json"))
        assertNull(parseEvent("""{"t": "something new"}"""))
    }

    @Test fun newCallsAreOnlyTheNewerOnesOldestFirst() {
        val calls = reduce(Feed(), parseEvent(hello)!!).calls
        assertEquals(listOf("DL1ABC", "DL3QRS"), newCalls(calls, 0.0).map { it.source })
        assertEquals(listOf("DL3QRS"), newCalls(calls, 900.0).map { it.source })
        assertTrue(newCalls(calls, 990.0).isEmpty())
    }

    @Test fun callSigns() {
        assertEquals("DJ0SH", normaliseCallSign(" dj0sh "))
        assertEquals("9A1AA", normaliseCallSign("9a1aa"))
        assertNull(normaliseCallSign("DJ"))
        assertNull(normaliseCallSign("DJ0SH/P"))
        assertNull(normaliseCallSign("HELLO"))
    }

    @Test fun serverAddress() {
        assertEquals("https://svr.hambird.de", normaliseServer(""))
        assertEquals("https://svr.hambird.de", normaliseServer(" svr.hambird.de/ "))
        assertEquals("http://10.0.2.2:8470", normaliseServer("http://10.0.2.2:8470"))
        assertNull(normaliseServer("a b"))
        assertNull(normaliseServer("host/path"))
        assertEquals("wss://svr.hambird.de/ws/app", webSocketUrl("https://svr.hambird.de"))
        assertEquals("ws://10.0.2.2:8470/ws/app", webSocketUrl("http://10.0.2.2:8470"))
    }

    @Test fun callsKeptOnThePhone() {
        val old = Call(100.0, "DJ0SH", "DL1ABC", "")
        val test = Call(200.0, "DJ0SH", "TEST", "Dashboard", test = true)
        val fresh = Call(300.0, "DJ0SH", "DL3QRS", "Anna")
        // the hub sends what it still has; the phone adds what only it knows, without doubles
        assertEquals(listOf(fresh, test, old), mergeCalls(listOf(test, old), listOf(old, fresh), 0.0))
        // after clearing at 250 nothing older comes back, even if the hub sends it again
        assertEquals(listOf(fresh), mergeCalls(emptyList(), listOf(old, fresh), 250.0))
        assertEquals(listOf(fresh, test, old), callsFromJson(callsToJson(listOf(fresh, test, old))))
        assertEquals(emptyList<Call>(), callsFromJson("broken"))
    }

    private val day = { ts: Double -> Math.floorDiv(ts.toLong(), 86400L) }

    @Test fun singleCallsStayDeletedAndCallersAreGroupedPerDay() {
        val a1 = Call(100.0, "DJ0SH", "DL1ABC", "", conf = 0.8)
        val a2 = Call(200.0, "DJ0SH", "DL1ABC", "")
        val b = Call(150.0, "DJ0SH", "DL3QRS", "Anna")
        val next = Call(86500.0, "DJ0SH", "DL1ABC", "")
        assertEquals(listOf(a2, a1), mergeCalls(listOf(a1), listOf(a1, a2, b), 0.0, setOf(callKey(b))))
        val days = groupCalls(listOf(a1, a2, b, next), day)
        assertEquals(listOf(1L, 0L), days.map { it.first })
        // on day 0: DL1ABC called twice and last, so it is on top with a count of 2
        assertEquals(listOf("DL1ABC" to 2, "DL3QRS" to 1), days[1].second.map { it.newest.source to it.count })
        assertEquals(200.0, days[1].second[0].newest.ts, 0.0)
        assertEquals(0.8, callsFromJson(callsToJson(listOf(a1)))[0].conf, 0.0)
    }

    @Test fun heardCountsUpPerDayAndRemovedEntriesStayAway() {
        var log = mergeHeard(emptyList(), listOf(Heard("DL1ABC", 100.0, 0.9), Heard("DL3QRS", 90.0)), 0.0, day)
        assertEquals(listOf("DL1ABC", "DL3QRS"), log.map { it.call })
        log = mergeHeard(log, listOf(Heard("DL1ABC", 100.0), Heard("DL3QRS", 90.0)), 0.0, day)      // the same list again: nothing counts
        assertEquals(listOf(1, 1), log.map { it.count })
        log = mergeHeard(log, listOf(Heard("DL3QRS", 300.0, 0.7)), 0.0, day)                         // heard again: counted, on top
        assertEquals(HeardEntry("DL3QRS", 300.0, 2, conf = 0.7), log[0])
        log = log.map { if (it.call == "DL3QRS") it.copy(hidden = true) else it }                    // removed by the user
        log = mergeHeard(log, listOf(Heard("DL3QRS", 300.0)), 0.0, day)
        assertEquals(listOf("DL1ABC"), groupHeard(log, day).flatMap { it.second }.map { it.call })
        log = mergeHeard(log, listOf(Heard("DL3QRS", 400.0), Heard("DL1ABC", 86500.0)), 0.0, day)    // back with a fresh count; new day, new entry
        assertEquals(listOf(1L to listOf("DL1ABC" to 1), 0L to listOf("DL3QRS" to 1, "DL1ABC" to 1)),
            groupHeard(log, day).map { (d, e) -> d to e.map { it.call to it.count } })
        assertEquals(emptyList<HeardEntry>(), mergeHeard(emptyList(), listOf(Heard("DL1ABC", 100.0)), 100.0, day))   // cleared up to then
        assertEquals("E", mergeHeard(emptyList(), listOf(Heard("DO1YM", 100.0, 0.9, "E")), 0.0, day).first().cls)
        assertEquals(listOf("YM", "PK", "A", "SH"), listOf("DO1YM", "DN9PKH", "DA0A", "DJ0SH/P").map(::avatarLetters))
        assertEquals(avatarHue("DO1YM"), avatarHue("DO1YM"))
        assertEquals(log, heardFromJson(heardToJson(log)))
    }

    @Test fun zeroIsShownWithASlash() {
        assertEquals("DJØSH", shownCall("DJ0SH"))
        assertEquals("DBØSP", shownCall("DB0SP"))
        assertEquals("", shownCall(""))
    }

    @Test fun releaseOnGitHub() {
        val json = """[{"tag_name": "v1.0", "assets": []},
            {"tag_name": "app-v0.3", "draft": true, "assets": []},
            {"tag_name": "app-v0.2", "html_url": "https://example.org/r", "assets": [{"browser_download_url": "https://example.org/hambird-app.apk"}]}]"""
        assertEquals(Release("0.2", "https://example.org/hambird-app.apk"), parseRelease(json))
        assertNull(parseRelease("[]"))
        assertNull(parseRelease("not json"))
        assertTrue(isNewer("0.10", "0.9"))
        assertTrue(isNewer("1.0", "0.9.9"))
        assertFalse(isNewer("0.2", "0.2"))
        assertFalse(isNewer("0.1", "0.2"))
    }

    @Test fun listsKeepNamesAndHaveNoDoubles() {
        var list = withListed(emptyList(), "DO1YM", "Yvonne")
        list = withListed(list, "DL1ABC")
        list = withListed(list, "DO1YM")                       // again, without a name: the known one stays
        assertEquals(listOf(Listed("DO1YM", "Yvonne"), Listed("DL1ABC", "")), list)
        assertEquals(list, listedFromJson(listedToJson(list)))
        assertEquals(listOf(Listed("DO1YM", "Yvonne"), Listed("DL1ABC", "Max")), fillNames(list, listOf(Heard("DL1ABC", 1.0, name = "Max"), Heard("DO1YM", 1.0, name = "Other"))))
        assertEquals(listOf(Listed("DL1ABC", "")), withoutListed(list, "DO1YM"))
        assertEquals(emptyList<Listed>(), listedFromJson("broken"))
    }

    @Test fun watchedStationsAreAnnouncedWhenHeardButNotTheSilentOnes() {
        val heard = listOf(Heard("DO1YM", 1000.0), Heard("DL1ABC", 1000.0), Heard("DK5XYZ", 1000.0), Heard("DG3TUV", 700.0))
        val watch = setOf("DO1YM", "DL1ABC", "DG3TUV")
        // DL1ABC is silent, DK5XYZ is not watched, DG3TUV was heard too long ago
        assertEquals(listOf("DO1YM"), heardToAnnounce(heard, watch, setOf("DL1ABC"), emptyMap(), 1010.0).map { it.call })
        // announced ten minutes ago: not again; a quarter of an hour ago: again
        assertEquals(emptyList<Heard>(), heardToAnnounce(heard, watch, setOf("DL1ABC"), mapOf("DO1YM" to 400.0), 1010.0))
        assertEquals(listOf("DO1YM"), heardToAnnounce(heard, watch, setOf("DL1ABC"), mapOf("DO1YM" to 100.0), 1010.0).map { it.call })
        assertEquals(mapOf("DO1YM" to 1000.0), timesFromJson(timesToJson(mapOf("DO1YM" to 1000.0))))
    }
}
