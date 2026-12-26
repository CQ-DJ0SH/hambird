package de.hambird.app

import android.content.Context

/** Settings of the app, kept in its private storage. */
class Store(context: Context) {
    private val p = context.applicationContext.getSharedPreferences("hambird", Context.MODE_PRIVATE)

    var server: String
        get() = p.getString("hub", DEFAULT_SERVER) ?: DEFAULT_SERVER
        set(v) = p.edit().putString("hub", v).apply()
    var callSign: String
        get() = p.getString("callsign", "") ?: ""
        set(v) = p.edit().putString("callsign", v).apply()
    /** First name of the holder of the call sign, as the hub knows it from the register. */
    var name: String
        get() = p.getString("name", "") ?: ""
        set(v) = p.edit().putString("name", v).apply()
    /** Issued by the hub at registration; identifies this phone there. Empty: not registered. */
    var token: String
        get() = p.getString("token", "") ?: ""
        set(v) = p.edit().putString("token", v).apply()
    var notify: Boolean
        get() = p.getBoolean("notify", true)
        set(v) = p.edit().putBoolean("notify", v).apply()
    /** Start the background link by itself after the phone has restarted. */
    var autostart: Boolean
        get() = p.getBoolean("autostart", true)
        set(v) = p.edit().putBoolean("autostart", v).apply()
    /** Time stamp of the newest call already announced, so a reconnect does not announce it again. */
    var lastSeen: Double
        get() = Double.fromBits(p.getLong("last_seen", 0.0.toBits()))
        set(v) = p.edit().putLong("last_seen", v.toBits()).apply()

    /** The calls received, kept on the phone so they are still there after a restart. */
    var calls: List<Call>
        get() = callsFromJson(p.getString("calls", "[]") ?: "[]")
        set(v) = p.edit().putString("calls", callsToJson(v)).apply()
    /** Set when the user clears the list: calls up to this time stay away, also when the hub sends them again. */
    var clearedUntil: Double
        get() = Double.fromBits(p.getLong("cleared_until", 0.0.toBits()))
        set(v) = p.edit().putLong("cleared_until", v.toBits()).apply()

    /** Keys of single calls the user removed; the hub may send them again for 24 hours. */
    var deletedCalls: Set<String>
        get() = p.getStringSet("deleted_calls", emptySet())?.toSet() ?: emptySet()
        set(v) = p.edit().putStringSet("deleted_calls", v).apply()
    /** The call signs heard, per day and with a count, kept on the phone. */
    var heardLog: List<HeardEntry>
        get() = heardFromJson(p.getString("heard", "[]") ?: "[]")
        set(v) = p.edit().putString("heard", heardToJson(v)).apply()
    var heardClearedUntil: Double
        get() = Double.fromBits(p.getLong("heard_cleared_until", 0.0.toBits()))
        set(v) = p.edit().putLong("heard_cleared_until", v.toBits()).apply()

    /** The two lists of the "Notify" tab; they stay when the registration changes. */
    var watch: List<Listed>
        get() = listedFromJson(p.getString("watch", "[]") ?: "[]")
        set(v) = p.edit().putString("watch", listedToJson(v)).apply()
    var silent: List<Listed>
        get() = listedFromJson(p.getString("silent", "[]") ?: "[]")
        set(v) = p.edit().putString("silent", listedToJson(v)).apply()
    /** For the watched stations the hearing that was announced last, so it is not announced again at once. */
    var heardAnnounced: Map<String, Double>
        get() = timesFromJson(p.getString("heard_announced", "{}") ?: "{}")
        set(v) = p.edit().putString("heard_announced", timesToJson(v)).apply()

    val registered get() = token.isNotEmpty() && callSign.isNotEmpty()
}
