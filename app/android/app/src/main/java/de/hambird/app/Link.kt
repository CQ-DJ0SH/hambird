package de.hambird.app

import android.content.Context
import android.os.Handler
import android.os.Looper
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import okhttp3.Call as HttpCall
import okhttp3.Callback
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import org.json.JSONObject
import java.io.IOException
import java.security.KeyStore
import javax.net.ssl.KeyManagerFactory
import javax.net.ssl.SSLContext
import javax.net.ssl.TrustManagerFactory
import javax.net.ssl.X509TrustManager
import java.util.concurrent.TimeUnit

enum class LinkState { IDLE, CONNECTING, CONNECTED, OFFLINE }

/** The two lists of the "Notify" tab as the screens show them. */
data class AlertLists(val watch: List<Listed> = emptyList(), val silent: List<Listed> = emptyList()) {
    val watched get() = watch.map { it.call }.toSet()
    val muted get() = silent.map { it.call }.toSet()
}

data class UiState(val link: LinkState = LinkState.IDLE, val feed: Feed = Feed(), val heardLog: List<HeardEntry> = emptyList())

/** The local day a time falls on, as a number that grows by one each day. */
fun localDay(ts: Double): Long {
    val ms = (ts * 1000).toLong()
    return Math.floorDiv(ms + java.util.TimeZone.getDefault().getOffset(ms), 86_400_000L)
}

/** Why a registration failed, for the message in the settings. */
enum class RegisterError { INVALID, NOT_LISTED, LIMIT, TOO_MANY, OUTDATED, NETWORK }

/** The one connection to the HamBird hub: a WebSocket that is reopened whenever it drops. */
object Link {
    private var http: OkHttpClient? = null
    private const val CERT_PASSWORD = "hambird-app"     // not a secret: the file is what counts, and it is not in the repository

    /** The HTTP client. If the build carries res/raw/app_cert.p12, the app shows that certificate
     *  to the hub, which lets only apps with it register and connect. Without the file: no certificate. */
    private fun client(context: Context): OkHttpClient = http ?: run {
        val b = OkHttpClient.Builder().pingInterval(25, TimeUnit.SECONDS).connectTimeout(10, TimeUnit.SECONDS)
        try {
            val id = context.resources.getIdentifier("app_cert", "raw", context.packageName)
            if (id != 0) {
                val keys = KeyStore.getInstance("PKCS12")
                context.resources.openRawResource(id).use { keys.load(it, CERT_PASSWORD.toCharArray()) }
                val kmf = KeyManagerFactory.getInstance(KeyManagerFactory.getDefaultAlgorithm()).apply { init(keys, CERT_PASSWORD.toCharArray()) }
                val tmf = TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm()).apply { init(null as KeyStore?) }
                val trust = tmf.trustManagers.first { it is X509TrustManager } as X509TrustManager     // servers are checked as usual
                val tls = SSLContext.getInstance("TLS").apply { init(kmf.keyManagers, arrayOf(trust), null) }
                b.sslSocketFactory(tls.socketFactory, trust)
            }
        } catch (e: Exception) {
            // a broken certificate file must not stop the app: it then connects without one
        }
        b.build().also { http = it }
    }
    private val main = Handler(Looper.getMainLooper())
    private val json = "application/json".toMediaType()
    private val _state = MutableStateFlow(UiState())
    val state: StateFlow<UiState> = _state

    private val _lists = MutableStateFlow(AlertLists())
    val lists: StateFlow<AlertLists> = _lists

    private fun saveLists(context: Context, next: AlertLists) {
        val store = Store(context)
        store.watch = next.watch; store.silent = next.silent
        _lists.value = next
    }

    /** Puts a call sign on the watch list ("notify when heard") or takes it off. A call sign is on one
     *  list at most: going onto one takes it off the other. */
    fun setWatched(context: Context, call: String, on: Boolean, name: String = "") = _lists.value.let { l ->
        saveLists(context, if (on) AlertLists(withListed(l.watch, call, name.ifEmpty { l.silent.firstOrNull { it.call == call }?.name ?: "" }), withoutListed(l.silent, call))
            else l.copy(watch = withoutListed(l.watch, call)))
    }

    /** Puts a call sign on the silent list (never notify) or takes it off. */
    fun setSilent(context: Context, call: String, on: Boolean, name: String = "") = _lists.value.let { l ->
        saveLists(context, if (on) AlertLists(withoutListed(l.watch, call), withListed(l.silent, call, name.ifEmpty { l.watch.firstOrNull { it.call == call }?.name ?: "" }))
            else l.copy(silent = withoutListed(l.silent, call)))
    }

    /** A tap on the bell of a station switches "notify when heard" on or off. A station on the silent list
     *  (entered in the Stations tab) is taken off it. */
    fun cycleBell(context: Context, call: String, name: String) = when (call) {
        in _lists.value.watched -> setWatched(context, call, false)
        in _lists.value.muted -> setSilent(context, call, false)
        else -> setWatched(context, call, true, name)
    }

    /** The name the app already has for a call sign, from the stations heard and the calls. */
    fun knownName(call: String): String = _state.value.heardLog.firstOrNull { it.call == call && it.name.isNotEmpty() }?.name
        ?: _state.value.feed.calls.firstOrNull { it.source == call && it.sourceName.isNotEmpty() }?.sourceName ?: ""

    /** Asks the hub for the name that goes with a call sign and writes it into the lists. The hub asks
     *  the station's register and keeps nothing. No answer: the entry stays without a name for now. */
    fun fetchName(context: Context, call: String) {
        val store = Store(context)
        if (!store.registered) return
        post(context, store.server, "/api/name", JSONObject().put("token", store.token).put("call", call)) { code, text ->
            val name = if (code == 200) try { JSONObject(text).optString("name") } catch (e: Exception) { "" } else ""
            if (name.isEmpty()) return@post
            val fill = { list: List<Listed> -> list.map { if (it.call == call) it.copy(name = name) else it } }
            saveLists(context, AlertLists(fill(_lists.value.watch), fill(_lists.value.silent)))
        }
    }

    private var socket: WebSocket? = null
    private var generation = 0
    private var appContext: Context? = null

    private fun post(context: Context, server: String, path: String, body: JSONObject, done: (Int, String) -> Unit) {
        val request = try {
            Request.Builder().url(server + path).post(body.toString().toRequestBody(json)).build()
        } catch (e: IllegalArgumentException) {
            return done(0, "")
        }
        client(context).newCall(request).enqueue(object : Callback {
            override fun onFailure(call: HttpCall, e: IOException) = main.post { done(0, "") }.let {}
            override fun onResponse(call: HttpCall, response: Response) {
                val text = response.use { it.body?.string() ?: "" }
                main.post { done(response.code, text) }
            }
        })
    }

    /** Registers the call sign at the hub. On success the token is stored and the link starts. */
    fun register(context: Context, server: String, callSign: String, done: (RegisterError?) -> Unit) {
        val store = Store(context)
        post(context, server, "/api/register", JSONObject().put("call", callSign)) { code, text ->
            val answer = if (code == 201) try { JSONObject(text) } catch (e: Exception) { null } else null
            val token = answer?.optString("token") ?: ""
            when {
                token.isNotEmpty() -> {
                    if (store.registered) post(context, store.server, "/api/unregister", JSONObject().put("token", store.token)) { _, _ -> }
                    store.server = server; store.callSign = callSign; store.name = answer?.optString("name") ?: ""; store.token = token; store.lastSeen = 0.0
                    wipe(store)
                    _state.value = UiState()
                    start(context)
                    done(null)
                }
                code == 400 || code == 422 -> done(RegisterError.INVALID)
                code == 403 -> done(RegisterError.NOT_LISTED)
                code == 409 -> done(RegisterError.LIMIT)
                code == 426 -> done(RegisterError.OUTDATED)      // the hub wants the certificate of a current app
                code == 429 -> done(RegisterError.TOO_MANY)
                else -> done(RegisterError.NETWORK)
            }
        }
    }

    /** Removes the registration at the hub and on this phone. */
    fun unregister(context: Context) {
        val store = Store(context)
        if (store.registered) post(context, store.server, "/api/unregister", JSONObject().put("token", store.token)) { _, _ -> }
        store.token = ""
        wipe(store)
        stop()
        _state.value = UiState()
    }

    private fun wipe(store: Store) {
        store.calls = emptyList(); store.clearedUntil = 0.0; store.deletedCalls = emptySet()
        store.heardLog = emptyList(); store.heardClearedUntil = 0.0
    }

    /** Removes single calls from this phone; they stay away when the hub sends them again. */
    fun deleteCalls(context: Context, keys: List<String>) {
        val store = Store(context)
        val now = System.currentTimeMillis() / 1000.0
        // the hub keeps calls for 24 hours: keys older than two days are no longer needed
        store.deletedCalls = (store.deletedCalls + keys).filter { (it.substringBefore("|").toDoubleOrNull() ?: 0.0) > now - 2 * 86400 }.toSet()
        val left = _state.value.feed.calls.filter { callKey(it) !in keys }
        store.calls = left
        _state.value = _state.value.copy(feed = _state.value.feed.copy(calls = left))
    }

    /** Removes one call sign of one day from the list of stations heard. */
    fun deleteHeard(context: Context, entry: HeardEntry) {
        val log = _state.value.heardLog.map { if (it.call == entry.call && it.last == entry.last) it.copy(hidden = true) else it }
        Store(context).heardLog = log
        _state.value = _state.value.copy(heardLog = log)
    }

    fun clearHeard(context: Context) {
        val store = Store(context)
        store.heardClearedUntil = maxOf(System.currentTimeMillis() / 1000.0, _state.value.heardLog.maxOfOrNull { it.last } ?: 0.0)
        store.heardLog = emptyList()
        _state.value = _state.value.copy(heardLog = emptyList())
    }

    /** Empties the list of calls on this phone. Calls the hub still has do not come back. */
    fun clearCalls(context: Context) {
        val store = Store(context)
        store.clearedUntil = maxOf(System.currentTimeMillis() / 1000.0, _state.value.feed.calls.maxOfOrNull { it.ts } ?: 0.0)
        store.calls = emptyList()
        _state.value = _state.value.copy(feed = _state.value.feed.copy(calls = emptyList()))
    }

    /** (Re)connects with the current settings. */
    fun start(context: Context) {
        appContext = context.applicationContext
        val store = Store(context)
        stop()
        _lists.value = AlertLists(store.watch, store.silent)
        if (store.registered && _state.value.feed.calls.isEmpty() && _state.value.heardLog.isEmpty())      // shown at once, before the hub answers
            _state.value = _state.value.copy(feed = _state.value.feed.copy(calls = store.calls), heardLog = store.heardLog)
        if (store.registered) open(store, ++generation)
    }

    fun stop() {
        generation++
        socket?.cancel()
        socket = null
        main.removeCallbacksAndMessages(null)
        _state.value = _state.value.copy(link = LinkState.IDLE)
    }

    private fun open(s: Store, gen: Int) {
        _state.value = _state.value.copy(link = LinkState.CONNECTING)
        val request = try {
            Request.Builder().url(webSocketUrl(s.server)).build()
        } catch (e: IllegalArgumentException) {
            _state.value = UiState(LinkState.OFFLINE)
            return
        }
        socket = client(appContext ?: return).newWebSocket(request, object : WebSocketListener() {
            override fun onOpen(webSocket: WebSocket, response: Response) {
                webSocket.send(JSONObject().put("token", s.token).toString())
            }

            override fun onMessage(webSocket: WebSocket, text: String) {
                val event = parseEvent(text) ?: return
                main.post { if (gen == generation) take(s, event) }
            }

            override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) = retry(s, gen)
            override fun onClosed(webSocket: WebSocket, code: Int, reason: String) = retry(s, gen)
        })
    }

    private fun take(s: Store, event: Event) {
        if (event is Event.Unknown) {          // registration removed at the hub
            s.token = ""
            stop()
            _state.value = UiState()
            appContext?.let { LinkService.sync(it) }
            return
        }
        if (event is Event.Hello) s.name = event.name
        val before = _state.value.feed
        var feed = reduce(before, event)
        if (event is Event.Hello || event is Event.Incoming) {      // the phone keeps its own list; the hub only adds to it
            feed = feed.copy(calls = mergeCalls(if (event is Event.Hello) s.calls else before.calls, feed.calls, s.clearedUntil, s.deletedCalls))
            s.calls = feed.calls
        }
        var heardLog = _state.value.heardLog
        if (event is Event.Hello || event is Event.HeardList) {
            heardLog = mergeHeard(if (event is Event.Hello) s.heardLog else heardLog, feed.heard, s.heardClearedUntil, ::localDay)
            s.heardLog = heardLog
        }
        _state.value = UiState(LinkState.CONNECTED, feed, heardLog)
        val context = appContext ?: return
        val now = System.currentTimeMillis() / 1000.0
        val lists = _lists.value
        if (event is Event.Hello || event is Event.HeardList) {
            // names the stations heard came with fill the gaps in the two lists
            val named = AlertLists(fillNames(lists.watch, feed.heard), fillNames(lists.silent, feed.heard))
            if (named != lists) saveLists(context, named)
            // a watched station was heard: announce it, but not our own voice and not over and over
            val announced = s.heardAnnounced
            val due = heardToAnnounce(feed.heard, lists.watched - s.callSign, lists.muted, announced, now)
            if (due.isNotEmpty()) {
                s.heardAnnounced = (announced + due.associate { it.call to it.last }).filterKeys { it in lists.watched }
                if (s.notify) due.forEach { Notifier.heard(context, it, feed.repeater) }
            }
        }
        val fresh = newCalls(feed.calls, s.lastSeen)
        if (fresh.isEmpty()) return
        s.lastSeen = fresh.last().ts
        // Calls older than two minutes were missed while offline: listed in the app, but no alarm.
        // A caller on the silent list is listed as well, without an alarm.
        if (s.notify) fresh.filter { now - it.ts < 120 && it.source !in lists.muted }.forEach { Notifier.call(context, it) }
    }

    /** Asks GitHub for the newest release of the app. Runs only when the user asks for it; nothing
     *  about the phone or the user is sent. done: the release, or null if the answer could not be read. */
    fun checkUpdate(done: (Release?) -> Unit) {
        val request = Request.Builder().url("https://api.github.com/repos/CQ-DJ0SH/hambird/releases?per_page=30")
            .header("Accept", "application/vnd.github+json").build()
        OkHttpClient.Builder().connectTimeout(10, TimeUnit.SECONDS).build().newCall(request).enqueue(object : Callback {
            override fun onFailure(call: HttpCall, e: IOException) = main.post { done(null) }.let {}
            override fun onResponse(call: HttpCall, response: Response) {
                val ok = response.isSuccessful
                val text = response.use { it.body?.string() ?: "" }
                // an answer without a release of the app means: nothing newer than what is installed
                main.post { done(if (ok) parseRelease(text) ?: Release("0", "") else null) }
            }
        })
    }

    private fun retry(s: Store, gen: Int) {
        main.post {
            if (gen != generation) return@post
            _state.value = _state.value.copy(link = LinkState.OFFLINE, feed = _state.value.feed.copy(online = false, listening = false, repeater = "", frequency = ""))
            main.postDelayed({ if (gen == generation) open(s, gen) }, 5000)
        }
    }
}
