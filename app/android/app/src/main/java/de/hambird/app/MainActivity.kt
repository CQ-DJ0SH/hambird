package de.hambird.app

import android.Manifest
import android.annotation.SuppressLint
import android.app.LocaleManager
import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.LocaleList
import android.os.PowerManager
import android.provider.Settings as SystemSettings
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.isImeVisible
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.requiredSize
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.wrapContentSize
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.List
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Person
import androidx.compose.material.icons.filled.Info
import androidx.compose.material.icons.filled.Notifications
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.SwipeToDismissBox
import androidx.compose.material3.SwipeToDismissBoxValue
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.material3.rememberSwipeToDismissBoxState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.rotate
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ColorFilter
import androidx.compose.ui.graphics.Shadow
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.LifecycleResumeEffect
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import java.text.DateFormat
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

// Same colours as the server dashboard
private val Light = lightColorScheme(
    primary = Color(0xFF3D454E), onPrimary = Color.White, secondary = Color(0xFFA85A07),
    background = Color(0xFFE9EAE6), onBackground = Color(0xFF1B2026),
    surface = Color(0xFFFBFBF9), onSurface = Color(0xFF1B2026), surfaceVariant = Color(0xFFF1F2EE),
    onSurfaceVariant = Color(0xFF6D7680), outline = Color(0xFFD5D8D2), error = Color(0xFFC8102E))
private val Dark = darkColorScheme(
    primary = Color(0xFFC2C8CD), onPrimary = Color(0xFF16181B), secondary = Color(0xFFF7B267),
    background = Color(0xFF121416), onBackground = Color(0xFFE8EDF3),
    surface = Color(0xFF1B1E21), onSurface = Color(0xFFE8EDF3), surfaceVariant = Color(0xFF23272B),
    onSurfaceVariant = Color(0xFF8E969E), outline = Color(0xFF30353A), error = Color(0xFFFF6F7D))
private val Header = Color(0xFF23282E)
private val Accent = Color(0xFFE8821E)
private val Paper = Color(0xFFE7E8E3)       // the light grey of the e-ink display

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        // Draw behind the system bars: the header colour runs up under the status bar, and the
        // bar with the tabs reaches down behind the navigation bar of Android
        enableEdgeToEdge(
            statusBarStyle = SystemBarStyle.dark(android.graphics.Color.TRANSPARENT),
            navigationBarStyle = SystemBarStyle.auto(android.graphics.Color.TRANSPARENT, android.graphics.Color.TRANSPARENT))
        super.onCreate(savedInstanceState)
        Notifier.channels(this)
        Link.start(this)
        LinkService.sync(this)
        setContent {
            MaterialTheme(colorScheme = if (isSystemInDarkTheme()) Dark else Light) { App() }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun App() {
    val context = LocalContext.current
    val store = remember { Store(context) }
    val ui by Link.state.collectAsStateWithLifecycle()
    var tab by rememberSaveable { mutableIntStateOf(if (store.registered) 0 else 3) }

    // Android 13 and later ask for the notification permission at run time
    val ask = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) {}
    LaunchedEffect(Unit) { if (Build.VERSION.SDK_INT >= 33 && store.notify) ask.launch(Manifest.permission.POST_NOTIFICATIONS) }

    Surface(color = MaterialTheme.colorScheme.background, modifier = Modifier.fillMaxSize()) {
        // while the keyboard is open the page ends above it and the tab bar makes room for the page
        val typing = WindowInsets.isImeVisible
        Column(Modifier.background(Header).statusBarsPadding().background(MaterialTheme.colorScheme.background).imePadding()) {
            // read again whenever the link changes: registering and removing the registration both do that
            TopBar(ui, if (store.registered) store.callSign else "", store.name)
            Box(Modifier.weight(1f).fillMaxWidth()) {
                when (tab) {
                    0 -> Calls(ui)
                    1 -> HeardList(ui)
                    2 -> Stations()
                    3 -> Settings(store, ui)
                    else -> Info()
                }
            }
            val tabs = listOf(R.string.tab_calls to Icons.Filled.Notifications, R.string.tab_heard to Icons.AutoMirrored.Filled.List,
                R.string.tab_stations to Icons.Filled.Person, R.string.tab_settings to Icons.Filled.Settings, R.string.tab_info to Icons.Filled.Info)
            if (!typing) NavigationBar(containerColor = MaterialTheme.colorScheme.surface) {
                tabs.forEachIndexed { i, (title, icon) ->
                    NavigationBarItem(selected = tab == i, onClick = { tab = i }, icon = { Icon(icon, null) },
                        label = { Text(stringResource(title), maxLines = 1, softWrap = false, fontSize = 11.sp, letterSpacing = 0.sp) },      // five tabs: the longest title must fit
                        colors = NavigationBarItemDefaults.colors(indicatorColor = Accent.copy(alpha = 0.25f),
                            selectedIconColor = MaterialTheme.colorScheme.onSurface, selectedTextColor = MaterialTheme.colorScheme.onSurface,
                            unselectedIconColor = MaterialTheme.colorScheme.onSurfaceVariant, unselectedTextColor = MaterialTheme.colorScheme.onSurfaceVariant))
                }
            }
        }
    }
}

/** Top bar: whose pager this is, the state of the link as a small illuminated sign, and what the radio does. */
@Composable
private fun TopBar(ui: UiState, ownCall: String, ownName: String) {
    val (line, label) = when (ui.link) {
        LinkState.CONNECTED -> Color(0xFF2FBF6E) to R.string.state_connected
        LinkState.CONNECTING -> Color(0xFFF0A030) to R.string.state_connecting
        LinkState.OFFLINE -> Color(0xFFE5484D) to R.string.state_offline
        LinkState.IDLE -> Color(0xFF6B7480) to R.string.state_idle
    }
    val state = stringResource(label)
    Column(Modifier.fillMaxWidth().background(Header)) {
      Box(Modifier.fillMaxWidth().clipToBounds()) {
      // the bird as a faint shape at the right edge, larger than the bar and cut off by it: a background only
      Box(Modifier.matchParentSize().wrapContentSize(Alignment.CenterEnd, unbounded = true)) {
          Image(painterResource(R.drawable.logo_bird), null, Modifier.offset(x = 14.dp).requiredSize(150.dp),
              colorFilter = ColorFilter.tint(Color.White.copy(alpha = 0.09f)))
      }
      Column(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 12.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            if (ownCall.isEmpty()) {
                Text("HamBird", color = Color.White, fontSize = 22.sp, fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f))
            } else {
                // the own call sign is the title: this phone is the pager of that call sign
                Row(Modifier.weight(1f), verticalAlignment = Alignment.Bottom) {
                    Text(shownCall(ownCall), color = Accent, fontSize = 26.sp, fontWeight = FontWeight.Bold, fontFamily = FontFamily.Monospace,
                        letterSpacing = 1.sp, maxLines = 1)
                    // the first name from the register, kept on the phone so it is there right at the start
                    if (ownName.isNotEmpty()) Text(ownName, color = Color.White, fontSize = 18.sp, fontWeight = FontWeight.SemiBold,
                        maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f).padding(start = 10.dp, bottom = 3.dp))
                }
            }
        }
        // The radio: listening on a repeater and frequency, offline, or unknown because the app has no link
        val feed = ui.feed
        val where = listOf(shownCall(feed.repeater), if (feed.frequency.isEmpty()) "" else stringResource(R.string.mhz, feed.frequency)).filter { it.isNotEmpty() }.joinToString(" · ")
        val (text, colour) = when {
            ui.link != LinkState.CONNECTED -> stringResource(R.string.app_not_connected) to Color(0xFFFF9AA2)
            feed.listening && where.isNotEmpty() -> stringResource(R.string.radio_listening_on, where) to Color(0xFF5FE09B)
            feed.listening -> stringResource(R.string.radio_listening) to Color(0xFF5FE09B)
            else -> stringResource(R.string.radio_offline) to Color(0xFFFFB347)
        }
        Row(Modifier.padding(top = 8.dp), verticalAlignment = Alignment.CenterVertically) {
            Icon(painterResource(R.drawable.ic_radio), null, tint = colour, modifier = Modifier.size(20.dp))
            Text(text, color = Color(0xFFE2E6E9), fontSize = 14.sp, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.padding(start = 8.dp))
        }
      }
      }
      // The link to the server as a line under the title: green connected, orange connecting, red no connection
      Box(Modifier.fillMaxWidth().height(3.dp).background(line).semantics { contentDescription = state })
    }
}

/** An empty list: the bird large in the background, the name and what is missing. */
@Composable
private fun Empty(text: String) {
    Box(Modifier.fillMaxSize().padding(32.dp), contentAlignment = Alignment.Center) {
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            // the bird as a light grey shape only, so it stays in the background
            Image(painterResource(R.drawable.logo_bird), null, Modifier.size(210.dp),
                colorFilter = ColorFilter.tint(MaterialTheme.colorScheme.onSurfaceVariant.copy(alpha = 0.22f)))
            Text("HamBird", fontSize = 30.sp, fontWeight = FontWeight.Bold, color = MaterialTheme.colorScheme.onSurfaceVariant.copy(alpha = 0.35f),
                modifier = Modifier.padding(top = 14.dp))
            Text(text, color = MaterialTheme.colorScheme.onSurfaceVariant, textAlign = TextAlign.Center, modifier = Modifier.padding(top = 6.dp))
        }
    }
}

private fun clock(ts: Double): String = DateFormat.getTimeInstance(DateFormat.SHORT).format(Date((ts * 1000).toLong()))

/** "Freitag, 25. Dezember 2026": weekday and date in the language of the app. */
private fun dayTitle(ts: Double): String {
    val locale = Locale.getDefault()
    return SimpleDateFormat(android.text.format.DateFormat.getBestDateTimePattern(locale, "EEEEdMMMMy"), locale).format(Date((ts * 1000).toLong()))
}

@Composable
private fun CallSignText(text: String, accent: Boolean = false, size: Int = 17) {
    Text(shownCall(text), fontFamily = FontFamily.Monospace, fontWeight = FontWeight.Bold, fontSize = size.sp,
        color = if (accent) MaterialTheme.colorScheme.secondary else MaterialTheme.colorScheme.onSurface)
}

/** "×3": how often on that day. It stands at the end of the line of the call sign, pushed there by a
 *  spacer, so it is at the same place in every row; the line of the name below keeps the full width. */
@Composable
private fun Times(count: Int) {
    Box(Modifier.width(46.dp), contentAlignment = Alignment.Center) {
        if (count > 1) Text("×$count", fontSize = 13.sp, fontWeight = FontWeight.Bold, color = MaterialTheme.colorScheme.secondary, maxLines = 1,
            modifier = Modifier.clip(RoundedCornerShape(50)).background(Accent.copy(alpha = 0.18f)).padding(horizontal = 8.dp, vertical = 1.dp))
    }
}

/** Time, and below it how sure the recognition was, if the station said. */
@Composable
private fun WhenAndConfidence(ts: Double, conf: Double) {
    Column(Modifier.padding(start = 6.dp).widthIn(min = 50.dp), horizontalAlignment = Alignment.End) {
        Text(clock(ts), fontSize = 16.sp, color = MaterialTheme.colorScheme.onSurface)
        if (conf > 0) Text(stringResource(R.string.confidence, Math.round(conf * 100).toInt()), fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

@Composable
private fun DayTitle(ts: Double) {
    Text(dayTitle(ts), fontSize = 13.sp, fontWeight = FontWeight.SemiBold, color = MaterialTheme.colorScheme.onSurfaceVariant,
        modifier = Modifier.padding(top = 8.dp, start = 2.dp))
}

/** End of a list: the button that removes all entries after asking, and how to remove a single one. */
@Composable
private fun ListEnd(question: Int, explanation: Int, onClear: () -> Unit) {
    var ask by remember { mutableStateOf(false) }
    if (ask) AlertDialog(onDismissRequest = { ask = false },
        title = { Text(stringResource(question)) }, text = { Text(stringResource(explanation)) },
        confirmButton = { TextButton({ onClear(); ask = false }) { Text(stringResource(R.string.clear_yes)) } },
        dismissButton = { TextButton({ ask = false }) { Text(stringResource(R.string.clear_no)) } })
    Column(Modifier.fillMaxWidth().padding(top = 10.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        OutlinedButton({ ask = true }) { Text(stringResource(R.string.clear_list)) }
        Text(stringResource(R.string.swipe_hint), color = MaterialTheme.colorScheme.onSurfaceVariant.copy(alpha = 0.75f), fontSize = 12.sp,
            modifier = Modifier.padding(top = 4.dp))
    }
}

/** A row that is removed by swiping it to either side. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun SwipeRow(onDelete: () -> Unit, content: @Composable () -> Unit) {
    val state = rememberSwipeToDismissBoxState(confirmValueChange = {
        if (it != SwipeToDismissBoxValue.Settled) { onDelete(); true } else false })
    SwipeToDismissBox(state, backgroundContent = {
        Row(Modifier.fillMaxSize().clip(RoundedCornerShape(12.dp)).background(MaterialTheme.colorScheme.error).padding(horizontal = 18.dp),
            verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.SpaceBetween) {
            Icon(Icons.Filled.Delete, null, tint = Color.White)
            Icon(Icons.Filled.Delete, null, tint = Color.White)
        }
    }) { content() }
}

@Composable
private fun Calls(ui: UiState) {
    val context = LocalContext.current
    val lists by Link.lists.collectAsStateWithLifecycle()
    val me = Store(context).callSign
    if (ui.link == LinkState.IDLE) return Empty(stringResource(R.string.no_callsign))
    val mine = ui.feed.calls
    if (mine.isEmpty()) return Empty(stringResource(R.string.no_calls, shownCall(me)))
    val days = remember(mine) { groupCalls(mine, ::localDay) }
    LazyColumn(contentPadding = PaddingValues(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        days.forEach { (day, groups) ->
            item(key = "day$day") { DayTitle(groups.first().newest.ts) }
            items(groups, key = { it.keys.last() }) { g ->
                val c = g.newest
                SwipeRow({ Link.deleteCalls(context, g.keys) }) {
                    Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).background(MaterialTheme.colorScheme.surface),
                        verticalAlignment = Alignment.CenterVertically) {
                        // the caller's field as in the heard list; a test from the dashboard keeps the bell
                        Box(Modifier.padding(start = 12.dp)) {
                            if (c.test) Box(Modifier.size(34.dp).clip(CircleShape).background(Accent.copy(alpha = 0.18f)), contentAlignment = Alignment.Center) {
                                Icon(Icons.Filled.Notifications, null, tint = Accent, modifier = Modifier.size(20.dp))
                            } else Avatar(c.source)
                        }
                        Column(Modifier.weight(1f).padding(start = 12.dp, top = 12.dp, bottom = 12.dp)) {
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                if (c.test) Text(stringResource(R.string.test_title), fontSize = 18.sp, fontWeight = FontWeight.SemiBold)
                                else CallSignText(c.source, size = 22)
                                // the bell says that this was a call for you, the one you were notified of
                                // a caller on the silent list did not alert: the crossed-out bell says so
                                if (!c.test && c.source in lists.muted) Bell(c.source, c.sourceName, lists)
                                else if (!c.test) Icon(Icons.Filled.Notifications, null, tint = Accent, modifier = Modifier.padding(start = 8.dp).size(18.dp))
                                Spacer(Modifier.weight(1f))
                                Times(g.count)
                            }
                            if (c.test) Text(stringResource(R.string.test_note), color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 14.sp)
                            else if (c.cls.isNotEmpty() || c.sourceName.isNotEmpty()) Row(Modifier.padding(top = 2.dp), verticalAlignment = Alignment.CenterVertically) {
                                LicenceClass(c.cls)
                                if (c.sourceName.isNotEmpty()) Text(c.sourceName, color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 14.sp,
                                    maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.padding(start = if (c.cls.isEmpty()) 0.dp else 8.dp))
                            }
                        }
                        Box(Modifier.padding(end = 14.dp)) { WhenAndConfidence(c.ts, c.conf) }
                    }
                }
            }
        }
        item(key = "end") { ListEnd(R.string.clear_title, R.string.clear_text) { Link.clearCalls(context) } }
    }
}

/** Round field with the first letters of the suffix, in a colour of the call sign's own. */
@Composable
private fun Avatar(call: String) {
    Box(Modifier.size(34.dp).clip(CircleShape).background(Color.hsv(avatarHue(call).toFloat(), 0.55f, 0.78f)), contentAlignment = Alignment.Center) {
        Text(avatarLetters(call), color = Color.White, fontSize = 13.sp, fontWeight = FontWeight.Bold)
    }
}

/** The licence classes A, E and N in a frame, the one of this call sign set off; nothing if unknown. */
@Composable
private fun LicenceClass(cls: String) {
    if (cls.isEmpty()) return
    val ink = MaterialTheme.colorScheme.onSurface
    Row(Modifier.border(1.dp, ink.copy(alpha = 0.3f), RoundedCornerShape(5.dp)).padding(horizontal = 5.dp, vertical = 1.dp),
        horizontalArrangement = Arrangement.spacedBy(4.dp)) {
        listOf("A", "E", "N").forEach {
            Text(it, fontFamily = FontFamily.Monospace, fontSize = 11.sp, fontWeight = if (it == cls) FontWeight.Bold else FontWeight.Normal,
                color = if (it == cls) ink else ink.copy(alpha = 0.3f))
        }
    }
}

/** The bell of a station: orange when it is on the list "notify when heard", crossed out with the word
 *  "silent" when it is on the silent list, faint when it is on neither. A tap switches the notification
 *  on or off; the silent list is filled in the Stations tab. */
@Composable
private fun Bell(call: String, name: String, lists: AlertLists, showOff: Boolean = true) {
    val context = LocalContext.current
    val watched = call in lists.watched
    val silent = call in lists.muted
    if (!watched && !silent && !showOff) return
    val grey = MaterialTheme.colorScheme.onSurfaceVariant
    val label = stringResource(if (watched) R.string.bell_on else if (silent) R.string.bell_silent else R.string.bell_off)
    Row(Modifier.padding(start = 6.dp).clip(RoundedCornerShape(50)).clickable { Link.cycleBell(context, call, name) }
        .semantics { contentDescription = label }.padding(horizontal = 6.dp, vertical = 4.dp), verticalAlignment = Alignment.CenterVertically) {
        Box(contentAlignment = Alignment.Center) {
            Icon(Icons.Filled.Notifications, null, tint = if (watched) Accent else grey.copy(alpha = if (silent) 0.8f else 0.35f), modifier = Modifier.size(18.dp))
            if (silent) Box(Modifier.size(width = 22.dp, height = 2.dp).rotate(-45f).background(grey))
        }
        if (silent) Text(stringResource(R.string.silent), fontSize = 12.sp, color = grey, modifier = Modifier.padding(start = 4.dp))
    }
}

/** One of the two lists of the "Stations" tab: a field to add a call sign, and the entries with their names. */
@Composable
private fun StationList(title: Int, text: Int, entries: List<Listed>, lists: AlertLists, add: (String, String) -> Unit, remove: (String) -> Unit) {
    val context = LocalContext.current
    var input by rememberSaveable { mutableStateOf("") }
    val call = normaliseCallSign(input)
    val enter = {
        call?.let { c ->
            val name = Link.knownName(c)
            add(c, name)
            if (name.isEmpty()) Link.fetchName(context, c)      // the first name comes from the register, via the hub
            input = ""
        }
        Unit
    }
    Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).background(MaterialTheme.colorScheme.surface).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text(stringResource(title), fontWeight = FontWeight.SemiBold)
        Text(stringResource(text), color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 14.sp)
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            OutlinedTextField(input, { input = it.uppercase().take(9) }, label = { Text(stringResource(R.string.station_callsign)) },
                singleLine = true, isError = input.isNotEmpty() && call == null,
                keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Characters, autoCorrectEnabled = false, imeAction = ImeAction.Done),
                keyboardActions = KeyboardActions(onDone = { enter() }),
                modifier = Modifier.weight(1f))
            Button(enter, enabled = call != null, modifier = Modifier.padding(top = 8.dp)) { Text(stringResource(R.string.station_add)) }
        }
        if (entries.isEmpty()) Text(stringResource(R.string.station_none), color = MaterialTheme.colorScheme.onSurfaceVariant.copy(alpha = 0.75f), fontSize = 13.sp)
        entries.forEach { e ->
            Row(Modifier.fillMaxWidth().padding(top = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                Avatar(e.call)
                Column(Modifier.weight(1f).padding(start = 12.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        CallSignText(e.call, size = 19)
                        Bell(e.call, e.name, lists)
                    }
                    if (e.name.isNotEmpty()) Text(e.name, color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 14.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                }
                val label = stringResource(R.string.station_remove, shownCall(e.call))
                Icon(Icons.Filled.Close, label, tint = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.clip(CircleShape).clickable { remove(e.call) }.padding(8.dp).size(20.dp))
            }
        }
    }
}

/** The tab with the two lists the user keeps on the phone: stations that also alert when they are merely
 *  heard, and stations that never alert. */
@Composable
private fun Stations() {
    val context = LocalContext.current
    val lists by Link.lists.collectAsStateWithLifecycle()
    Column(Modifier.verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
        StationList(R.string.watch_title, R.string.watch_text, lists.watch, lists,
            { call, name -> Link.setWatched(context, call, true, name) }, { Link.setWatched(context, it, false) })
        StationList(R.string.silent_title, R.string.silent_text, lists.silent, lists,
            { call, name -> Link.setSilent(context, call, true, name) }, { Link.setSilent(context, it, false) })
        Text(stringResource(R.string.stations_note), color = MaterialTheme.colorScheme.onSurfaceVariant.copy(alpha = 0.75f), fontSize = 12.sp,
            modifier = Modifier.padding(horizontal = 4.dp))
    }
}

@Composable
private fun HeardList(ui: UiState) {
    val context = LocalContext.current
    val lists by Link.lists.collectAsStateWithLifecycle()
    val me = Store(context).callSign
    val days = remember(ui.heardLog) { groupHeard(ui.heardLog, ::localDay) }
    if (days.isEmpty()) return Empty(stringResource(R.string.no_heard))
    LazyColumn(contentPadding = PaddingValues(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        days.forEach { (day, entries) ->
            item(key = "day$day") { DayTitle(entries.first().last) }
            items(entries, key = { "$day-${it.call}" }) { h ->
                SwipeRow({ Link.deleteHeard(context, h) }) {
                    // the same tile as a call: size, type and spacing
                    Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).background(MaterialTheme.colorScheme.surface),
                        verticalAlignment = Alignment.CenterVertically) {
                        Box(Modifier.padding(start = 12.dp)) { Avatar(h.call) }
                        Column(Modifier.weight(1f).padding(start = 12.dp, top = 12.dp, bottom = 12.dp)) {
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                CallSignText(h.call, accent = h.call == me, size = 22)
                                if (h.call != me) Bell(h.call, h.name, lists)
                                Spacer(Modifier.weight(1f))
                                Times(h.count)
                            }
                            if (h.cls.isNotEmpty() || h.name.isNotEmpty()) Row(Modifier.padding(top = 2.dp), verticalAlignment = Alignment.CenterVertically) {
                                LicenceClass(h.cls)
                                if (h.name.isNotEmpty()) Text(h.name, fontSize = 14.sp, maxLines = 1, overflow = TextOverflow.Ellipsis,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(start = if (h.cls.isEmpty()) 0.dp else 8.dp))
                            }
                        }
                        Box(Modifier.padding(end = 14.dp)) { WhenAndConfidence(h.last, h.conf) }
                    }
                }
            }
        }
        item(key = "end") { ListEnd(R.string.clear_heard_title, R.string.clear_heard_text) { Link.clearHeard(context) } }
    }
}

private fun exemptFromBatteryOptimisation(context: Context): Boolean =
    context.getSystemService(PowerManager::class.java).isIgnoringBatteryOptimizations(context.packageName)

/** Asks Android to exempt the app; if that dialog is missing, opens the list where it can be set by hand. */
@SuppressLint("BatteryLife")   // the app is useless if Android cuts its connection while the phone sleeps
private fun openBatterySettings(context: Context, exempt: Boolean) {
    val list = Intent(SystemSettings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS)
    val ask = Intent(SystemSettings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, Uri.parse("package:" + context.packageName))
    val details = Intent(SystemSettings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:" + context.packageName))
    for (intent in if (exempt) listOf(list, details) else listOf(ask, list, details)) {
        try { context.startActivity(intent); return } catch (_: ActivityNotFoundException) { }
    }
}

@Composable
private fun Battery(last: @Composable () -> Unit) {
    val context = LocalContext.current
    var exempt by remember { mutableStateOf(exemptFromBatteryOptimisation(context)) }
    LifecycleResumeEffect(Unit) {          // back from the system dialog
        exempt = exemptFromBatteryOptimisation(context)
        onPauseOrDispose { }
    }
    Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).background(MaterialTheme.colorScheme.surface).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text(stringResource(R.string.battery_title), fontWeight = FontWeight.SemiBold)
        Row(verticalAlignment = Alignment.CenterVertically) {
            Box(Modifier.size(10.dp).clip(CircleShape).background(if (exempt) Color(0xFF1BA551) else Accent))
            Text(stringResource(if (exempt) R.string.battery_exempt else R.string.battery_optimised), Modifier.padding(start = 8.dp))
        }
        Text(stringResource(if (exempt) R.string.battery_exempt_note else R.string.battery_optimised_note),
            color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 13.sp)
        if (exempt) OutlinedButton({ openBatterySettings(context, true) }, Modifier.fillMaxWidth()) { Text(stringResource(R.string.battery_open)) }
        else Button({ openBatterySettings(context, false) }, Modifier.fillMaxWidth()) { Text(stringResource(R.string.battery_allow)) }
        last()           // the switch for notifications in the background: it depends on what stands above
    }
}

@Composable
private fun Settings(store: Store, ui: UiState) {
    val context = LocalContext.current
    var registered by remember { mutableStateOf(store.registered) }
    var callSign by remember { mutableStateOf(store.callSign) }
    var server by remember { mutableStateOf(store.server.removePrefix("https://")) }
    var notify by remember { mutableStateOf(store.notify) }
    var autostart by remember { mutableStateOf(store.autostart) }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<RegisterError?>(null) }
    // The hub can drop a registration; the link then falls back to IDLE
    LaunchedEffect(ui.link) { registered = store.registered }
    val call = normaliseCallSign(callSign)
    val address = normaliseServer(server)
    Column(Modifier.verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
        // the call sign block: the call sign, and the button that registers or unregisters it
        Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).background(MaterialTheme.colorScheme.surface).padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp)) {
            if (registered) {
                Column {
                    Text(stringResource(R.string.registered_as), color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 13.sp)
                    CallSignText(store.callSign, accent = true, size = 26)
                    if (store.name.isNotEmpty()) Text(store.name, fontSize = 16.sp, fontWeight = FontWeight.SemiBold)
                    Text(stringResource(R.string.registered_note, store.server.substringAfter("://")), color = MaterialTheme.colorScheme.onSurfaceVariant,
                        fontSize = 13.sp, modifier = Modifier.padding(top = 6.dp))
                }
            } else {
                OutlinedTextField(callSign, { callSign = it.uppercase().take(9); error = null }, label = { Text(stringResource(R.string.callsign)) },
                    singleLine = true, isError = callSign.isNotEmpty() && call == null,
                    supportingText = { if (callSign.isNotEmpty() && call == null) Text(stringResource(R.string.invalid_callsign)) },
                    keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Characters, autoCorrectEnabled = false),
                    modifier = Modifier.fillMaxWidth())
                OutlinedTextField(server, { server = it.trim(); error = null }, label = { Text(stringResource(R.string.server)) },
                    singleLine = true, isError = address == null,
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri, autoCorrectEnabled = false),
                    modifier = Modifier.fillMaxWidth())
            }
            error?.let {
                Text(stringResource(when (it) {
                    RegisterError.INVALID -> R.string.invalid_callsign
                    RegisterError.NOT_LISTED -> R.string.error_not_listed
                    RegisterError.LIMIT -> R.string.error_limit
                    RegisterError.TOO_MANY -> R.string.error_too_many
                    RegisterError.OUTDATED -> R.string.error_outdated
                    RegisterError.NETWORK -> R.string.error_network
                }), color = MaterialTheme.colorScheme.error)
            }
            if (registered) {
                OutlinedButton(modifier = Modifier.fillMaxWidth(), onClick = {
                    Link.unregister(context); LinkService.sync(context); registered = false
                }) { Text(stringResource(R.string.unregister)) }
            } else {
                Button(enabled = call != null && address != null && !busy, modifier = Modifier.fillMaxWidth(), onClick = {
                    busy = true; error = null
                    Link.register(context, address!!, call!!) { e ->
                        busy = false; error = e
                        if (e == null) { registered = true; LinkService.sync(context) }
                    }
                }) { Text(stringResource(if (busy) R.string.registering else R.string.register)) }
            }
        }
        Battery {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(stringResource(R.string.notify), Modifier.weight(1f).padding(end = 12.dp))
                Switch(notify, { notify = it; store.notify = it; LinkService.sync(context) })
            }
            // without notifications there is no background link, so nothing to start after a restart
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f).padding(end = 12.dp)) {
                    Text(stringResource(R.string.autostart), color = if (notify) Color.Unspecified else MaterialTheme.colorScheme.onSurfaceVariant)
                    Text(stringResource(R.string.autostart_note), color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 13.sp)
                }
                Switch(autostart && notify, { autostart = it; store.autostart = it }, enabled = notify)
            }
        }
        Language()
        Text(stringResource(R.string.settings_note), color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 13.sp)
    }
}

/** Language of the app: the one of the phone, or German or English. Android 13 and later can set it per app. */
@Composable
private fun Language() {
    if (Build.VERSION.SDK_INT < 33) return
    val locales = LocalContext.current.getSystemService(LocaleManager::class.java)
    val current = locales.applicationLocales.toLanguageTags().take(2)
    Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).background(MaterialTheme.colorScheme.surface).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text(stringResource(R.string.language), fontWeight = FontWeight.SemiBold)
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            for ((tag, name) in listOf("" to stringResource(R.string.language_system), "de" to "🇩🇪 Deutsch", "en" to "🇬🇧 English")) {
                val set = { locales.applicationLocales = if (tag.isEmpty()) LocaleList.getEmptyLocaleList() else LocaleList.forLanguageTags(tag) }
                if (tag == current) Button(set, Modifier.weight(1f), contentPadding = PaddingValues(horizontal = 6.dp)) { Text(name, maxLines = 1) }
                else OutlinedButton(set, Modifier.weight(1f), contentPadding = PaddingValues(horizontal = 6.dp)) { Text(name, maxLines = 1) }
            }
        }
    }
}

@Composable
private fun InfoCard(title: String, text: String, more: @Composable () -> Unit = {}) {
    Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).background(MaterialTheme.colorScheme.surface).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text(title, fontWeight = FontWeight.SemiBold)
        Text(text, color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 14.sp)
        more()
    }
}

private fun openLink(context: Context, url: String) {
    try { context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url))) } catch (_: ActivityNotFoundException) { }
}

/** About the app: who made it, what it does with data, where the first name comes from, and the update check. */
@Composable
private fun Info() {
    val context = LocalContext.current
    val version = remember { try { context.packageManager.getPackageInfo(context.packageName, 0).versionName ?: "" } catch (e: Exception) { "" } }
    var checking by remember { mutableStateOf(false) }
    var checked by remember { mutableStateOf(false) }
    var release by remember { mutableStateOf<Release?>(null) }
    Column(Modifier.verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            // as the app icon: the bird in light grey on anthracite, the waves and the tip of the antenna in orange
            Box(Modifier.size(64.dp).clip(RoundedCornerShape(14.dp)).background(Color(0xFF262A30)), contentAlignment = Alignment.Center) {
                Image(painterResource(R.drawable.logo_bird_accent), null, Modifier.size(46.dp))
            }
            Column(Modifier.padding(start = 14.dp)) {
                Text("HamBird", fontSize = 22.sp, fontWeight = FontWeight.Bold)
                Text(stringResource(R.string.info_version, version), color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 14.sp)
                Text(stringResource(R.string.info_author), color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 14.sp)
            }
        }
        Text(stringResource(R.string.info_about), fontSize = 14.sp)
        // right below: what the recognition needs to hear
        Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).background(Accent.copy(alpha = 0.16f))) {
            Icon(painterResource(R.drawable.ic_mic), null, tint = Accent, modifier = Modifier.padding(start = 12.dp, top = 12.dp).size(22.dp))
            Column(Modifier.padding(horizontal = 12.dp, vertical = 12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Text(stringResource(R.string.info_nato_title), fontWeight = FontWeight.SemiBold)
                Text(stringResource(R.string.info_nato_text), fontSize = 14.sp)
            }
        }
        InfoCard(stringResource(R.string.info_privacy_title), stringResource(R.string.info_privacy_text))
        InfoCard(stringResource(R.string.info_register_title), stringResource(R.string.info_register_text))
        // not in a build for F-Droid, which brings the updates itself
        if (BuildConfig.UPDATE_CHECK) InfoCard(stringResource(R.string.info_update_title), stringResource(R.string.info_update_text)) {
            val found = release
            if (checked && !checking) Text(when {
                found == null -> stringResource(R.string.update_failed)
                isNewer(found.version, version) -> stringResource(R.string.update_available, found.version)
                else -> stringResource(R.string.update_current, version)
            }, fontWeight = FontWeight.SemiBold, fontSize = 14.sp)
            if (checked && !checking && found != null && isNewer(found.version, version))
                Button({ openLink(context, found.url) }, Modifier.fillMaxWidth()) { Text(stringResource(R.string.update_get)) }
            OutlinedButton({ checking = true; Link.checkUpdate { release = it; checking = false; checked = true } }, Modifier.fillMaxWidth(), enabled = !checking) {
                Text(stringResource(if (checking) R.string.update_checking else R.string.update_check))
            }
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedButton({ openLink(context, "https://hambird.de/") }, Modifier.weight(1f)) { Text("hambird.de", maxLines = 1) }
            OutlinedButton({ openLink(context, "https://github.com/CQ-DJ0SH/hambird") }, Modifier.weight(1f)) { Text(stringResource(R.string.info_source), maxLines = 1) }
        }
    }
}
