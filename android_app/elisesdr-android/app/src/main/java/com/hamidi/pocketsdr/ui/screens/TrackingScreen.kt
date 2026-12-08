// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
// Uses the Pocket SDR core by Tomoji Takasu (BSD-2-Clause), https://github.com/tomojitakasu/PocketSDR

package com.hamidi.pocketsdr.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.hamidi.pocketsdr.core.ChannelStatus
import com.hamidi.pocketsdr.core.ReceiverState
import com.hamidi.pocketsdr.ui.MainViewModel
import com.hamidi.pocketsdr.ui.components.EmptyState
import com.hamidi.pocketsdr.ui.components.Pill
import com.hamidi.pocketsdr.ui.components.ScreenHeader
import com.hamidi.pocketsdr.ui.theme.Sdr

private val filters = listOf(
    "All" to null, "GPS" to 'G', "Galileo" to 'E', "BeiDou" to 'C', "GLONASS" to 'R', "QZSS" to 'J',
)

@Composable
fun TrackingScreen(vm: MainViewModel) {
    val rx by vm.receiver.collectAsStateWithLifecycle()
    var filter by rememberSaveable { mutableStateOf("All") }
    val sys = filters.firstOrNull { it.first == filter }?.second
    val rows = rx.channels.filter { sys == null || it.system == sys }

    Column(Modifier.fillMaxSize()) {
        ScreenHeader("Tracking") {
            Text(
                "${rx.rf.nlock} / ${rx.rf.nch} ch locked",
                fontFamily = Sdr.Mono, fontSize = 14.sp, color = Sdr.TextSoft,
            )
        }
        Row(
            Modifier.horizontalScroll(rememberScrollState()).padding(horizontal = 16.dp),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            filters.forEach { (label, _) -> Pill(label, selected = filter == label) { filter = label } }
        }
        if (rx.state != ReceiverState.RUNNING) {
            EmptyState("Receiver stopped", "Start the receiver on the Device tab.")
            return@Column
        }
        Row(
            Modifier.fillMaxWidth().padding(start = 28.dp, end = 28.dp, top = 14.dp, bottom = 6.dp),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Header("SAT", 44); Header("SIG", 48)
            Text("C/N0", Modifier.weight(1f), fontSize = 11.sp, color = Sdr.Muted)
            Header("DOPP", 60, TextAlign.End); Header("LOCK", 48, TextAlign.End)
        }
        if (rows.isEmpty()) {
            EmptyState("Searching…", "Acquisition in progress. Keep the antenna under open sky.")
            return@Column
        }
        LazyColumn(
            Modifier.weight(1f).padding(start = 16.dp, end = 16.dp, bottom = 12.dp)
                .clip(RoundedCornerShape(16.dp)).background(Sdr.Panel),
        ) {
            items(rows, key = { "${it.sat}-${it.sig}" }) { ch ->
                ChannelRow(ch)
                HorizontalDivider(color = Sdr.Line)
            }
        }
        Text(
            "PLL: carrier lock indicator cos 2φ (1 = locked, green ≥ 0.8). Sync: B = bit/symbol sync, " +
                "F = nav frame sync. Nav: decoded ok/err. Eph: ✓ = valid broadcast ephemeris. " +
                "Iono: 2-minute average of (P2−P1)/(γ−1), indicative only (code noise and " +
                "inter-channel biases of a few metres).",
            Modifier.padding(start = 20.dp, end = 20.dp, bottom = 12.dp),
            fontSize = 11.sp, color = Sdr.Muted,
        )
    }
}

@Composable
private fun Header(text: String, width: Int, align: TextAlign = TextAlign.Start) {
    Text(text, Modifier.width(width.dp), fontSize = 11.sp, color = Sdr.Muted, textAlign = align)
}

@Composable
private fun ChannelRow(ch: ChannelStatus) {
    Column(Modifier.fillMaxWidth()) {
        ChannelMainRow(ch)
        ChannelDetailRow(ch)
    }
}

/** Second line: PLL, Sync, TOW, Nav ok/err, Eph, Iono. Scrolls horizontally on narrow screens. */
@Composable
private fun ChannelDetailRow(ch: ChannelStatus) {
    val pliColor = when {
        ch.pli.isNaN() -> Sdr.Faint
        ch.pli >= 0.8 -> Sdr.Green
        ch.pli >= 0.5 -> Sdr.Amber
        else -> Sdr.Red
    }
    val sync = (if (ch.bitSync) "B" else "-") + " " + (if (ch.frameSync) "F" else "-") +
        (if (ch.reversed) " R" else "")
    val tow = if (ch.towS.isNaN()) "—" else "%.0f".format(ch.towS)
    val iono = if (ch.ionoM.isNaN()) "—" else "%.1f".format(ch.ionoM)
    Row(
        Modifier.fillMaxWidth().horizontalScroll(rememberScrollState())
            .padding(start = 12.dp, end = 12.dp, bottom = 6.dp),
        horizontalArrangement = Arrangement.spacedBy(14.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Detail("PLL", if (ch.pli.isNaN()) "—" else "%.2f".format(ch.pli), pliColor)
        Detail("Sync", sync, if (ch.frameSync) Sdr.Green else if (ch.bitSync) Sdr.Amber else Sdr.Faint)
        Detail("TOW", tow, Sdr.TextSoft)
        Detail("Nav", "${ch.navOk}/${ch.navErr}", if (ch.navErr > 0 && ch.navErr * 4 > ch.navOk) Sdr.Amber else Sdr.TextSoft)
        Detail("Eph", if (ch.eph) "✓" else "…", if (ch.eph) Sdr.Green else Sdr.Faint)
        Detail("Iono L1/L2 ~120 s", iono, Sdr.TextSoft)
    }
}

@Composable
private fun Detail(label: String, value: String, color: Color) {
    Row(horizontalArrangement = Arrangement.spacedBy(4.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(label, fontSize = 10.sp, color = Sdr.Muted, softWrap = false)
        Text(value, style = Sdr.mono13.copy(color = color), softWrap = false)
    }
}

@Composable
private fun ChannelMainRow(ch: ChannelStatus) {
    val barColor = when {
        ch.cn0 >= 40 -> Sdr.Green
        ch.cn0 >= 35 -> Sdr.Amber
        else -> Sdr.Faint
    }
    val frac = ((ch.cn0 - 20.0) / 30.0).coerceIn(0.0, 1.0).toFloat()
    Row(
        Modifier.fillMaxWidth().heightIn(min = 44.dp).padding(horizontal = 12.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Text(ch.sat, Modifier.width(44.dp), style = Sdr.mono13.copy(color = Sdr.systemColor(ch.system)))
        Text(ch.sig, Modifier.width(48.dp), style = Sdr.mono13.copy(color = Sdr.Muted))
        Row(Modifier.weight(1f), verticalAlignment = Alignment.CenterVertically) {
            Box(
                Modifier.weight(1f).height(8.dp).clip(RoundedCornerShape(4.dp)).background(Sdr.Line),
            ) {
                Box(
                    Modifier.fillMaxHeight().fillMaxWidth(frac)
                        .clip(RoundedCornerShape(4.dp)).background(barColor),
                )
            }
            Text("%.1f".format(ch.cn0), Modifier.width(36.dp), style = Sdr.mono13, textAlign = TextAlign.End)
        }
        Text("%+.0f".format(ch.doppler), Modifier.width(60.dp),
            style = Sdr.mono13.copy(color = Sdr.TextSoft), textAlign = TextAlign.End)
        Text(formatLock(ch.lockSec), Modifier.width(48.dp),
            style = Sdr.mono13.copy(color = Sdr.Muted), textAlign = TextAlign.End)
    }
}

private fun formatLock(s: Double): String = when {
    s < 60 -> "%.0fs".format(s)
    s < 3600 -> "%.0fm".format(s / 60)
    else -> "%.1fh".format(s / 3600)
}
