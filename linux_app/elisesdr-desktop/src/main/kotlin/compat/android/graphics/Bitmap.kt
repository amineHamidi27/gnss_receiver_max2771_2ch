// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch

package android.graphics

/** Linux desktop stand-in for android.graphics.Bitmap: an ARGB pixel buffer (Iridium waterfall). */
class Bitmap private constructor(val width: Int, val height: Int) {
    enum class Config { ARGB_8888 }

    val pixels = IntArray(width * height)

    fun setPixels(src: IntArray, offset: Int, stride: Int, x: Int, y: Int, w: Int, h: Int) {
        for (r in 0 until h) System.arraycopy(src, offset + r * stride, pixels, (y + r) * width + x, w)
    }

    companion object {
        @JvmStatic
        fun createBitmap(width: Int, height: Int, config: Config): Bitmap = Bitmap(width, height)
    }
}
