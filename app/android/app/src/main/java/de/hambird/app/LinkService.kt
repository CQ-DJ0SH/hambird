package de.hambird.app

import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder

/** Foreground service: keeps the process and with it the WebSocket alive while the app is not in front. */
class LinkService : Service() {
    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        val store = Store(this)
        if (!store.registered || !store.notify) {
            stopSelf()
            return START_NOT_STICKY
        }
        Notifier.channels(this)
        val n = Notifier.link(this, store.callSign)
        if (Build.VERSION.SDK_INT >= 34) startForeground(Notifier.LINK_ID, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE)
        else startForeground(Notifier.LINK_ID, n)
        if (Link.state.value.link == LinkState.IDLE) Link.start(this)
        return START_STICKY
    }

    companion object {
        /** Starts or stops the service to match the settings. Call from the foreground only. */
        fun sync(context: Context) {
            val store = Store(context)
            val intent = Intent(context, LinkService::class.java)
            if (store.registered && store.notify) context.startForegroundService(intent) else context.stopService(intent)
        }
    }
}
