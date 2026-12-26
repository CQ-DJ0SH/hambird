package de.hambird.app

import android.Manifest
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build

object Notifier {
    const val CHANNEL_CALLS = "calls"
    const val CHANNEL_LINK = "link"
    const val LINK_ID = 1

    fun channels(context: Context) {
        val nm = context.getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(NotificationChannel(CHANNEL_CALLS, context.getString(R.string.channel_calls), NotificationManager.IMPORTANCE_HIGH).apply {
            enableVibration(true)
            vibrationPattern = longArrayOf(0, 250, 150, 250, 150, 250)
        })
        nm.createNotificationChannel(NotificationChannel(CHANNEL_LINK, context.getString(R.string.channel_link), NotificationManager.IMPORTANCE_MIN))
    }

    private fun open(context: Context): PendingIntent = PendingIntent.getActivity(
        context, 0, Intent(context, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP), PendingIntent.FLAG_IMMUTABLE)

    fun link(context: Context, callSign: String): Notification = Notification.Builder(context, CHANNEL_LINK)
        .setSmallIcon(R.drawable.ic_chirp)
        .setContentTitle(context.getString(R.string.app_name))
        .setContentText(context.getString(R.string.link_running, shownCall(callSign)))
        .setContentIntent(open(context))
        .setOngoing(true)
        .build()

    /** A station on the watch list was heard. One notification per station; a later hearing replaces it. */
    fun heard(context: Context, h: Heard, repeater: String) {
        if (Build.VERSION.SDK_INT >= 33 && context.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) return
        val who = if (h.name.isNotEmpty()) "${shownCall(h.call)} (${h.name})" else shownCall(h.call)
        val n = Notification.Builder(context, CHANNEL_CALLS)
            .setSmallIcon(R.drawable.ic_chirp)
            .setContentTitle(context.getString(R.string.heard_title, who))
            .setContentText(if (repeater.isEmpty()) context.getString(R.string.heard_text) else context.getString(R.string.heard_text_on, shownCall(repeater)))
            .setWhen((h.last * 1000).toLong())
            .setShowWhen(true)
            .setContentIntent(open(context))
            .setAutoCancel(true)
            .build()
        context.getSystemService(NotificationManager::class.java).notify(("heard" + h.call).hashCode(), n)
    }

    fun call(context: Context, c: Call) {
        if (Build.VERSION.SDK_INT >= 33 && context.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) return
        val who = if (c.sourceName.isNotEmpty()) "${shownCall(c.source)} (${c.sourceName})" else shownCall(c.source)
        val n = Notification.Builder(context, CHANNEL_CALLS)
            .setSmallIcon(R.drawable.ic_chirp)
            .setContentTitle(if (c.test) context.getString(R.string.test_title) else context.getString(R.string.call_title, who))
            .setContentText(context.getString(if (c.test) R.string.test_text else R.string.call_text, shownCall(c.target)))
            .setWhen((c.ts * 1000).toLong())
            .setShowWhen(true)
            .setCategory(Notification.CATEGORY_CALL)
            .setContentIntent(open(context))
            .setAutoCancel(true)
            .build()
        // One notification per caller: a repeated call replaces the earlier one
        context.getSystemService(NotificationManager::class.java).notify(c.source.hashCode(), n)
    }
}
