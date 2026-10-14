// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
//
// Linux desktop stand-ins for android.content.Intent and android.net.Uri, enough for the
// "share file" actions of the screens (handled by Context.startActivity).

package android.content

class Intent(val action: String? = null) {
    var type: String? = null
    var flags: Int = 0
        private set
    val extras = HashMap<String, Any?>()

    fun putExtra(name: String, value: android.net.Uri?): Intent = also { extras[name] = value }
    fun putExtra(name: String, value: String?): Intent = also { extras[name] = value }
    fun addFlags(f: Int): Intent = also { flags = flags or f }

    companion object {
        const val ACTION_SEND = "android.intent.action.SEND"
        const val ACTION_CHOOSER = "android.intent.action.CHOOSER"
        const val EXTRA_STREAM = "android.intent.extra.STREAM"
        const val EXTRA_INTENT = "android.intent.extra.INTENT"
        const val EXTRA_TEXT = "android.intent.extra.TEXT"
        const val FLAG_GRANT_READ_URI_PERMISSION = 1

        fun createChooser(target: Intent, title: CharSequence?): Intent =
            Intent(ACTION_CHOOSER).also { it.extras[EXTRA_INTENT] = target }
    }
}
