// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch

package com.hamidi.pocketsdr.core

import android.util.Base64
import java.io.BufferedInputStream
import java.io.ByteArrayOutputStream
import java.io.IOException
import java.io.InputStream
import java.net.InetSocketAddress
import java.net.Socket
import kotlin.concurrent.thread
import kotlin.math.asin
import kotlin.math.cos
import kotlin.math.sin
import kotlin.math.sqrt

/** A mountpoint of the caster sourcetable (STR line). */
data class Mountpoint(
    val name: String,
    val identifier: String,
    val format: String,
    val details: String,
    val carrier: Int,          // 0 no phase, 1 L1, 2 L1+L2
    val navSystem: String,
    val country: String,
    val lat: Double,
    val lon: Double,
    val nmea: Boolean,         // 1 = expects the rover position (VRS)
    var distanceKm: Double = Double.NaN,
)

/**
 * Minimal NTRIP v1 client (HTTP/1.0 request, "ICY 200 OK" or "HTTP/1.x 200" answer,
 * chunked transfer accepted). Blocking: call from Dispatchers.IO.
 */
class NtripClient(
    private val host: String,
    private val port: Int,
    private val user: String,
    private val password: String,
) {
    @Volatile private var socket: Socket? = null

    private fun request(path: String): String {
        val auth = Base64.encodeToString("$user:$password".toByteArray(), Base64.NO_WRAP)
        return "GET /$path HTTP/1.0\r\n" +
            "User-Agent: NTRIP EliseSDR/0.1\r\n" +
            "Accept: */*\r\n" +
            (if (user.isNotEmpty()) "Authorization: Basic $auth\r\n" else "") +
            "Connection: close\r\n\r\n"
    }

    private fun open(path: String): Pair<Socket, InputStream> {
        val s = Socket()
        s.connect(InetSocketAddress(host, port), 10_000)
        s.soTimeout = 30_000
        socket = s
        s.getOutputStream().apply { write(request(path).toByteArray()); flush() }
        return s to BufferedInputStream(s.getInputStream())
    }

    /** One text line without CR/LF; null at end of stream. */
    private fun readLineOrNull(inp: InputStream): String? {
        val b = ByteArrayOutputStream()
        while (true) {
            val c = inp.read()
            if (c < 0) return if (b.size() == 0) null else b.toString(Charsets.ISO_8859_1.name())
            if (c == '\n'.code) break
            if (c != '\r'.code) b.write(c)
        }
        return b.toString(Charsets.ISO_8859_1.name())
    }

    private fun readLine(inp: InputStream): String = readLineOrNull(inp) ?: ""

    /** Downloads the sourcetable; mountpoints sorted by distance to (lat, lon) when given. */
    fun sourcetable(lat: Double = Double.NaN, lon: Double = Double.NaN): List<Mountpoint> {
        val (_, inp) = open("")
        try {
            val first = readLine(inp)
            if (!first.contains("SOURCETABLE") && !first.contains("200"))
                throw IllegalStateException("Caster answered: ${first.ifEmpty { "nothing" }}")
            val list = ArrayList<Mountpoint>()
            while (true) {
                val l = readLineOrNull(inp) ?: break
                if (l.startsWith("ENDSOURCETABLE")) break
                if (!l.startsWith("STR;")) continue
                val f = l.split(';')
                if (f.size < 12) continue
                list += Mountpoint(
                    name = f[1], identifier = f[2], format = f[3], details = f[4],
                    carrier = f[5].toIntOrNull() ?: 0, navSystem = f[6], country = f[8],
                    lat = f[9].toDoubleOrNull() ?: 0.0, lon = f[10].toDoubleOrNull() ?: 0.0,
                    nmea = f[11] == "1",
                )
            }
            if (!lat.isNaN()) list.forEach { it.distanceKm = distanceKm(lat, lon, it.lat, it.lon) }
            return if (lat.isNaN()) list.sortedBy { it.name }
                   else list.sortedBy { it.distanceKm }
        } finally {
            close()
        }
    }

    /**
     * Streams the corrections of [mount] to [onData] until [close] or an error.
     * [gga] is polled on a separate thread and its result (if not empty) is sent to the caster
     * every 10 s.
     */
    fun stream(mount: String, gga: (() -> String)?, onData: (ByteArray, Int) -> Unit) {
        val (s, inp) = open(mount)
        var ggaThread: Thread? = null
        try {
            val status = readLine(inp)
            var chunked = false
            when {
                status.startsWith("ICY 200") -> Unit
                status.startsWith("HTTP/") && status.contains(" 200") -> {
                    while (true) {
                        val h = readLine(inp)
                        if (h.isEmpty()) break
                        if (h.lowercase().startsWith("transfer-encoding") && h.lowercase().contains("chunked"))
                            chunked = true
                    }
                }
                status.contains("SOURCETABLE") -> throw IllegalStateException("Unknown mountpoint: $mount")
                status.contains("401") -> throw IllegalStateException("Unauthorized (user / password)")
                else -> throw IllegalStateException("Caster answered: ${status.ifEmpty { "nothing" }}")
            }
            // GGA on its own thread: the reads below block, and a VRS caster sends nothing until it
            // gets a position. Retried every second until there is a fix, then every 10 s.
            ggaThread = gga?.let { g ->
                thread(isDaemon = true, name = "ntrip-gga") {
                    val out = s.getOutputStream()
                    try {
                        while (!s.isClosed) {
                            val line = g()
                            if (line.isNotEmpty()) {
                                out.write(line.trimEnd().plus("\r\n").toByteArray()); out.flush()
                                Thread.sleep(10_000)
                            } else Thread.sleep(1_000)
                        }
                    } catch (_: InterruptedException) {
                    } catch (_: IOException) {
                    }
                }
            }
            val buf = ByteArray(4096)
            var chunkLeft = 0
            while (!s.isClosed) {
                val n = if (chunked) {
                    if (chunkLeft == 0) {
                        val line = readLine(inp).trim()
                        if (line.isEmpty()) continue
                        chunkLeft = line.substringBefore(';').toInt(16)
                        if (chunkLeft == 0) break
                    }
                    val r = inp.read(buf, 0, minOf(buf.size, chunkLeft))
                    if (r > 0) chunkLeft -= r
                    r
                } else inp.read(buf)
                if (n < 0) break
                if (n > 0) onData(buf, n)
            }
        } finally {
            ggaThread?.interrupt()
            close()
        }
    }

    fun close() {
        runCatching { socket?.close() }
        socket = null
    }

    companion object {
        fun distanceKm(lat1: Double, lon1: Double, lat2: Double, lon2: Double): Double {
            val r = Math.PI / 180.0
            val a = sin((lat2 - lat1) * r / 2).let { it * it } +
                cos(lat1 * r) * cos(lat2 * r) * sin((lon2 - lon1) * r / 2).let { it * it }
            return 2 * 6371.0 * asin(sqrt(a))
        }
    }
}
