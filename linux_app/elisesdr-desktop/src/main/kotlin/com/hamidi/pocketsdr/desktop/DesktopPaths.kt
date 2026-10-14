// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch

package com.hamidi.pocketsdr.desktop

import java.io.File

/** Linux (XDG) locations of the desktop app. */
object DesktopPaths {
    private val home = File(System.getProperty("user.home"))
    private fun xdg(env: String, def: String) = File(System.getenv(env)?.takeIf { it.isNotBlank() } ?: File(home, def).path)

    val configDir: File by lazy { File(xdg("XDG_CONFIG_HOME", ".config"), "elisesdr").apply { mkdirs() } }
    val dataDir: File by lazy { File(xdg("XDG_DATA_HOME", ".local/share"), "elisesdr").apply { mkdirs() } }
    /** Folder shown first by "Open a config file…": the repository configs if present, else home. */
    var confBrowseDir: File = listOf(
        File(home, "Desktop/gnss_receiver_max2771/software/configs/pocketsdr"), home,
    ).first { it.isDirectory }

    val cacheDir: File by lazy { File(xdg("XDG_CACHE_HOME", ".cache"), "elisesdr").apply { mkdirs() } }

    /**
     * Android "assets" (Pocket SDR configs, FX2 firmware): -Delisesdr.assets in development
     * (./gradlew run), the packaged resources directory otherwise.
     */
    val assetsDir: File by lazy {
        System.getProperty("elisesdr.assets")?.let { File(it) }
            ?: System.getProperty("compose.application.resources.dir")?.let { File(it, "assets") }
            ?: File("assets")
    }
}
