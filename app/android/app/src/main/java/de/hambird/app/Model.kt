// What the HamBird hub (svr.hambird.de) sends over /ws/app, and the checks on user input.
// No Android classes in here, so it runs in plain unit tests and maps 1:1 to a later iOS app.
package de.hambird.app

import org.json.JSONArray
import org.json.JSONObject

const val DEFAULT_SERVER = "https://svr.hambird.de"

/** test: sent from the dashboard to try the alert, not heard on the repeater. */
/** conf: how sure the recognition was, 0 to 1; 0 if the station did not say. */
data class Call(val ts: Double, val target: String, val source: String, val sourceName: String, val test: Boolean = false, val conf: Double = 0.0, val cls: String = "")

/** cls: the licence class from the register (A, E or N), empty if the station does not know it. */
data class Heard(val call: String, val last: Double, val conf: Double = 0.0, val cls: String = "", val name: String = "")

/** What the app knows from the hub. online: the station is connected; listening: it hears the repeater;
 *  repeater: the call sign of that repeater, empty if the station has not said. */
data class Feed(
    val online: Boolean = false,
    val listening: Boolean = false,
    val repeater: String = "",
    val frequency: String = "",          // of that repeater in MHz, as text; empty if the station has not said
    val calls: List<Call> = emptyList(),
    val heard: List<Heard> = emptyList(),
)

sealed class Event {
    data class Hello(val call: String, val name: String, val online: Boolean, val listening: Boolean, val repeater: String, val frequency: String, val calls: List<Call>, val heard: List<Heard>) : Event()
    data class Status(val online: Boolean, val listening: Boolean, val repeater: String, val frequency: String) : Event()
    data class HeardList(val heard: List<Heard>) : Event()
    data class Incoming(val call: Call) : Event()
    /** The hub does not know the token (any more): the app has to register again. */
    object Unknown : Event()
}

private fun call(o: JSONObject) = Call(o.optDouble("ts", 0.0), o.optString("target"), o.optString("source"), o.optString("source_name"), o.optBoolean("test"), o.optDouble("conf", 0.0), o.optString("cls"))

private fun <T> list(a: JSONArray?, item: (JSONObject) -> T): List<T> = (0 until (a?.length() ?: 0)).map { item(a!!.getJSONObject(it)) }

private fun heard(a: JSONArray?) = list(a) { Heard(it.optString("call"), it.optDouble("last", 0.0), it.optDouble("conf", 0.0), it.optString("cls"), it.optString("name")) }

/** One message of the hub; null for anything the app does not know. */
fun parseEvent(json: String): Event? {
    val o = try { JSONObject(json) } catch (e: Exception) { return null }
    return when (o.optString("t")) {
        "hello" -> Event.Hello(o.optString("call"), o.optString("name"), o.optBoolean("online"), o.optBoolean("listening"), o.optString("repeater"), o.optString("frequency"),
            list(o.optJSONArray("calls"), ::call), heard(o.optJSONArray("heard")))
        "status" -> Event.Status(o.optBoolean("online"), o.optBoolean("listening"), o.optString("repeater"), o.optString("frequency"))
        "heard" -> Event.HeardList(heard(o.optJSONArray("heard")))
        "call" -> Event.Incoming(call(o))
        "unknown" -> Event.Unknown
        else -> null
    }
}

fun reduce(feed: Feed, e: Event): Feed = when (e) {
    is Event.Hello -> Feed(e.online, e.listening, e.repeater, e.frequency, e.calls.sortedByDescending { it.ts }, e.heard)
    is Event.Status -> feed.copy(online = e.online, listening = e.listening, repeater = e.repeater, frequency = e.frequency)
    is Event.HeardList -> feed.copy(heard = e.heard)
    is Event.Incoming -> feed.copy(calls = (listOf(e.call) + feed.calls).take(50))
    Event.Unknown -> Feed()
}

/** Ordinary amateur radio call signs: prefix, digit, suffix. The same rule as on the hub. */
private val CALL_SIGN = Regex("^(?:[A-Z]{1,2}|[0-9][A-Z]|[A-Z][0-9])[0-9][A-Z]{1,4}$")

fun normaliseCallSign(input: String): String? {
    val c = input.trim().uppercase()
    return if (c.length in 3..9 && CALL_SIGN.matches(c)) c else null
}

/** "svr.hambird.de" or a full URL -> "https://svr.hambird.de"; empty -> the default; null if it is not an address. */
fun normaliseServer(input: String): String? {
    var s = input.trim().trimEnd('/')
    if (s.isEmpty()) return DEFAULT_SERVER
    if (s.any { it.isWhitespace() }) return null
    if (!s.startsWith("http://") && !s.startsWith("https://")) s = "https://$s"
    val host = s.substringAfter("://")
    return if (host.isEmpty() || host.startsWith(":") || host.contains("/")) null else s
}

fun webSocketUrl(server: String): String = server.replaceFirst("http", "ws") + "/ws/app"

/** The calls that came after the last one already shown, oldest first. */
fun newCalls(calls: List<Call>, lastSeen: Double): List<Call> = calls.filter { it.ts > lastSeen }.sortedBy { it.ts }

/** A call sign as it is shown: the zero with a slash, as hams write it. Only for display. */
fun shownCall(call: String): String = call.replace('0', 'Ø')

const val CALLS_KEPT = 200
const val HEARD_KEPT = 400

fun callKey(c: Call): String = "${c.ts}|${c.target}|${c.source}"

/** The list kept on the phone: what was stored plus what the hub sent, without doubles, without the
 *  calls the user removed (one by one, or all up to the moment the list was cleared), newest first. */
fun mergeCalls(stored: List<Call>, fromHub: List<Call>, clearedUntil: Double, deleted: Set<String> = emptySet()): List<Call> =
    (fromHub + stored).filter { it.ts > clearedUntil && callKey(it) !in deleted }.distinctBy { callKey(it) }
        .sortedByDescending { it.ts }.take(CALLS_KEPT)

fun callsToJson(calls: List<Call>): String = JSONArray().apply {
    calls.forEach { put(JSONObject().put("ts", it.ts).put("target", it.target).put("source", it.source).put("source_name", it.sourceName).put("test", it.test).put("conf", it.conf).put("cls", it.cls)) }
}.toString()

fun callsFromJson(json: String): List<Call> = try { list(JSONArray(json), ::call) } catch (e: Exception) { emptyList() }

/** One call sign heard on one day. count: how often that day; hidden: removed by the user, kept so
 *  that the same hearing does not come back with the next list of the hub. */
data class HeardEntry(val call: String, val last: Double, val count: Int = 1, val hidden: Boolean = false, val conf: Double = 0.0, val cls: String = "", val name: String = "")

/** The letters in the round field of a heard station: the first two of the suffix (DO1YM: YM). The
 *  app does not know the names of the stations heard, so it cannot show initials. */
fun avatarLetters(call: String): String = call.substringBefore('/').let { c ->
    val digit = c.indexOfLast { it.isDigit() }
    (if (digit >= 0 && digit < c.length - 1) c.substring(digit + 1) else c).take(2)
}

/** The hue (0 to 359) of that field: always the same for one call sign, spread over the colours. */
fun avatarHue(call: String): Int = call.fold(7) { h, ch -> (h * 31 + ch.code) % 360 }

/** Adds what the hub says it heard to the log on the phone. A call sign heard again on the same day
 *  counts up and moves to the top; on another day it gets a new entry. dayOf: the local day of a time. */
fun mergeHeard(log: List<HeardEntry>, heard: List<Heard>, clearedUntil: Double, dayOf: (Double) -> Long): List<HeardEntry> {
    val out = log.toMutableList()
    for (h in heard) {
        if (h.last <= clearedUntil || h.call.isEmpty()) continue
        val i = out.indexOfFirst { it.call == h.call && dayOf(it.last) == dayOf(h.last) }
        if (i < 0) out.add(HeardEntry(h.call, h.last, conf = h.conf, cls = h.cls, name = h.name))
        else if (h.last > out[i].last) out[i] = HeardEntry(h.call, h.last, if (out[i].hidden) 1 else out[i].count + 1, conf = h.conf, cls = h.cls.ifEmpty { out[i].cls }, name = h.name.ifEmpty { out[i].name })
        // the same hearing again: only what the entry does not know yet (class, name) is filled in
        else out[i] = out[i].copy(cls = out[i].cls.ifEmpty { h.cls }, name = out[i].name.ifEmpty { h.name })
    }
    return out.sortedByDescending { it.last }.take(HEARD_KEPT)
}

fun heardToJson(log: List<HeardEntry>): String = JSONArray().apply {
    log.forEach { put(JSONObject().put("call", it.call).put("last", it.last).put("count", it.count).put("hidden", it.hidden).put("conf", it.conf).put("cls", it.cls).put("name", it.name)) }
}.toString()

fun heardFromJson(json: String): List<HeardEntry> = try {
    list(JSONArray(json)) { HeardEntry(it.optString("call"), it.optDouble("last", 0.0), it.optInt("count", 1), it.optBoolean("hidden"), it.optDouble("conf", 0.0), it.optString("cls"), it.optString("name")) }
} catch (e: Exception) { emptyList() }

/** Calls of one caller on one day, shown as one row: the newest, how many, and the keys to remove them. */
data class CallGroup(val newest: Call, val count: Int, val keys: List<String>)

/** For the list: days newest first, in each day one row per caller with the latest call on top. */
fun groupCalls(calls: List<Call>, dayOf: (Double) -> Long): List<Pair<Long, List<CallGroup>>> =
    calls.sortedByDescending { it.ts }.groupBy { dayOf(it.ts) }.map { (day, ofDay) ->
        day to ofDay.groupBy { it.source to it.test }.values.map { CallGroup(it.first(), it.size, it.map(::callKey)) }
    }

fun groupHeard(log: List<HeardEntry>, dayOf: (Double) -> Long): List<Pair<Long, List<HeardEntry>>> =
    log.filter { !it.hidden }.sortedByDescending { it.last }.groupBy { dayOf(it.last) }.toList()

/** A release of the app on GitHub: version from a tag like "app-v0.2", and where to get the APK. */
data class Release(val version: String, val url: String)

/** The newest release of the app in the list GitHub returns for the repository; null if there is none. */
fun parseRelease(json: String): Release? = try {
    list(JSONArray(json)) { it }.firstOrNull { it.optString("tag_name").startsWith("app-v") && !it.optBoolean("draft") && !it.optBoolean("prerelease") }?.let { r ->
        val apk = list(r.optJSONArray("assets")) { it.optString("browser_download_url") }.firstOrNull { it.endsWith(".apk") }
        Release(r.optString("tag_name").removePrefix("app-v"), apk ?: r.optString("html_url"))
    }
} catch (e: Exception) { null }

/** "0.10" is newer than "0.9": compared number by number. */
fun isNewer(candidate: String, installed: String): Boolean {
    val a = candidate.split(".").map { it.toIntOrNull() ?: 0 }
    val b = installed.split(".").map { it.toIntOrNull() ?: 0 }
    for (i in 0 until maxOf(a.size, b.size)) {
        val x = a.getOrElse(i) { 0 }
        val y = b.getOrElse(i) { 0 }
        if (x != y) return x > y
    }
    return false
}

/** A call sign on one of the two lists of the "Notify" tab, with the first name if it is known. The
 *  lists live on the phone only: "watch" also alerts when the station is merely heard, "silent" never alerts. */
data class Listed(val call: String, val name: String = "")

fun listedToJson(list: List<Listed>): String = JSONArray().apply {
    list.forEach { put(JSONObject().put("call", it.call).put("name", it.name)) }
}.toString()

fun listedFromJson(json: String): List<Listed> = try {
    list(JSONArray(json)) { Listed(it.optString("call"), it.optString("name")) }.filter { it.call.isNotEmpty() }
} catch (e: Exception) { emptyList() }

/** The list with this call sign on top; a name already known is kept when none is given. */
fun withListed(list: List<Listed>, call: String, name: String = ""): List<Listed> =
    listOf(Listed(call, name.ifEmpty { list.firstOrNull { it.call == call }?.name ?: "" })) + list.filter { it.call != call }

fun withoutListed(list: List<Listed>, call: String): List<Listed> = list.filter { it.call != call }

/** Fills in the names the stations heard came with, where a list has none yet. */
fun fillNames(list: List<Listed>, heard: List<Heard>): List<Listed> {
    val names = heard.filter { it.name.isNotEmpty() }.associate { it.call to it.name }
    return list.map { if (it.name.isEmpty() && it.call in names) it.copy(name = names.getValue(it.call)) else it }
}

const val HEARD_ALERT_FRESH_S = 120.0       // older hearings were missed while offline: no alarm
const val HEARD_ALERT_REPEAT_S = 900.0      // a station that keeps talking is announced once per quarter of an hour

/** The stations heard that are to be announced now: on the watch list, not silent, heard just now and
 *  not announced within the last quarter of an hour. announced: call sign -> the hearing announced last. */
fun heardToAnnounce(heard: List<Heard>, watch: Set<String>, silent: Set<String>, announced: Map<String, Double>, now: Double): List<Heard> =
    heard.filter { it.call in watch && it.call !in silent && now - it.last < HEARD_ALERT_FRESH_S &&
        it.last - (announced[it.call] ?: 0.0) >= HEARD_ALERT_REPEAT_S }

fun timesToJson(times: Map<String, Double>): String = JSONObject().apply { times.forEach { (k, v) -> put(k, v) } }.toString()

fun timesFromJson(json: String): Map<String, Double> = try {
    JSONObject(json).let { o -> o.keys().asSequence().associateWith { o.optDouble(it, 0.0) } }
} catch (e: Exception) { emptyMap() }
