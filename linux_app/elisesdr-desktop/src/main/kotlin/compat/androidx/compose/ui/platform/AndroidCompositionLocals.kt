// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
//
// Linux desktop stand-ins for the Android-only composition locals used by the screens.
// Provided by the main window (desktop/Main.kt).

package androidx.compose.ui.platform

import android.content.Context
import android.content.res.Configuration
import androidx.compose.runtime.staticCompositionLocalOf

val LocalContext = staticCompositionLocalOf<Context> { error("LocalContext not provided") }

/** Orientation follows the window shape (wider than tall = landscape). */
val LocalConfiguration = staticCompositionLocalOf { Configuration() }
