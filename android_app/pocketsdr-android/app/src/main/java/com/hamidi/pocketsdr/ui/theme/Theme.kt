// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
// Uses the Pocket SDR core by Tomoji Takasu (BSD-2-Clause), https://github.com/tomojitakasu/PocketSDR

package com.hamidi.pocketsdr.ui.theme

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.unit.sp

/** Colour set of one theme. */
private data class Palette(
    val ground: Color, val panel: Color, val nav: Color, val line: Color, val border: Color,
    val text: Color, val textSoft: Color, val muted: Color, val faint: Color,
    val amber: Color, val amberDim: Color, val blue: Color, val green: Color, val greenDim: Color,
    val red: Color, val purple: Color, val teal: Color, val pink: Color, val onAmber: Color,
)

/** Instrument-style dark palette (design mockups). */
private val DarkPalette = Palette(
    ground = Color(0xFF0E1116), panel = Color(0xFF171B22), nav = Color(0xFF12161C),
    line = Color(0xFF232833), border = Color(0xFF2A303A),
    text = Color(0xFFE6E9EE), textSoft = Color(0xFFC3CAD3), muted = Color(0xFF9AA3AE), faint = Color(0xFF5A626D),
    amber = Color(0xFFF2A33A), amberDim = Color(0xFF3A2A10), blue = Color(0xFF6EA8FE),
    green = Color(0xFF6FD08C), greenDim = Color(0xFF173022), red = Color(0xFFE5534B),
    purple = Color(0xFFB392F0), teal = Color(0xFF4FC3C7), pink = Color(0xFFF778BA),
    onAmber = Color(0xFF1A1206),
)

/** Light palette: same hues, darker accents for contrast on white (readable outdoors). */
private val LightPalette = Palette(
    ground = Color(0xFFF3F4F7), panel = Color(0xFFFFFFFF), nav = Color(0xFFFFFFFF),
    line = Color(0xFFE1E4EA), border = Color(0xFFCDD2DA),
    text = Color(0xFF1B1F24), textSoft = Color(0xFF3C434D), muted = Color(0xFF5E6772), faint = Color(0xFF9AA2AD),
    amber = Color(0xFFC77700), amberDim = Color(0xFFFFF0D9), blue = Color(0xFF1F63D6),
    green = Color(0xFF1E8A43), greenDim = Color(0xFFDDF3E4), red = Color(0xFFC8302A),
    purple = Color(0xFF7448C9), teal = Color(0xFF0F8A8E), pink = Color(0xFFC23D86),
    onAmber = Color(0xFFFFFFFF),
)

/** Colours used by every screen; follows [isLight] (setting "Theme"). */
object Sdr {
    var isLight by mutableStateOf(true)
    private val p: Palette get() = if (isLight) LightPalette else DarkPalette

    val Ground get() = p.ground
    val Panel get() = p.panel
    val Nav get() = p.nav
    val Line get() = p.line
    val Border get() = p.border
    val Text get() = p.text
    val TextSoft get() = p.textSoft
    val Muted get() = p.muted
    val Faint get() = p.faint
    val Amber get() = p.amber          // CH1 / GPS / primary action
    val AmberDim get() = p.amberDim
    val Blue get() = p.blue            // CH2 / Galileo
    val Green get() = p.green          // OK / locked
    val GreenDim get() = p.greenDim
    val Red get() = p.red
    val Purple get() = p.purple        // BeiDou
    val Teal get() = p.teal            // GLONASS
    val Pink get() = p.pink            // QZSS / NavIC
    val OnAmber get() = p.onAmber

    val rfColors: List<Color> get() = listOf(Amber, Blue, Green, Purple, Teal, Pink, TextSoft, Muted)

    fun systemColor(sys: Char): Color = when (sys) {
        'G' -> Amber
        'E' -> Blue
        'C' -> Purple
        'R' -> Teal
        'J', 'I' -> Pink
        else -> Muted
    }

    val Mono = FontFamily.Monospace
    val mono13: TextStyle get() = TextStyle(fontFamily = Mono, fontSize = 13.sp, color = Text)
}

@Composable
fun PocketSdrTheme(content: @Composable () -> Unit) {
    val scheme = if (Sdr.isLight) {
        lightColorScheme(
            primary = Sdr.Amber, onPrimary = Sdr.OnAmber,
            background = Sdr.Ground, surface = Sdr.Panel,
            onBackground = Sdr.Text, onSurface = Sdr.Text,
            surfaceVariant = Sdr.Panel, outline = Sdr.Border,
        )
    } else {
        darkColorScheme(
            primary = Sdr.Amber, onPrimary = Sdr.OnAmber,
            background = Sdr.Ground, surface = Sdr.Panel,
            onBackground = Sdr.Text, onSurface = Sdr.Text,
            surfaceVariant = Sdr.Panel, outline = Sdr.Border,
        )
    }
    MaterialTheme(colorScheme = scheme, content = content)
}
