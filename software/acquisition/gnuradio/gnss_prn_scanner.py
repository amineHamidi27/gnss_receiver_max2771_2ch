#!/usr/bin/env python3
# -*- coding: utf-8 -*-

#
# SPDX-License-Identifier: GPL-3.0
#
# GNU Radio Python Flow Graph
# Title: Scanner multi-PRN GPS L1 (Pocket SDR)
# Author: amine
# Description: Scanner multi-PRN GPS L1 - detecte les satellites visibles dans ch1.bin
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



class gnss_prn_scanner(gr.top_block, Qt.QWidget):

    def __init__(self):
        gr.top_block.__init__(self, "Scanner multi-PRN GPS L1 (Pocket SDR)", catch_exceptions=True)
        Qt.QWidget.__init__(self)
        self.setWindowTitle("Scanner multi-PRN GPS L1 (Pocket SDR)")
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

        self.settings = Qt.QSettings("GNU Radio", "gnss_prn_scanner")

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
        self.decim = decim = 2
        self.samp_rate = samp_rate = fs_in//decim
        self.capture_file = capture_file = "/home/amine/Desktop/PocketSDR-master/PocketSDR-master/app/pocket_dump/ch1.bin"
        self.avg_len = avg_len = 2000

        ##################################################
        # Blocks
        ##################################################

        self.strength_sink_8 = gnss.number_file_sink_f32(1, "strength_prn08.dat", "\n")
        self.strength_sink_7 = gnss.number_file_sink_f32(1, "strength_prn07.dat", "\n")
        self.strength_sink_6 = gnss.number_file_sink_f32(1, "strength_prn06.dat", "\n")
        self.strength_sink_5 = gnss.number_file_sink_f32(1, "strength_prn05.dat", "\n")
        self.strength_sink_4 = gnss.number_file_sink_f32(1, "strength_prn04.dat", "\n")
        self.strength_sink_3 = gnss.number_file_sink_f32(1, "strength_prn03.dat", "\n")
        self.strength_sink_2 = gnss.number_file_sink_f32(1, "strength_prn02.dat", "\n")
        self.strength_sink_1 = gnss.number_file_sink_f32(1, "strength_prn01.dat", "\n")
        self.rational_resampler_xxx_0 = filter.rational_resampler_ccc(
                interpolation=1,
                decimation=decim,
                taps=[],
                fractional_bw=0)
        self.qtgui_number_sink_0 = qtgui.number_sink(
            gr.sizeof_float,
            0,
            qtgui.NUM_GRAPH_HORIZ,
            8,
            None # parent
        )
        self.qtgui_number_sink_0.set_update_time(0.10)
        self.qtgui_number_sink_0.set_title("Force acquisition par PRN")

        labels = ['PRN01', 'PRN02', 'PRN03', 'PRN04', 'PRN05',
            'PRN06', 'PRN07', 'PRN08', 'Signal 9', 'Signal 10']
        units = ['', '', '', '', '',
            '', '', '', '', '']
        colors = [("black", "black"), ("black", "black"), ("black", "black"), ("black", "black"), ("black", "black"),
            ("black", "black"), ("black", "black"), ("black", "black"), ("black", "black"), ("black", "black")]
        factor = [1, 1, 1, 1, 1,
            1, 1, 1, 1, 1]

        for i in range(8):
            self.qtgui_number_sink_0.set_min(i, 0)
            self.qtgui_number_sink_0.set_max(i, 1)
            self.qtgui_number_sink_0.set_color(i, colors[i][0], colors[i][1])
            if len(labels[i]) == 0:
                self.qtgui_number_sink_0.set_label(i, "Data {0}".format(i))
            else:
                self.qtgui_number_sink_0.set_label(i, labels[i])
            self.qtgui_number_sink_0.set_unit(i, units[i])
            self.qtgui_number_sink_0.set_factor(i, factor[i])

        self.qtgui_number_sink_0.enable_autoscale(False)
        self._qtgui_number_sink_0_win = sip.wrapinstance(self.qtgui_number_sink_0.qwidget(), Qt.QWidget)
        self.top_layout.addWidget(self._qtgui_number_sink_0_win)
        self.mov_8 = blocks.moving_average_ff(avg_len, (1.0/avg_len), 4000, 1)
        self.mov_7 = blocks.moving_average_ff(avg_len, (1.0/avg_len), 4000, 1)
        self.mov_6 = blocks.moving_average_ff(avg_len, (1.0/avg_len), 4000, 1)
        self.mov_5 = blocks.moving_average_ff(avg_len, (1.0/avg_len), 4000, 1)
        self.mov_4 = blocks.moving_average_ff(avg_len, (1.0/avg_len), 4000, 1)
        self.mov_3 = blocks.moving_average_ff(avg_len, (1.0/avg_len), 4000, 1)
        self.mov_2 = blocks.moving_average_ff(avg_len, (1.0/avg_len), 4000, 1)
        self.mov_1 = blocks.moving_average_ff(avg_len, (1.0/avg_len), 4000, 1)
        self.mag_8 = blocks.complex_to_mag_squared(1)
        self.mag_7 = blocks.complex_to_mag_squared(1)
        self.mag_6 = blocks.complex_to_mag_squared(1)
        self.mag_5 = blocks.complex_to_mag_squared(1)
        self.mag_4 = blocks.complex_to_mag_squared(1)
        self.mag_3 = blocks.complex_to_mag_squared(1)
        self.mag_2 = blocks.complex_to_mag_squared(1)
        self.mag_1 = blocks.complex_to_mag_squared(1)
        self.doppler_sink_8 = gnss.number_file_sink_f64(1, "doppler_prn08.dat", "\n")
        self.doppler_sink_7 = gnss.number_file_sink_f64(1, "doppler_prn07.dat", "\n")
        self.doppler_sink_6 = gnss.number_file_sink_f64(1, "doppler_prn06.dat", "\n")
        self.doppler_sink_5 = gnss.number_file_sink_f64(1, "doppler_prn05.dat", "\n")
        self.doppler_sink_4 = gnss.number_file_sink_f64(1, "doppler_prn04.dat", "\n")
        self.doppler_sink_3 = gnss.number_file_sink_f64(1, "doppler_prn03.dat", "\n")
        self.doppler_sink_2 = gnss.number_file_sink_f64(1, "doppler_prn02.dat", "\n")
        self.doppler_sink_1 = gnss.number_file_sink_f64(1, "doppler_prn01.dat", "\n")
        self.conv_8 = gnss.fc64_to_fc32(1)
        self.conv_7 = gnss.fc64_to_fc32(1)
        self.conv_6 = gnss.fc64_to_fc32(1)
        self.conv_5 = gnss.fc64_to_fc32(1)
        self.conv_4 = gnss.fc64_to_fc32(1)
        self.conv_3 = gnss.fc64_to_fc32(1)
        self.conv_2 = gnss.fc64_to_fc32(1)
        self.conv_1 = gnss.fc64_to_fc32(1)
        self.blocks_throttle_0 = blocks.throttle(gr.sizeof_gr_complex*1, samp_rate,True)
        self.blocks_interleaved_char_to_complex_0 = blocks.interleaved_char_to_complex(False,128.0)
        self.blocks_file_source_0 = blocks.file_source(gr.sizeof_char*1, capture_file, True, 0, 0)
        self.blocks_file_source_0.set_begin_tag(pmt.PMT_NIL)
        self.acq_8 = gnss.acquisition_and_tracking(samp_rate, 4.0, 40.0, 2.0, 35.0)
        self.acq_8.set_acq_params(gnss.NAVIGATION_SYSTEM_GPS, 8)
        self.acq_7 = gnss.acquisition_and_tracking(samp_rate, 4.0, 40.0, 2.0, 35.0)
        self.acq_7.set_acq_params(gnss.NAVIGATION_SYSTEM_GPS, 7)
        self.acq_6 = gnss.acquisition_and_tracking(samp_rate, 4.0, 40.0, 2.0, 35.0)
        self.acq_6.set_acq_params(gnss.NAVIGATION_SYSTEM_GPS, 6)
        self.acq_5 = gnss.acquisition_and_tracking(samp_rate, 4.0, 40.0, 2.0, 35.0)
        self.acq_5.set_acq_params(gnss.NAVIGATION_SYSTEM_GPS, 5)
        self.acq_4 = gnss.acquisition_and_tracking(samp_rate, 4.0, 40.0, 2.0, 35.0)
        self.acq_4.set_acq_params(gnss.NAVIGATION_SYSTEM_GPS, 4)
        self.acq_3 = gnss.acquisition_and_tracking(samp_rate, 4.0, 40.0, 2.0, 35.0)
        self.acq_3.set_acq_params(gnss.NAVIGATION_SYSTEM_GPS, 3)
        self.acq_2 = gnss.acquisition_and_tracking(samp_rate, 4.0, 40.0, 2.0, 35.0)
        self.acq_2.set_acq_params(gnss.NAVIGATION_SYSTEM_GPS, 2)
        self.acq_1 = gnss.acquisition_and_tracking(samp_rate, 4.0, 40.0, 2.0, 35.0)
        self.acq_1.set_acq_params(gnss.NAVIGATION_SYSTEM_GPS, 1)


        ##################################################
        # Connections
        ##################################################
        self.connect((self.acq_1, 0), (self.conv_1, 0))
        self.connect((self.acq_1, 1), (self.doppler_sink_1, 0))
        self.connect((self.acq_2, 0), (self.conv_2, 0))
        self.connect((self.acq_2, 1), (self.doppler_sink_2, 0))
        self.connect((self.acq_3, 0), (self.conv_3, 0))
        self.connect((self.acq_3, 1), (self.doppler_sink_3, 0))
        self.connect((self.acq_4, 0), (self.conv_4, 0))
        self.connect((self.acq_4, 1), (self.doppler_sink_4, 0))
        self.connect((self.acq_5, 0), (self.conv_5, 0))
        self.connect((self.acq_5, 1), (self.doppler_sink_5, 0))
        self.connect((self.acq_6, 0), (self.conv_6, 0))
        self.connect((self.acq_6, 1), (self.doppler_sink_6, 0))
        self.connect((self.acq_7, 0), (self.conv_7, 0))
        self.connect((self.acq_7, 1), (self.doppler_sink_7, 0))
        self.connect((self.acq_8, 0), (self.conv_8, 0))
        self.connect((self.acq_8, 1), (self.doppler_sink_8, 0))
        self.connect((self.blocks_file_source_0, 0), (self.blocks_interleaved_char_to_complex_0, 0))
        self.connect((self.blocks_interleaved_char_to_complex_0, 0), (self.rational_resampler_xxx_0, 0))
        self.connect((self.blocks_throttle_0, 0), (self.acq_1, 0))
        self.connect((self.blocks_throttle_0, 0), (self.acq_2, 0))
        self.connect((self.blocks_throttle_0, 0), (self.acq_3, 0))
        self.connect((self.blocks_throttle_0, 0), (self.acq_4, 0))
        self.connect((self.blocks_throttle_0, 0), (self.acq_5, 0))
        self.connect((self.blocks_throttle_0, 0), (self.acq_6, 0))
        self.connect((self.blocks_throttle_0, 0), (self.acq_7, 0))
        self.connect((self.blocks_throttle_0, 0), (self.acq_8, 0))
        self.connect((self.conv_1, 0), (self.mag_1, 0))
        self.connect((self.conv_2, 0), (self.mag_2, 0))
        self.connect((self.conv_3, 0), (self.mag_3, 0))
        self.connect((self.conv_4, 0), (self.mag_4, 0))
        self.connect((self.conv_5, 0), (self.mag_5, 0))
        self.connect((self.conv_6, 0), (self.mag_6, 0))
        self.connect((self.conv_7, 0), (self.mag_7, 0))
        self.connect((self.conv_8, 0), (self.mag_8, 0))
        self.connect((self.mag_1, 0), (self.mov_1, 0))
        self.connect((self.mag_2, 0), (self.mov_2, 0))
        self.connect((self.mag_3, 0), (self.mov_3, 0))
        self.connect((self.mag_4, 0), (self.mov_4, 0))
        self.connect((self.mag_5, 0), (self.mov_5, 0))
        self.connect((self.mag_6, 0), (self.mov_6, 0))
        self.connect((self.mag_7, 0), (self.mov_7, 0))
        self.connect((self.mag_8, 0), (self.mov_8, 0))
        self.connect((self.mov_1, 0), (self.qtgui_number_sink_0, 0))
        self.connect((self.mov_1, 0), (self.strength_sink_1, 0))
        self.connect((self.mov_2, 0), (self.qtgui_number_sink_0, 1))
        self.connect((self.mov_2, 0), (self.strength_sink_2, 0))
        self.connect((self.mov_3, 0), (self.qtgui_number_sink_0, 2))
        self.connect((self.mov_3, 0), (self.strength_sink_3, 0))
        self.connect((self.mov_4, 0), (self.qtgui_number_sink_0, 3))
        self.connect((self.mov_4, 0), (self.strength_sink_4, 0))
        self.connect((self.mov_5, 0), (self.qtgui_number_sink_0, 4))
        self.connect((self.mov_5, 0), (self.strength_sink_5, 0))
        self.connect((self.mov_6, 0), (self.qtgui_number_sink_0, 5))
        self.connect((self.mov_6, 0), (self.strength_sink_6, 0))
        self.connect((self.mov_7, 0), (self.qtgui_number_sink_0, 6))
        self.connect((self.mov_7, 0), (self.strength_sink_7, 0))
        self.connect((self.mov_8, 0), (self.qtgui_number_sink_0, 7))
        self.connect((self.mov_8, 0), (self.strength_sink_8, 0))
        self.connect((self.rational_resampler_xxx_0, 0), (self.blocks_throttle_0, 0))


    def closeEvent(self, event):
        self.settings = Qt.QSettings("GNU Radio", "gnss_prn_scanner")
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
        self.blocks_throttle_0.set_sample_rate(self.samp_rate)

    def get_capture_file(self):
        return self.capture_file

    def set_capture_file(self, capture_file):
        self.capture_file = capture_file
        self.blocks_file_source_0.open(self.capture_file, True)

    def get_avg_len(self):
        return self.avg_len

    def set_avg_len(self, avg_len):
        self.avg_len = avg_len
        self.mov_1.set_length_and_scale(self.avg_len, (1.0/self.avg_len))
        self.mov_2.set_length_and_scale(self.avg_len, (1.0/self.avg_len))
        self.mov_3.set_length_and_scale(self.avg_len, (1.0/self.avg_len))
        self.mov_4.set_length_and_scale(self.avg_len, (1.0/self.avg_len))
        self.mov_5.set_length_and_scale(self.avg_len, (1.0/self.avg_len))
        self.mov_6.set_length_and_scale(self.avg_len, (1.0/self.avg_len))
        self.mov_7.set_length_and_scale(self.avg_len, (1.0/self.avg_len))
        self.mov_8.set_length_and_scale(self.avg_len, (1.0/self.avg_len))




def main(top_block_cls=gnss_prn_scanner, options=None):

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
