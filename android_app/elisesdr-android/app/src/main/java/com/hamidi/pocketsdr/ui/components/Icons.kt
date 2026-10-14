// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
// Uses the Pocket SDR core by Tomoji Takasu (BSD-2-Clause), https://github.com/tomojitakasu/PocketSDR

package com.hamidi.pocketsdr.ui.components

import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.graphics.vector.PathParser
import androidx.compose.ui.unit.dp

/** Stroke icons used in the bottom bar (24×24 viewport, same as the mockups). */
object SdrIcons {
    private fun stroke(name: String, vararg paths: String): ImageVector {
        val b = ImageVector.Builder(name, 24.dp, 24.dp, 24f, 24f)
        for (d in paths) {
            b.addPath(
                pathData = PathParser().parsePathString(d).toNodes(),
                fill = null,
                stroke = SolidColor(Color.Black),
                strokeLineWidth = 1.8f,
                strokeLineCap = StrokeCap.Round,
                strokeLineJoin = StrokeJoin.Round,
            )
        }
        return b.build()
    }

    val Device = stroke("device",
        "M6,7h12a2,2 0 0 1 2,2v6a2,2 0 0 1 -2,2h-12a2,2 0 0 1 -2,-2v-6a2,2 0 0 1 2,-2z",
        "M8,7V4M16,7V4M9,17v3M15,17v3")
    val Spectrum = stroke("spectrum", "M3,17l3,-4 3,2 3,-8 3,6 3,-3 3,7")
    val Tracking = stroke("tracking", "M5,20V12M10,20V6M15,20V9M20,20V4")
    val Position = stroke("position",
        "M12,4a8,8 0 1 1 0,16a8,8 0 1 1 0,-16z",
        "M12,10a2,2 0 1 1 0,4a2,2 0 1 1 0,-4z",
        "M12,2v3M12,19v3M2,12h3M19,12h3")
    val Settings = stroke("settings",
        "M12,9a3,3 0 1 1 0,6a3,3 0 1 1 0,-6z",
        "M12,2v3M12,19v3M4.9,4.9l2.1,2.1M17,17l2.1,2.1M2,12h3M19,12h3M4.9,19.1L7,17M17,7l2.1,-2.1")
    val Map = stroke("map",
        "M9,4l-6,2v14l6,-2 6,2 6,-2V4l-6,2z",
        "M9,4v14M15,6v14")
    val Rtk = stroke("rtk",
        "M12,10a2,2 0 1 1 0,4a2,2 0 1 1 0,-4z",
        "M7.8,7.8a6,6 0 0 0 0,8.4M16.2,7.8a6,6 0 0 1 0,8.4",
        "M5,5a10,10 0 0 0 0,14M19,5a10,10 0 0 1 0,14")
    val Back = stroke("back", "M15,5l-7,7 7,7")
    val ChevronDown = stroke("chevron", "M6,9l6,6 6,-6")
    val Download = stroke("download", "M12,4v11M7,10l5,5 5,-5M5,20h14")
    val Folder = stroke("folder", "M3,7a2,2 0 0 1 2,-2h4l2,2h8a2,2 0 0 1 2,2v8a2,2 0 0 1 -2,2h-14a2,2 0 0 1 -2,-2z")
}
