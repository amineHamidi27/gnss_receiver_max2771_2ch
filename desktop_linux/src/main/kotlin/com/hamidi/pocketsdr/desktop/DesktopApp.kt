// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati

package com.hamidi.pocketsdr.desktop

import com.hamidi.pocketsdr.core.NativeSdr
import java.awt.BorderLayout
import java.awt.Color
import java.awt.Dimension
import java.awt.Font
import java.awt.Graphics
import java.awt.Graphics2D
import java.awt.GridBagConstraints
import java.awt.GridBagLayout
import java.awt.Insets
import java.awt.RenderingHints
import java.awt.event.WindowAdapter
import java.awt.event.WindowEvent
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import javax.swing.BorderFactory
import javax.swing.JButton
import javax.swing.JCheckBox
import javax.swing.JComboBox
import javax.swing.JFrame
import javax.swing.JLabel
import javax.swing.JPanel
import javax.swing.JScrollPane
import javax.swing.JTabbedPane
import javax.swing.JTable
import javax.swing.JTextArea
import javax.swing.SwingConstants
import javax.swing.SwingUtilities
import javax.swing.UIManager
import javax.swing.table.DefaultTableModel
import kotlin.math.abs
import kotlin.math.max

private val bg = Color(17, 25, 36)
private val panel = Color(27, 38, 52)
private val line = Color(51, 68, 87)
private val ink = Color(226, 234, 242)
private val muted = Color(151, 167, 184)
private val green = Color(77, 211, 151)
private val amber = Color(245, 183, 82)

private data class SignalChoice(val id: String, val label: String, val range: IntRange)
private data class IridiumBurst(val row: Int, val bin: Int, val snrDb: Float, val durationMs: Double)

private val signalChoices = listOf(
    SignalChoice("L1CA", "GPS L1 C/A", 1..32),
    SignalChoice("E1B", "Galileo E1B", 1..36),
    SignalChoice("E1C", "Galileo E1C", 1..36),
    SignalChoice("L5I", "GPS L5 I", 1..32),
    SignalChoice("E5AI", "Galileo E5a I", 1..36),
    SignalChoice("L2CM", "GPS L2C M", 1..32),
)

private class ReceiverTableModel : DefaultTableModel(
    arrayOf("Satellite", "Signal", "C/N₀ (dB-Hz)", "Doppler (Hz)", "Lock", "Used"),
    0,
) {
    override fun isCellEditable(row: Int, column: Int) = false
}

private class DesktopReceiverUi : JFrame("EliseSDR · Linux") {
    private val confDir = File(System.getProperty("elisesdr.confDir", "conf"))
    private val configs = confDir.listFiles { f -> f.extension == "conf" }?.sortedBy { it.name }.orEmpty()
    private val config = JComboBox(configs.map { it.name }.toTypedArray())
    private val startButton = JButton("Démarrer le récepteur")
    private val status = JLabel("Récepteur arrêté")
    private val pvt = JLabel("Pas de position")
    private val detail = JLabel("Connecte la carte MAX2771 puis démarre le récepteur.")
    private val checks = signalChoices.mapIndexed { index, choice ->
        JCheckBox(choice.label, index < 2).apply { foreground = ink; isOpaque = false }
    }
    private val model = ReceiverTableModel()
    private val table = JTable(model)
    private val spectrum = SpectrumPanel()
    private val waterfall = WaterfallPanel()
    private val tabs = JTabbedPane()
    private val poller = Executors.newSingleThreadScheduledExecutor()
    private var running = false
    private var inIridiumBand = false

    init {
        config.selectedItem = "pocket_board_CH1_L1G1B1E1_CH2_LOW_24MHz.conf"
        defaultCloseOperation = DO_NOTHING_ON_CLOSE
        minimumSize = Dimension(980, 700)
        size = Dimension(1180, 820)
        contentPane.background = bg
        layout = BorderLayout(10, 10)

        val top = JPanel(BorderLayout(10, 0)).apply {
            background = panel
            border = BorderFactory.createEmptyBorder(12, 16, 12, 16)
            add(JLabel("ELISE SDR", SwingConstants.LEFT).apply {
                foreground = ink
                font = font.deriveFont(Font.BOLD, 20f)
            }, BorderLayout.WEST)
            val controls = JPanel().apply {
                background = panel
                add(JLabel("Configuration").apply { foreground = muted })
                add(config)
                add(startButton)
            }
            add(controls, BorderLayout.EAST)
        }
        add(top, BorderLayout.NORTH)

        val trackingPanel = JPanel(BorderLayout(0, 8)).apply {
            background = bg
            border = BorderFactory.createEmptyBorder(12, 12, 12, 12)
            table.background = panel
            table.foreground = ink
            table.gridColor = line
            table.tableHeader.background = Color(37, 52, 69)
            table.tableHeader.foreground = ink
            table.fillsViewportHeight = true
            add(JLabel("Canaux GNSS suivis").apply { foreground = ink }, BorderLayout.NORTH)
            add(JScrollPane(table), BorderLayout.CENTER)
        }
        val positionPanel = JPanel(GridBagLayout()).apply {
            background = bg
            border = BorderFactory.createEmptyBorder(28, 28, 28, 28)
            val c = GridBagConstraints().apply {
                gridx = 0; gridy = 0; weightx = 1.0; anchor = GridBagConstraints.WEST
                fill = GridBagConstraints.HORIZONTAL; insets = Insets(12, 8, 12, 8)
            }
            pvt.font = pvt.font.deriveFont(Font.BOLD, 23f)
            pvt.foreground = ink
            add(pvt, c)
            c.gridy++
            add(JLabel("Le C/N₀ décrit la qualité radio ; la dispersion mesure la stabilité et ne garantit pas la précision.")
                .apply { foreground = muted }, c)
        }
        val spectrumPanel = JPanel(BorderLayout()).apply {
            background = bg
            add(spectrum, BorderLayout.CENTER)
        }
        val iridiumPanel = JPanel(BorderLayout(8, 8)).apply {
            background = bg
            border = BorderFactory.createEmptyBorder(12, 12, 12, 12)
            add(JLabel("Waterfall Iridium (1616–1626.5 MHz) — nécessite pocket_board_IRIDIUM_24MHz.conf")
                .apply { foreground = ink }, BorderLayout.NORTH)
            add(waterfall, BorderLayout.CENTER)
            add(JLabel("La waterfall montre la puissance relative au plancher. Le rouge indique une activité détectée.")
                .apply { foreground = muted }, BorderLayout.SOUTH)
        }
        tabs.addTab("Récepteur", receiverPanel())
        tabs.addTab("Tracking GNSS", trackingPanel)
        tabs.addTab("Position", positionPanel)
        tabs.addTab("Spectre", spectrumPanel)
        tabs.addTab("Iridium", iridiumPanel)
        add(tabs, BorderLayout.CENTER)

        val footer = JPanel(BorderLayout()).apply {
            background = panel
            border = BorderFactory.createEmptyBorder(8, 14, 8, 14)
            add(status, BorderLayout.WEST)
            add(detail, BorderLayout.EAST)
            status.foreground = amber
            detail.foreground = muted
        }
        add(footer, BorderLayout.SOUTH)

        startButton.addActionListener { if (running) stopReceiver() else startReceiver() }
        addWindowListener(object : WindowAdapter() {
            override fun windowClosing(e: WindowEvent) {
                stopReceiver()
                poller.shutdownNow()
                dispose()
            }
        })
        poller.scheduleWithFixedDelay({ refresh() }, 500, 500, TimeUnit.MILLISECONDS)
    }

    private fun receiverPanel(): JPanel = JPanel(BorderLayout(8, 8)).apply {
        background = bg
        border = BorderFactory.createEmptyBorder(16, 18, 16, 18)
        val intro = JLabel("<html><h2>Réception GNSS et analyse Iridium</h2>" +
            "La bibliothèque PocketSDR Linux pilote la carte MAX2771 via libusb.</html>")
        intro.foreground = ink
        add(intro, BorderLayout.NORTH)
        val signalPanel = JPanel().apply {
            background = panel
            layout = javax.swing.BoxLayout(this, javax.swing.BoxLayout.Y_AXIS)
            border = BorderFactory.createTitledBorder(
                BorderFactory.createLineBorder(line), "Signaux GNSS à suivre",
            ).also { (it as javax.swing.border.TitledBorder).titleColor = muted }
            checks.forEach { add(it) }
        }
        val note = JTextArea(
            "GNSS : sélectionne les signaux compatibles avec la configuration RF. " +
                "Iridium : choisis la configuration Iridium ci-dessus, puis ouvre l’onglet Iridium. " +
                "La carte doit apparaître sous Linux avec libusb et les permissions USB adaptées.",
        ).apply {
            lineWrap = true; wrapStyleWord = true; isEditable = false
            background = bg; foreground = muted; border = BorderFactory.createEmptyBorder(12, 0, 0, 0)
        }
        val center = JPanel(BorderLayout(12, 12)).apply {
            background = bg
            add(signalPanel, BorderLayout.WEST)
            add(note, BorderLayout.CENTER)
        }
        add(center, BorderLayout.CENTER)
    }

    private fun startReceiver() {
        val confName = config.selectedItem as? String
        val conf = confName?.let { File(confDir, it) }
        if (conf == null || !conf.isFile) {
            setStatus("Configuration introuvable", "Vérifie le dossier build/conf.", false)
            return
        }
        val selected = checks.zip(signalChoices).filter { it.first.isSelected }.map { it.second }
        val isIridium = conf.name.contains("IRIDIUM", ignoreCase = true)
        val expanded = if (isIridium) listOf("L1CA" to 1) else selected.flatMap { s -> s.range.map { s.id to it } }
        if (!isIridium && expanded.isEmpty()) {
            setStatus("Aucun signal GNSS sélectionné", "Sélectionne au moins un signal.", false)
            return
        }
        try {
            NativeSdr.nativeInit("")
            val stamp = SimpleDateFormat("yyyyMMdd_HHmmss", Locale.US).format(Date())
            val outputDir = File(System.getProperty("elisesdr.outputDir", "output"))
            val nmea = File(outputDir, "elisesdr_$stamp.nmea").absoluteFile
            nmea.parentFile?.mkdirs()
            val ok = NativeSdr.nativeStartDevice(
                -1,
                expanded.map { it.first }.toTypedArray(),
                expanded.map { it.second }.toIntArray(),
                conf.absolutePath,
                intArrayOf(1),
                arrayOf(nmea.absolutePath),
                "",
            )
            if (!ok) {
                setStatus("Démarrage impossible", "Vérifie la connexion USB et les permissions udev.", false)
                return
            }
            running = true
            inIridiumBand = isIridium
            startButton.text = "Arrêter le récepteur"
            setStatus("Récepteur actif", if (isIridium) "Configuration Iridium" else "Acquisition GNSS en cours…", true)
        } catch (e: UnsatisfiedLinkError) {
            setStatus("Bibliothèque native introuvable", e.message ?: "Erreur JNI", false)
        } catch (e: Exception) {
            setStatus("Erreur au démarrage", e.message ?: e.javaClass.simpleName, false)
        }
    }

    private fun stopReceiver() {
        if (!running) return
        try {
            NativeSdr.nativeStop()
        } catch (e: UnsatisfiedLinkError) {
            setStatus("Arrêt natif impossible", e.message ?: "Erreur JNI", false)
        }
        running = false
        inIridiumBand = false
        startButton.text = "Démarrer le récepteur"
        setStatus("Récepteur arrêté", "Les fichiers NMEA sont dans output/.", false)
    }

    private fun refresh() {
        if (!running) return
        try {
            if (NativeSdr.nativeGetState() != 1) {
                SwingUtilities.invokeLater {
                    running = false
                    startButton.text = "Démarrer le récepteur"
                    setStatus("Récepteur arrêté", "Le flux natif s’est terminé.", false)
                }
                return
            }
            val rf = NativeSdr.nativeGetRfInfo()
            val channels = parseChannels(NativeSdr.nativeGetChannels())
            val pvtText = NativeSdr.nativeGetPvt()
            val position = parsePvt(pvtText)
            val lo = if (rf.size > 7) rf[7] else 0.0
            val fs = if (rf.size > 1) rf[1] else 0.0
            val isBand = inIridiumBand && lo in 1_604_000_000.0..1_638_000_000.0
            val psd = if (rf.isNotEmpty() && rf[0] >= 1.0) NativeSdr.nativeGetPsd(1, 512) else FloatArray(0)
            val wf = if (isBand) NativeSdr.nativeSpectrogram(1, 1024, 120, 100.0) else FloatArray(0)
            val bursts = if (isBand && wf.size >= 1024 * 2) detectBursts(wf, 1024, wf.size / 1024, fs, lo) else emptyList()
            SwingUtilities.invokeLater {
                updateTable(channels)
                pvt.text = position
                spectrum.setData(psd, fs, lo)
                waterfall.setData(wf, 1024, wf.size / 1024, fs, lo, bursts)
                val lock = if (rf.size > 6) rf[6].toInt() else 0
                setStatus(
                    if (isBand) "Iridium · ${bursts.size} bursts · %.3f MHz LO".format(lo / 1e6)
                    else "GNSS · $lock canaux verrouillés",
                    if (position.startsWith("Fix")) position else "Acquisition / suivi en cours…",
                    position.startsWith("Fix") || isBand,
                )
            }
        } catch (e: Exception) {
            SwingUtilities.invokeLater { setStatus("Erreur de lecture", e.message ?: "Erreur native", false) }
        }
    }

    private fun updateTable(channels: List<List<String>>) {
        model.rowCount = 0
        channels.forEach { f ->
            if (f.size >= 11) {
                model.addRow(arrayOf(
                    f[0], f[1], f[4], f[5], "%.0fs".format(f[6].toDoubleOrNull() ?: 0.0),
                    if (f[10] == "1") "oui" else "non",
                ))
            }
        }
    }

    private fun setStatus(title: String, message: String, active: Boolean) {
        status.text = title
        status.foreground = if (active) green else amber
        detail.text = message
    }
}

private fun parseChannels(raw: String): List<List<String>> =
    raw.lineSequence().filter { it.isNotBlank() }.map { it.split('\t') }.toList()

private fun parsePvt(raw: String): String {
    val f = raw.split('\t')
    if (f.size < 7) return "Pas de position calculée"
    val lat = f[1].toDoubleOrNull() ?: return "Solution PVT invalide"
    val lon = f[2].toDoubleOrNull() ?: return "Solution PVT invalide"
    val height = f[3].toDoubleOrNull() ?: return "Solution PVT invalide"
    val used = f[4].toIntOrNull() ?: 0
    val quality = f[6].toIntOrNull() ?: 0
    if (quality == 0) return "Pas de fix · $used satellites utilisés"
    return "Fix · %.7f°, %.7f° · %.1f m · %d satellites".format(lat, lon, height, used)
}

private fun detectBursts(wf: FloatArray, nfft: Int, rows: Int, fs: Double, lo: Double): List<IridiumBurst> {
    if (rows < 2 || fs <= 0.0) return emptyList()
    val bandBins = (0 until nfft).filter { bin ->
        val hz = lo + (bin - nfft / 2.0) * fs / nfft
        hz in 1_616e6..1_626.5e6
    }
    if (bandBins.isEmpty()) return emptyList()
    val floors = HashMap<Int, Float>(bandBins.size)
    bandBins.forEach { bin ->
        val levels = FloatArray(rows) { wf[it * nfft + bin] }
        levels.sort()
        floors[bin] = levels[rows / 2]
    }
    data class Hit(val row: Int, val bin: Int, val snr: Float)
    val hits = ArrayList<Hit>()
    for (row in 0 until rows) {
        var best = 8f
        var bestBin = -1
        bandBins.forEach { bin ->
            val snr = wf[row * nfft + bin] - (floors[bin] ?: 0f)
            if (snr > best) {
                best = snr
                bestBin = bin
            }
        }
        if (bestBin >= 0) hits += Hit(row, bestBin, best)
    }
    val rowMs = 100.0 / rows
    val bursts = ArrayList<IridiumBurst>()
    var start = 0
    while (start < hits.size) {
        var end = start
        while (end + 1 < hits.size &&
            hits[end + 1].row == hits[end].row + 1 &&
            abs(hits[end + 1].bin - hits[end].bin) <= 3
        ) end++
        val duration = (end - start + 1) * rowMs
        if (duration in 1.0..60.0) {
            val group = hits.subList(start, end + 1)
            bursts += IridiumBurst(
                row = group.first().row,
                bin = group.map { it.bin }.average().toInt(),
                snrDb = group.maxOf { it.snr },
                durationMs = duration,
            )
        }
        start = end + 1
    }
    return bursts
}

private class SpectrumPanel : JPanel() {
    @Volatile private var psd = FloatArray(0)
    @Volatile private var fs = 0.0
    @Volatile private var lo = 0.0

    init {
        background = bg
        preferredSize = Dimension(900, 520)
    }

    fun setData(data: FloatArray, sampleRate: Double, localOscillator: Double) {
        psd = data
        fs = sampleRate
        lo = localOscillator
        repaint()
    }

    override fun paintComponent(g: Graphics) {
        super.paintComponent(g)
        val g2 = g.create() as Graphics2D
        g2.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON)
        val x0 = 64; val y0 = 24; val w = width - 92; val h = height - 78
        g2.color = line
        for (i in 0..4) {
            val y = y0 + h * i / 4
            g2.drawLine(x0, y, x0 + w, y)
        }
        val values = psd
        if (values.size > 1) {
            val minV = values.minOrNull() ?: -120f
            val maxV = max(values.maxOrNull() ?: 0f, minV + 1f)
            g2.color = green
            for (i in 1 until values.size) {
                val xa = x0 + w * (i - 1) / (values.size - 1)
                val xb = x0 + w * i / (values.size - 1)
                val ya = y0 + h - ((values[i - 1] - minV) / (maxV - minV) * h).toInt()
                val yb = y0 + h - ((values[i] - minV) / (maxV - minV) * h).toInt()
                g2.drawLine(xa, ya, xb, yb)
            }
        }
        g2.color = muted
        g2.font = Font(Font.MONOSPACED, Font.PLAIN, 12)
        g2.drawString("Fréquence relative au LO · LO %.3f MHz · Fs %.3f MHz".format(lo / 1e6, fs / 1e6), x0, height - 18)
        g2.drawString("Puissance (dB/Hz)", 8, y0 + h / 2)
        g2.dispose()
    }
}

private class WaterfallPanel : JPanel() {
    @Volatile private var data = FloatArray(0)
    @Volatile private var nfft = 0
    @Volatile private var rows = 0
    @Volatile private var fs = 0.0
    @Volatile private var lo = 0.0
    @Volatile private var bursts = emptyList<IridiumBurst>()

    init {
        background = bg
        preferredSize = Dimension(900, 560)
    }

    fun setData(
        values: FloatArray,
        fftSize: Int,
        rowCount: Int,
        sampleRate: Double,
        localOscillator: Double,
        detectedBursts: List<IridiumBurst>,
    ) {
        data = values
        nfft = fftSize
        rows = rowCount
        fs = sampleRate
        lo = localOscillator
        bursts = detectedBursts
        repaint()
    }

    override fun paintComponent(g: Graphics) {
        super.paintComponent(g)
        val g2 = g.create() as Graphics2D
        val values = data
        val fft = nfft
        val count = rows
        if (fft <= 0 || count <= 0 || values.size < fft * count) {
            g2.color = muted
            g2.drawString("Démarre avec la configuration Iridium et observe le spectre ici.", 24, 36)
            g2.dispose()
            return
        }
        val first = (0 until fft).firstOrNull { abs(lo + (it - fft / 2.0) * fs / fft - 1_616e6) < fs / fft } ?: 0
        val last = (0 until fft).lastOrNull { abs(lo + (it - fft / 2.0) * fs / fft - 1_626.5e6) < fs / fft } ?: (fft - 1)
        val x0 = 58; val y0 = 20; val plotW = width - 126; val plotH = height - 74
        val floorDb = values.minOrNull() ?: 0f
        val ceiling = max(values.maxOrNull() ?: (floorDb + 1f), floorDb + 12f)
        val image = java.awt.image.BufferedImage(max(1, last - first + 1), count, java.awt.image.BufferedImage.TYPE_INT_RGB)
        for (r in 0 until count) for (k in first..last) {
            val t = ((values[r * fft + k] - floorDb) / (ceiling - floorDb)).coerceIn(0f, 1f)
            val color = waterfallColor(t)
            image.setRGB(k - first, r, color.rgb)
        }
        g2.drawImage(image, x0, y0, plotW, plotH, null)
        g2.color = Color(130, 168, 194, 130)
        for (i in 0..4) {
            val x = x0 + plotW * i / 4
            val y = y0 + plotH * i / 4
            g2.drawLine(x, y0, x, y0 + plotH)
            g2.drawLine(x0, y, x0 + plotW, y)
        }
        g2.color = ink
        g2.font = Font(Font.MONOSPACED, Font.PLAIN, 11)
        listOf("1616", "1618.6", "1621.25", "1623.9", "1626.5").forEachIndexed { i, label ->
            val x = x0 + plotW * i / 4
            g2.drawString(label, x - 18, y0 + plotH + 18)
        }
        g2.drawString("Puissance relative (dB) · %.1f à %.1f".format(floorDb, ceiling), x0, height - 14)
        g2.color = Color(231, 79, 73)
        bursts.forEach { burst ->
            val x = x0 + (burst.bin - first).coerceIn(0, last - first) * plotW / (last - first).coerceAtLeast(1)
            val y = y0 + burst.row * plotH / count
            g2.drawOval(x - 4, y - 4, 8, 8)
        }
        g2.drawString("${bursts.size} burst(s) détecté(s) · seuil 8 dB au-dessus du fond", x0, y0 + 16)
        g2.dispose()
    }
}

private fun waterfallColor(t: Float): Color {
    val x = t.coerceIn(0f, 1f)
    return when {
        x < 0.35f -> Color(0f, 0.10f + 0.7f * x / 0.35f, 0.24f + 0.7f * x / 0.35f)
        x < 0.70f -> Color((x - 0.35f) / 0.35f, 0.82f, 0.94f - (x - 0.35f) / 0.35f * 0.7f)
        else -> Color(1f, 0.82f - (x - 0.7f) / 0.3f * 0.65f, 0.24f - (x - 0.7f) / 0.3f * 0.18f)
    }
}

fun main(args: Array<String>) {
    if ("--native-info" in args) {
        NativeSdr.nativeInit("")
        println("PocketSDR ${NativeSdr.nativeGetVersion()}")
        return
    }
    try {
        UIManager.setLookAndFeel(UIManager.getCrossPlatformLookAndFeelClassName())
    } catch (_: Exception) {
        // Swing's default look and feel remains usable if the system theme is unavailable.
    }
    SwingUtilities.invokeLater {
        DesktopReceiverUi().apply {
            contentPane.background = bg
            isVisible = true
        }
    }
}
