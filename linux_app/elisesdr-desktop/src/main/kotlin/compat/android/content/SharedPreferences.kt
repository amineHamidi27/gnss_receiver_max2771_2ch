// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
//
// Linux desktop stand-in for android.content.SharedPreferences, stored as a .properties file
// (~/.config/elisesdr/settings.properties).

package android.content

import java.io.File
import java.util.Properties

interface SharedPreferences {
    fun getString(key: String, defValue: String?): String?
    fun getStringSet(key: String, defValues: Set<String>?): Set<String>?
    fun getBoolean(key: String, defValue: Boolean): Boolean
    fun getInt(key: String, defValue: Int): Int
    fun getLong(key: String, defValue: Long): Long
    fun getFloat(key: String, defValue: Float): Float
    fun edit(): Editor

    interface Editor {
        fun putString(key: String, value: String?): Editor
        fun putStringSet(key: String, values: Set<String>?): Editor
        fun putBoolean(key: String, value: Boolean): Editor
        fun putInt(key: String, value: Int): Editor
        fun putLong(key: String, value: Long): Editor
        fun putFloat(key: String, value: Float): Editor
        fun apply()
        fun commit(): Boolean
    }
}

/** Properties file; string sets are stored joined with the unit separator U+001F. */
class FileSharedPreferences(private val file: File) : SharedPreferences {
    private val props = Properties().apply {
        if (file.isFile) runCatching { file.inputStream().use { load(it) } }
    }

    private fun get(key: String): String? = synchronized(props) { props.getProperty(key) }

    override fun getString(key: String, defValue: String?) = get(key) ?: defValue
    override fun getStringSet(key: String, defValues: Set<String>?): Set<String>? =
        get(key)?.let { v -> if (v.isEmpty()) emptySet() else v.split(SEP).toSet() } ?: defValues
    override fun getBoolean(key: String, defValue: Boolean) = get(key)?.toBooleanStrictOrNull() ?: defValue
    override fun getInt(key: String, defValue: Int) = get(key)?.toIntOrNull() ?: defValue
    override fun getLong(key: String, defValue: Long) = get(key)?.toLongOrNull() ?: defValue
    override fun getFloat(key: String, defValue: Float) = get(key)?.toFloatOrNull() ?: defValue

    override fun edit(): SharedPreferences.Editor = object : SharedPreferences.Editor {
        private val changes = LinkedHashMap<String, String?>()
        override fun putString(key: String, value: String?) = also { changes[key] = value }
        override fun putStringSet(key: String, values: Set<String>?) = also { changes[key] = values?.joinToString(SEP) }
        override fun putBoolean(key: String, value: Boolean) = also { changes[key] = value.toString() }
        override fun putInt(key: String, value: Int) = also { changes[key] = value.toString() }
        override fun putLong(key: String, value: Long) = also { changes[key] = value.toString() }
        override fun putFloat(key: String, value: Float) = also { changes[key] = value.toString() }
        override fun apply() { commit() }
        override fun commit(): Boolean = synchronized(props) {
            changes.forEach { (k, v) -> if (v == null) props.remove(k) else props.setProperty(k, v) }
            runCatching {
                file.parentFile?.mkdirs()
                val tmp = File(file.path + ".tmp")
                tmp.outputStream().use { props.store(it, "EliseSDR settings") }
                tmp.renameTo(file)
            }.isSuccess
        }
    }

    private companion object { const val SEP = "\u001F" }
}
