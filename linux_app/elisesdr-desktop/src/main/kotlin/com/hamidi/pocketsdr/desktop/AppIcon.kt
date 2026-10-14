// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch

package com.hamidi.pocketsdr.desktop

import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.painter.Painter
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.graphics.vector.PathParser
import androidx.compose.ui.graphics.vector.rememberVectorPainter
import androidx.compose.ui.unit.dp

/** Window icon: the Android launcher icon (res/drawable/ic_launcher_foreground.xml on its background). */
private val icon: ImageVector by lazy {
    fun p(d: String) = PathParser().parsePathString(d).toNodes()
    ImageVector.Builder("EliseSDR", 108.dp, 108.dp, 108f, 108f).apply {
        addPath(p("M14,4h80a10,10 0,0 1,10 10v80a10,10 0,0 1,-10 10h-80a10,10 0,0 1,-10 -10v-80a10,10 0,0 1,10 -10z"),
                fill = SolidColor(Color(0xFFF3F4F7)))
        addPath(p("M54,30a24,24 0,1 1,0 48a24,24 0,1 1,0 -48z"), stroke = SolidColor(Color(0xFFF2A33A)), strokeLineWidth = 3f)
        addPath(p("M54,42a12,12 0,1 1,0 24a12,12 0,1 1,0 -24z"), stroke = SolidColor(Color(0xFF5A626D)), strokeLineWidth = 2f)
        addPath(p("M70,38a4,4 0,1 1,0 8a4,4 0,1 1,0 -8z"), fill = SolidColor(Color(0xFFF2A33A)))
        addPath(p("M40,60a4,4 0,1 1,0 8a4,4 0,1 1,0 -8z"), fill = SolidColor(Color(0xFF6EA8FE)))
        addPath(p("M56,52a2,2 0,1 1,-4 0a2,2 0,1 1,4 0z"), fill = SolidColor(Color(0xFFF2A33A)))
    }.build()
}

@Composable
fun appIcon(): Painter = rememberVectorPainter(icon)
