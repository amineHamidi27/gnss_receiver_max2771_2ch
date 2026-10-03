#!/usr/bin/env python3
# -*- coding: utf-8 -*-

#
# SPDX-License-Identifier: GPL-3.0
#
# GNU Radio Python Flow Graph
# Title: Recepteur GPS L1 C/A (PVT) - Pocket SDR
# Author: amine
# Description: Recepteur GPS L1 C/A complet (PVT) - capture Pocket SDR ch1.bin INT8X2
# GNU Radio version: 3.10.9.2

from PyQt5 import Qt
from gnuradio import qtgui
from gnuradio import blocks
import pmt
from gnuradio import filter
from gnuradio.filter import firdes
from gnuradio import gnss
from gnuradio import gr
from gnuradio.fft import window
import sys
import signal
from PyQt5 import Qt
from argparse import ArgumentParser
from gnuradio.eng_arg import eng_float, intx
from gnuradio import eng_notation
import sip



class gnss_gps_receiver(gr.top_block, Qt.QWidget):

    def __init__(self):
        gr.top_block.__init__(self, "Recepteur GPS L1 C/A (PVT) - Pocket SDR", catch_exceptions=True)
        Qt.QWidget.__init__(self)
        self.setWindowTitle("Recepteur GPS L1 C/A (PVT) - Pocket SDR")
        qtgui.util.check_set_qss()
        try:
            self.setWindowIcon(Qt.QIcon.fromTheme('gnuradio-grc'))
        except BaseException as exc:
            print(f"Qt GUI: Could not set Icon: {str(exc)}", file=sys.stderr)
        self.top_scroll_layout = Qt.QVBoxLayout()
        self.setLayout(self.top_scroll_layout)
        self.top_scroll = Qt.QScrollArea()
        self.top_scroll.setFrameStyle(Qt.QFrame.NoFrame)
        self.top_scroll_layout.addWidget(self.top_scroll)
        self.top_scroll.setWidgetResizable(True)
        self.top_widget = Qt.QWidget()
        self.top_scroll.setWidget(self.top_widget)
        self.top_layout = Qt.QVBoxLayout(self.top_widget)
        self.top_grid_layout = Qt.QGridLayout()
        self.top_layout.addLayout(self.top_grid_layout)

        self.settings = Qt.QSettings("GNU Radio", "gnss_gps_receiver")

        try:
            geometry = self.settings.value("geometry")
            if geometry:
                self.restoreGeometry(geometry)
        except BaseException as exc:
            print(f"Qt GUI: Could not restore geometry: {str(exc)}", file=sys.stderr)

        ##################################################
        # Variables
        ##################################################
        self.fs_in = fs_in = 8000000
        self.decim = decim = 6
        self.samp_rate = samp_rate = fs_in//decim
        self.vector_length = vector_length = samp_rate//1000
        self.svid = svid = 1
        self.capture_file = capture_file = "/home/amine/Desktop/PocketSDR-master/PocketSDR-master/app/pocket_dump/ch1.bin"

        ##################################################
        # Blocks
        ##################################################

        self.rational_resampler_xxx_1 = filter.rational_resampler_fff(
                interpolation=1,
                decimation=20,
                taps=[],
                fractional_bw=0)
        self.rational_resampler_xxx_0 = filter.rational_resampler_ccc(
                interpolation=1,
                decimation=decim,
                taps=[],
                fractional_bw=0)
        self.qtgui_time_sink_x_1 = qtgui.time_sink_f(
            256, #size
            50, #samp_rate
            "Doppler (Hz)", #name
            1, #number of inputs
            None # parent
        )
        self.qtgui_time_sink_x_1.set_update_time(0.10)
        self.qtgui_time_sink_x_1.set_y_axis(-5000, 5000)

        self.qtgui_time_sink_x_1.set_y_label('Hz', "")

        self.qtgui_time_sink_x_1.enable_tags(False)
        self.qtgui_time_sink_x_1.set_trigger_mode(qtgui.TRIG_MODE_FREE, qtgui.TRIG_SLOPE_POS, 0.0, 0, 0, "")
        self.qtgui_time_sink_x_1.enable_autoscale(True)
        self.qtgui_time_sink_x_1.enable_grid(False)
        self.qtgui_time_sink_x_1.enable_axis_labels(True)
        self.qtgui_time_sink_x_1.enable_control_panel(False)
        self.qtgui_time_sink_x_1.enable_stem_plot(False)


        labels = ['Doppler', 'Signal 2', 'Signal 3', 'Signal 4', 'Signal 5',
            'Signal 6', 'Signal 7', 'Signal 8', 'Signal 9', 'Signal 10']
        widths = [1, 1, 1, 1, 1,
            1, 1, 1, 1, 1]
        colors = ['blue', 'red', 'green', 'black', 'cyan',
            'magenta', 'yellow', 'dark red', 'dark green', 'dark blue']
        alphas = [1.0, 1.0, 1.0, 1.0, 1.0,
            1.0, 1.0, 1.0, 1.0, 1.0]
        styles = [1, 1, 1, 1, 1,
            1, 1, 1, 1, 1]
        markers = [-1, 0, -1, -1, -1,
            -1, -1, -1, -1, -1]


        for i in range(1):
            if len(labels[i]) == 0:
                self.qtgui_time_sink_x_1.set_line_label(i, "Data {0}".format(i))
            else:
                self.qtgui_time_sink_x_1.set_line_label(i, labels[i])
            self.qtgui_time_sink_x_1.set_line_width(i, widths[i])
            self.qtgui_time_sink_x_1.set_line_color(i, colors[i])
            self.qtgui_time_sink_x_1.set_line_style(i, styles[i])
            self.qtgui_time_sink_x_1.set_line_marker(i, markers[i])
            self.qtgui_time_sink_x_1.set_line_alpha(i, alphas[i])

        self._qtgui_time_sink_x_1_win = sip.wrapinstance(self.qtgui_time_sink_x_1.qwidget(), Qt.QWidget)
        self.top_layout.addWidget(self._qtgui_time_sink_x_1_win)
        self.qtgui_time_sink_x_0 = qtgui.time_sink_c(
            200, #size
            1000, #samp_rate
            "Prompt I/Q", #name
            1, #number of inputs
            None # parent
        )
        self.qtgui_time_sink_x_0.set_update_time(0.10)
        self.qtgui_time_sink_x_0.set_y_axis(-2, 2)

        self.qtgui_time_sink_x_0.set_y_label('Amplitude', "")

        self.qtgui_time_sink_x_0.enable_tags(False)
        self.qtgui_time_sink_x_0.set_trigger_mode(qtgui.TRIG_MODE_FREE, qtgui.TRIG_SLOPE_POS, 0.0, 0, 0, "")
        self.qtgui_time_sink_x_0.enable_autoscale(True)
        self.qtgui_time_sink_x_0.enable_grid(False)
        self.qtgui_time_sink_x_0.enable_axis_labels(True)
        self.qtgui_time_sink_x_0.enable_control_panel(False)
        self.qtgui_time_sink_x_0.enable_stem_plot(False)


        labels = ['Signal 1', 'Signal 2', 'Signal 3', 'Signal 4', 'Signal 5',
            'Signal 6', 'Signal 7', 'Signal 8', 'Signal 9', 'Signal 10']
        widths = [1, 1, 1, 1, 1,
            1, 1, 1, 1, 1]
        colors = ['blue', 'red', 'green', 'black', 'cyan',
            'magenta', 'yellow', 'dark red', 'dark green', 'dark blue']
        alphas = [1.0, 1.0, 1.0, 1.0, 1.0,
            1.0, 1.0, 1.0, 1.0, 1.0]
        styles = [1, 1, 1, 1, 1,
            1, 1, 1, 1, 1]
        markers = [0, 0, -1, -1, -1,
            -1, -1, -1, -1, -1]


        for i in range(2):
            if len(labels[i]) == 0:
                if (i % 2 == 0):
                    self.qtgui_time_sink_x_0.set_line_label(i, "Re{{Data {0}}}".format(i/2))
                else:
                    self.qtgui_time_sink_x_0.set_line_label(i, "Im{{Data {0}}}".format(i/2))
            else:
                self.qtgui_time_sink_x_0.set_line_label(i, labels[i])
            self.qtgui_time_sink_x_0.set_line_width(i, widths[i])
            self.qtgui_time_sink_x_0.set_line_color(i, colors[i])
            self.qtgui_time_sink_x_0.set_line_style(i, styles[i])
            self.qtgui_time_sink_x_0.set_line_marker(i, markers[i])
            self.qtgui_time_sink_x_0.set_line_alpha(i, alphas[i])

        self._qtgui_time_sink_x_0_win = sip.wrapinstance(self.qtgui_time_sink_x_0.qwidget(), Qt.QWidget)
        self.top_layout.addWidget(self._qtgui_time_sink_x_0_win)
        self.gnss_type_converter_0_0_0 = gnss.f64_to_f32(1)
        self.gnss_type_converter_0 = gnss.fc64_to_fc32(1)
        self.gnss_pvt_satellite_0 = gnss.pvt_satellite()
        self.gnss_pvt_satellite_0.set_acq_params(gnss.NAVIGATION_SYSTEM_GPS, svid)
        self.gnss_number_file_sink_0_0_2 = gnss.number_file_sink_f64(1, "doppler_shift_evaluated.dat", "\n")
        self.gnss_number_file_sink_0_0_1 = gnss.number_file_sink_f64(1, '/dev/null', "\n")
        self.gnss_number_file_sink_0_0_0 = gnss.number_file_sink_f32(1, "doppler_shift_measured.dat", "\n")
        self.gnss_number_file_sink_0_0 = gnss.number_file_sink_f64(3, "satellite_velocities.dat", "\n")
        self.gnss_number_file_sink_0 = gnss.number_file_sink_f64(3, "satellite_positions.dat", "\n")
        self.gnss_nav_message_decoder_0 = gnss.nav_message_decoder()
        self.gnss_nav_message_decoder_0.set_acq_params(gnss.NAVIGATION_SYSTEM_GPS, svid)
        self.gnss_doppler_shift_0 = gnss.doppler_shift(3860250, 1405016, 4862942)
        self.gnss_ca_symbols_to_nav_bits_0 = gnss.ca_symbols_to_nav_bits()
        self.gnss_acquisition_and_tracking_0 = gnss.acquisition_and_tracking(samp_rate, 4.0, 40.0, 2.0, 35.0)
        self.gnss_acquisition_and_tracking_0.set_acq_params(gnss.NAVIGATION_SYSTEM_GPS, svid)
        self.blocks_throttle_0 = blocks.throttle(gr.sizeof_gr_complex*1, samp_rate,True)
        self.blocks_interleaved_char_to_complex_0 = blocks.interleaved_char_to_complex(False,128.0)
        self.blocks_file_source_0 = blocks.file_source(gr.sizeof_char*1, capture_file, True, 0, 0)
        self.blocks_file_source_0.set_begin_tag(pmt.PMT_NIL)


        ##################################################
        # Connections
        ##################################################
        self.msg_connect((self.gnss_nav_message_decoder_0, 'ephemeris'), (self.gnss_pvt_satellite_0, 'ephemeris'))
        self.msg_connect((self.gnss_nav_message_decoder_0, 'clock'), (self.gnss_pvt_satellite_0, 'clock'))
        self.connect((self.blocks_file_source_0, 0), (self.blocks_interleaved_char_to_complex_0, 0))
        self.connect((self.blocks_interleaved_char_to_complex_0, 0), (self.rational_resampler_xxx_0, 0))
        self.connect((self.blocks_throttle_0, 0), (self.gnss_acquisition_and_tracking_0, 0))
        self.connect((self.gnss_acquisition_and_tracking_0, 0), (self.gnss_ca_symbols_to_nav_bits_0, 0))
        self.connect((self.gnss_acquisition_and_tracking_0, 0), (self.gnss_type_converter_0, 0))
        self.connect((self.gnss_acquisition_and_tracking_0, 1), (self.gnss_type_converter_0_0_0, 0))
        self.connect((self.gnss_ca_symbols_to_nav_bits_0, 0), (self.gnss_nav_message_decoder_0, 0))
        self.connect((self.gnss_doppler_shift_0, 0), (self.gnss_number_file_sink_0_0_2, 0))
        self.connect((self.gnss_nav_message_decoder_0, 0), (self.gnss_pvt_satellite_0, 0))
        self.connect((self.gnss_pvt_satellite_0, 0), (self.gnss_doppler_shift_0, 0))
        self.connect((self.gnss_pvt_satellite_0, 0), (self.gnss_number_file_sink_0, 0))
        self.connect((self.gnss_pvt_satellite_0, 1), (self.gnss_number_file_sink_0_0, 0))
        self.connect((self.gnss_pvt_satellite_0, 2), (self.gnss_number_file_sink_0_0_1, 0))
        self.connect((self.gnss_type_converter_0, 0), (self.qtgui_time_sink_x_0, 0))
        self.connect((self.gnss_type_converter_0_0_0, 0), (self.rational_resampler_xxx_1, 0))
        self.connect((self.rational_resampler_xxx_0, 0), (self.blocks_throttle_0, 0))
        self.connect((self.rational_resampler_xxx_1, 0), (self.gnss_number_file_sink_0_0_0, 0))
        self.connect((self.rational_resampler_xxx_1, 0), (self.qtgui_time_sink_x_1, 0))


    def closeEvent(self, event):
        self.settings = Qt.QSettings("GNU Radio", "gnss_gps_receiver")
        self.settings.setValue("geometry", self.saveGeometry())
        self.stop()
        self.wait()

        event.accept()

    def get_fs_in(self):
        return self.fs_in

    def set_fs_in(self, fs_in):
        self.fs_in = fs_in
        self.set_samp_rate(self.fs_in//self.decim)

    def get_decim(self):
        return self.decim

    def set_decim(self, decim):
        self.decim = decim
        self.set_samp_rate(self.fs_in//self.decim)

    def get_samp_rate(self):
        return self.samp_rate

    def set_samp_rate(self, samp_rate):
        self.samp_rate = samp_rate
        self.set_vector_length(self.samp_rate//1000)
        self.blocks_throttle_0.set_sample_rate(self.samp_rate)

    def get_vector_length(self):
        return self.vector_length

    def set_vector_length(self, vector_length):
        self.vector_length = vector_length

    def get_svid(self):
        return self.svid

    def set_svid(self, svid):
        self.svid = svid

    def get_capture_file(self):
        return self.capture_file

    def set_capture_file(self, capture_file):
        self.capture_file = capture_file
        self.blocks_file_source_0.open(self.capture_file, True)




def main(top_block_cls=gnss_gps_receiver, options=None):

    qapp = Qt.QApplication(sys.argv)

    tb = top_block_cls()

    tb.start()

    tb.show()

    def sig_handler(sig=None, frame=None):
        tb.stop()
        tb.wait()

        Qt.QApplication.quit()

    signal.signal(signal.SIGINT, sig_handler)
    signal.signal(signal.SIGTERM, sig_handler)

    timer = Qt.QTimer()
    timer.start(500)
    timer.timeout.connect(lambda: None)

    qapp.exec_()

if __name__ == '__main__':
    main()
