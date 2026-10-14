// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
//
// Linux desktop stand-in for android.content.Context: only what EliseSDR uses, so that the
// Android sources (settings, receiver and RTK engines, screens) compile unchanged.

package android.content

import android.app.ActivityManager
import android.content.res.AssetManager
import com.hamidi.pocketsdr.desktop.DesktopPaths
import java.io.File

open class Context {
    open val applicationContext: Context get() = this
    open val packageName: String get() = "com.hamidi.elisesdr"

    /** Private data: ~/.local/share/elisesdr (configs copied for the native receiver, map tiles). */
    val filesDir: File get() = DesktopPaths.dataDir
    val cacheDir: File get() = DesktopPaths.cacheDir
    val assets: AssetManager by lazy { AssetManager(DesktopPaths.assetsDir) }

    /**
     * Outputs (NMEA, RTCM, logs, GPX…) go to ~/EliseSDR: ReceiverEngine asks for type null and
     * appends "EliseSDR"; a typed folder (e.g. "iridium" for voice WAVs) is ~/EliseSDR/<type>.
     */
    fun getExternalFilesDir(type: String?): File? {
        val home = File(System.getProperty("user.home"))
        return if (type == null) home else File(home, "EliseSDR/$type").apply { mkdirs() }
    }

    fun getSharedPreferences(name: String, mode: Int): SharedPreferences =
        synchronized(prefs) { prefs.getOrPut(name) { FileSharedPreferences(File(DesktopPaths.configDir, "$name.properties")) } }

    fun getSystemService(name: String): Any? = when (name) {
        ACTIVITY_SERVICE -> ActivityManager()
        else -> null
    }

    /**
     * Android "share" intents (ACTION_SEND with a file, wrapped in a chooser): on the desktop the
     * file is shown in the file manager, which is where it can be copied, mailed or opened.
     */
    open fun startActivity(intent: Intent) {
        val target = (intent.extras[Intent.EXTRA_INTENT] as? Intent) ?: intent
        val file = (target.extras[Intent.EXTRA_STREAM] as? android.net.Uri)?.file ?: return
        val dir = if (file.isDirectory) file else file.parentFile ?: return
        runCatching { ProcessBuilder("xdg-open", dir.absolutePath).start() }
    }

    companion object {
        const val MODE_PRIVATE = 0
        const val ACTIVITY_SERVICE = "activity"
        private val prefs = HashMap<String, SharedPreferences>()
    }
}
