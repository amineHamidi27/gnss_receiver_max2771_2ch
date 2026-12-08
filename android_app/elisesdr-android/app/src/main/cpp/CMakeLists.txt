# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
# Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
# Uses the Pocket SDR core by Tomoji Takasu (BSD-2-Clause), https://github.com/tomojitakasu/PocketSDR
cmake_minimum_required(VERSION 3.22.1)
project(pocketsdr_android C CXX)

# -----------------------------------------------------------------------------
# Native part of PocketSDR Android:
#   libusb (Android fd wrapping) + RTKLIB + PocketFFT + Pocket SDR core + JNI
# Everything is linked into one shared library: libpocketsdr_jni.so
# -----------------------------------------------------------------------------

set(TP ${CMAKE_CURRENT_SOURCE_DIR}/third_party)

set(CMAKE_C_STANDARD 11)
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_POSITION_INDEPENDENT_CODE ON)

if(NOT CMAKE_BUILD_TYPE)
    set(CMAKE_BUILD_TYPE Release)
endif()
set(CMAKE_C_FLAGS_RELEASE   "-O3")
set(CMAKE_CXX_FLAGS_RELEASE "-O3")
# Debug builds still need optimized correlators to run in real time
set(CMAKE_C_FLAGS_DEBUG     "-O2 -g")
set(CMAKE_CXX_FLAGS_DEBUG   "-O2 -g")

# Pocket SDR includes <libusb-1.0/libusb.h>: expose libusb.h under that path
file(COPY ${TP}/libusb/libusb/libusb.h
     DESTINATION ${CMAKE_CURRENT_BINARY_DIR}/include/libusb-1.0)

# ---- libusb -----------------------------------------------------------------
add_library(usb1 STATIC
    ${TP}/libusb/libusb/core.c
    ${TP}/libusb/libusb/descriptor.c
    ${TP}/libusb/libusb/hotplug.c
    ${TP}/libusb/libusb/io.c
    ${TP}/libusb/libusb/sync.c
    ${TP}/libusb/libusb/strerror.c
    ${TP}/libusb/libusb/os/linux_usbfs.c
    ${TP}/libusb/libusb/os/events_posix.c
    ${TP}/libusb/libusb/os/threads_posix.c
    ${TP}/libusb/libusb/os/linux_netlink.c)
target_include_directories(usb1 PRIVATE
    ${TP}/libusb ${TP}/libusb/libusb ${TP}/libusb/libusb/os)
target_compile_options(usb1 PRIVATE -fvisibility=hidden -w)

# ---- RTKLIB -----------------------------------------------------------------
set(RTK ${TP}/rtklib/src)
add_library(rtk STATIC
    ${RTK}/rtkcmn.c ${RTK}/tides.c ${RTK}/rtkpos.c ${RTK}/geoid.c
    ${RTK}/solution.c ${RTK}/lambda.c ${RTK}/sbas.c ${RTK}/stream.c
    ${RTK}/rcvraw.c ${RTK}/rtcm.c ${RTK}/rtcm2.c ${RTK}/rtcm3.c
    ${RTK}/rtcm3e.c ${RTK}/preceph.c ${RTK}/options.c ${RTK}/pntpos.c
    ${RTK}/ppp.c ${RTK}/ppp_ar.c ${RTK}/ephemeris.c ${RTK}/rinex.c
    ${RTK}/ionex.c ${RTK}/convrnx.c ${RTK}/streamsvr.c
    ${RTK}/rcv/binex.c ${RTK}/rcv/ublox.c ${RTK}/rcv/novatel.c
    ${RTK}/rcv/septentrio.c
    ${TP}/rtklib/rtklib_wrap.c)
target_include_directories(rtk PUBLIC ${RTK})
target_compile_definitions(rtk PUBLIC SVR_REUSEADDR TRACE)
# single-point positioning: GPS-Galileo offset held near 0 so that 4 satellites suffice (pntpos.c)
target_compile_definitions(rtk PRIVATE ELISESDR_ISB_CONSTRAINT)
# single-point positioning: group delay scaled to the frequency of the pseudorange (L2/L5/G2/E5 in the L1 slot)
target_compile_definitions(rtk PRIVATE ELISESDR_TGD_FREQ)
# opt-in RTK extensions (rtkext.h, g_rtkext all zero = stock RTKLIB); the app sets minnb (minimum DD
# ambiguities, default 8) and N2 (C/N0 weighting, default off) through rtk_engine.c
target_compile_definitions(rtk PRIVATE ELISESDR_RTK_EXT)
target_compile_options(rtk PRIVATE -std=gnu99 -w)

# ---- PocketFFT --------------------------------------------------------------
add_library(pocketfft STATIC ${TP}/pocketfft/pocketfft_wrap.cpp)
target_include_directories(pocketfft PUBLIC ${TP}/pocketfft)
target_compile_definitions(pocketfft PRIVATE POCKETFFT_CACHE_SIZE=96000)
target_compile_options(pocketfft PRIVATE -w)

# ---- Pocket SDR core --------------------------------------------------------
set(PS ${TP}/pocketsdr/src)
add_library(pocketsdr STATIC
    ${PS}/sdr_cmn.c ${PS}/sdr_func.c ${PS}/sdr_code.c ${PS}/sdr_code_gal.c
    ${PS}/sdr_ch.c ${PS}/sdr_nav.c ${PS}/sdr_pvt.c ${PS}/sdr_rcv.c
    ${PS}/sdr_fec.c ${PS}/sdr_ldpc.c ${PS}/sdr_nb_ldpc.c ${PS}/sdr_usb.c
    ${PS}/sdr_dev.c ${PS}/sdr_conf.c ${PS}/sdr_sdev.c ${PS}/sdr_array.c
    # EliseSDR: Hatch smoothing with slope check, static EKF (app/src/main/cpp)
    ${CMAKE_CURRENT_SOURCE_DIR}/hatch_smooth.c ${CMAKE_CURRENT_SOURCE_DIR}/ekf_pvt.c)
target_include_directories(pocketsdr PUBLIC
    ${CMAKE_CURRENT_SOURCE_DIR} ${PS} ${CMAKE_CURRENT_BINARY_DIR}/include)
target_link_libraries(pocketsdr PUBLIC rtk pocketfft usb1)
target_compile_options(pocketsdr PRIVATE -Wno-unused-parameter -w)
if(ANDROID)
    target_compile_definitions(pocketsdr PUBLIC ANDROID)
endif()
# per-epoch RTK hook (rtk_engine.c) and IF interference hook (ifm.c), Android and Linux desktop
target_compile_definitions(pocketsdr PUBLIC ELISESDR_HOOKS)
# SIMD: NEON on arm64 (Pocket SDR already ships NEON kernels),
# AVX2 on x86_64 host builds, generic C otherwise.
if(CMAKE_SYSTEM_PROCESSOR MATCHES "aarch64|arm64")
    target_compile_definitions(pocketsdr PUBLIC NEON)
    # Most phones since 2018 (Cortex-A75+) have the dot-product extension.
    # Enable it with -DPOCKETSDR_DOTPROD=ON for faster correlators.
    option(POCKETSDR_DOTPROD "Use ARMv8.2 dot-product instructions" OFF)
    if(POCKETSDR_DOTPROD)
        target_compile_options(pocketsdr PRIVATE -march=armv8.2-a+dotprod)
    endif()
elseif(CMAKE_SYSTEM_PROCESSOR MATCHES "x86_64|AMD64" AND NOT ANDROID)
    # AVX2 only if the build machine supports it: the desktop library is built and
    # run on the same PC. Older CPUs (e.g. Ivy Bridge i5-3610ME, AVX without AVX2)
    # crash with SIGILL in sdr_func_init otherwise. Override with -DPOCKETSDR_AVX2=ON/OFF.
    if(NOT DEFINED POCKETSDR_AVX2)
        include(CheckCSourceRuns)
        check_c_source_runs("
            int main(void) {
                __builtin_cpu_init();
                return (__builtin_cpu_supports(\"avx2\") && __builtin_cpu_supports(\"fma\")) ? 0 : 1;
            }" HOST_HAS_AVX2)
        set(POCKETSDR_AVX2 ${HOST_HAS_AVX2})
    endif()
    if(POCKETSDR_AVX2)
        message(STATUS "pocketsdr: AVX2 kernels enabled")
        target_compile_definitions(pocketsdr PUBLIC AVX2)
        target_compile_options(pocketsdr PRIVATE -mavx2 -mfma)
    else()
        message(STATUS "pocketsdr: no AVX2 on this CPU, generic C kernels")
    endif()
endif()

# ---- JNI bridge -------------------------------------------------------------
add_library(pocketsdr_jni SHARED pocketsdr_jni.c rtk_engine.c slip_tdcp.c ifm.c iridium_bursts.c)
target_link_libraries(pocketsdr_jni PRIVATE pocketsdr)
if(ANDROID)
    find_library(log-lib log)
    target_link_libraries(pocketsdr_jni PRIVATE ${log-lib})
else()
    # Host build: Linux desktop app (linux_app/elisesdr-desktop)
    find_package(JNI REQUIRED)
    target_include_directories(pocketsdr_jni PRIVATE ${JNI_INCLUDE_DIRS})
    find_package(Threads REQUIRED)
    target_link_libraries(pocketsdr_jni PRIVATE Threads::Threads m)
endif()

# ---- Iridium voice (optional) -----------------------------------------------
# libir77voice.so: osmo-ir77 AMBE vocoder (AGPL-3.0-or-later) + JNI for AmbeDecoder.kt.
# Separate library so that it can be left out: -DIRIDIUM_VOICE=OFF (release builds can disable it,
# see app/build.gradle.kts and README_voice.md). AMBE is DVSI-patented.
option(IRIDIUM_VOICE "Build the Iridium AMBE vocoder (libir77voice)" ON)
if(IRIDIUM_VOICE)
    set(IR77 ${TP}/osmo-ir77/codec)
    add_library(ir77voice SHARED
        native-lib.cpp ir77_voice.c
        ${IR77}/ambe.c ${IR77}/ecc.c ${IR77}/frame.c ${IR77}/math.c
        ${IR77}/synth.c ${IR77}/tables.c ${IR77}/tone.c)
    target_include_directories(ir77voice PRIVATE ${IR77} ${CMAKE_CURRENT_SOURCE_DIR})
    set_source_files_properties(
        ${IR77}/ambe.c ${IR77}/ecc.c ${IR77}/frame.c ${IR77}/math.c
        ${IR77}/synth.c ${IR77}/tables.c ${IR77}/tone.c
        PROPERTIES COMPILE_OPTIONS "-w")
    if(ANDROID)
        target_link_libraries(ir77voice PRIVATE m)
    else()
        target_include_directories(ir77voice PRIVATE ${JNI_INCLUDE_DIRS})
        target_link_libraries(ir77voice PRIVATE m)
    endif()
endif()
