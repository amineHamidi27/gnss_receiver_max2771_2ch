// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
//
// Linux desktop stand-in for androidx.activity.compose.BackHandler: the Escape key (or the
// mouse "back" button) of the main window calls the most recently registered handler.

package androidx.activity.compose

import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.rememberUpdatedState

object DesktopBackDispatcher {
    private val handlers = ArrayList<() -> Unit>()

    internal fun add(h: () -> Unit) = synchronized(handlers) { handlers += h }
    internal fun remove(h: () -> Unit) = synchronized(handlers) { handlers -= h }

    /** Called by the window on Escape; returns true if a screen consumed it. */
    fun onBack(): Boolean {
        val h = synchronized(handlers) { handlers.lastOrNull() } ?: return false
        h(); return true
    }
}

@Composable
fun BackHandler(enabled: Boolean = true, onBack: () -> Unit) {
    val current by rememberUpdatedState(onBack)
    DisposableEffect(enabled) {
        val h: () -> Unit = { current() }
        if (enabled) DesktopBackDispatcher.add(h)
        onDispose { DesktopBackDispatcher.remove(h) }
    }
}

private operator fun <T> androidx.compose.runtime.State<T>.getValue(thisObj: Any?, property: kotlin.reflect.KProperty<*>): T = value
