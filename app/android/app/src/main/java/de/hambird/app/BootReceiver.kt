package de.hambird.app

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent

/** After the phone has restarted: brings the link back up in the background, so calls arrive without
 *  the app being opened first. Only if a call sign is registered, notifications are on and the switch
 *  "start after a restart" in the settings is on. Android sends this once the phone has been unlocked. */
class BootReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action != Intent.ACTION_BOOT_COMPLETED) return
        val store = Store(context)
        if (!store.registered || !store.notify || !store.autostart) return
        // a refusal of the system must not take the process down: the link then starts when the app is opened
        try { context.startForegroundService(Intent(context, LinkService::class.java)) } catch (e: Exception) { }
    }
}
