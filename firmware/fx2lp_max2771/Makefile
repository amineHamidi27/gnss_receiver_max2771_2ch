# fx2lib : sous-module third_party/max2771_fx2lp (git submodule update --init --recursive),
# sinon copie locale, sinon : make FX2LIBDIR=/chemin/vers/fx2lib/
FX2LIB_SUBMODULE := ../../third_party/max2771_fx2lp/FX2LP/fx2lib/
FX2LIB_LOCAL     := $(HOME)/Desktop/Project_Mic/projectff/max2771_fx2lp/FX2LP/fx2lib/
FX2LIBDIR ?= $(if $(wildcard $(FX2LIB_SUBMODULE)lib/fx2.mk),$(FX2LIB_SUBMODULE),$(FX2LIB_LOCAL))

ifeq ($(wildcard $(FX2LIBDIR)lib/fx2.mk),)
$(error fx2lib introuvable dans $(FX2LIBDIR) - lancer 'git submodule update --init --recursive' ou 'make FX2LIBDIR=/chemin/vers/fx2lib/')
endif

BASENAME=my_fw
SOURCES=main.c ad9851.c board.c eeprom_storage.c max2771.c usb_vendor.c
A51_SOURCES=dscr.a51
PID=0x1004

include $(FX2LIBDIR)lib/fx2.mk
