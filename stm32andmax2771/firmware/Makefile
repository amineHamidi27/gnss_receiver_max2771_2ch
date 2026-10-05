# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
#
# Compilation sur PC (tests et rejeu de captures) :
#   make test        tests unitaires
#   make e2e         test complet sur signal GPS synthétique (acquisition -> position)
#   make sim         rejeu d'une capture pocket_dump : ./build/sim capture.bin 12
# Compilation STM32 : voir platform/stm32f7/Makefile

CC      = gcc
CFLAGS  = -O2 -g -Wall -Wextra -std=c99 -D_DEFAULT_SOURCE -Isrc -Itest
LDLIBS  = -lm
B       = build

CORE = $(wildcard src/*.c)
HOST = platform/host/host_platform.c

all: test e2e sim

$(B):
	mkdir -p $(B)

$(B)/test_units: $(CORE) $(HOST) test/test_units.c test/nav_encode.c | $(B)
	$(CC) $(CFLAGS) -o $@ $^ $(LDLIBS)

$(B)/test_e2e: $(CORE) $(HOST) test/test_e2e.c test/nav_encode.c | $(B)
	$(CC) $(CFLAGS) -o $@ $^ $(LDLIBS)

$(B)/sim: $(CORE) $(HOST) platform/host/sim_main.c | $(B)
	$(CC) $(CFLAGS) -o $@ $^ $(LDLIBS)

test: $(B)/test_units
	./$(B)/test_units

e2e: $(B)/test_e2e
	./$(B)/test_e2e

sim: $(B)/sim

clean:
	rm -rf $(B)

.PHONY: all test e2e sim clean
