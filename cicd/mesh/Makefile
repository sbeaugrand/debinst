# ---------------------------------------------------------------------------- #
## \file Makefile
## \author Sebastien Beaugrand
## \note Arduino Uno + Dragino LoRa Shield :
##       sudo apt install arduino-core-avr  # A_VER = -DARDUINO=10807
##       make PROJECT=mesh hex
##       make PROJECT=mesh flash
##       xterm -e "screen /dev/ttyACM0 115200" &
##       ctr-a \
## \note Seeed XIAO RP2350 + RFM95W (pico-sdk, voir CMakeLists.txt) :
##       make xiao
##       make xiao-flash
# ---------------------------------------------------------------------------- #
A_VER = -DARDUINO=10807
ATMEL = atmega328p
FLAGS = -DF_CPU=16000000L -DMONTAGE_UNO_DRAGINO
PROG ?= arduino -P/dev/ttyACM0

ARDUINO = /usr/share/arduino/hardware/arduino
CORE    = $(ARDUINO)/avr/cores/arduino
PINS    = $(ARDUINO)/avr/variants/standard
FLAGS  += -I$(CORE) -I$(PINS)

LSPI   = $(ARDUINO)/avr/libraries/SPI/src
FLAGS += -I$(LSPI) $(A_VER)

CPPCHECKINC = $(A_VER) -DMONTAGE_UNO_DRAGINO

CXXFLAGS += -fno-threadsafe-statics

TARGETS = "| xiao | xiao-flash"

OBJECTS += $(PROJECT).o
OBJECTS += hal.o
OBJECTS += sx1276.o
OBJECTS += aes.o
OBJECTS += core_main.o
OBJECTS += core_wiring.o
OBJECTS += core_wiring_digital.o
OBJECTS += core_HardwareSerial.o
OBJECTS += core_HardwareSerial0.o
OBJECTS += core_Print.o
OBJECTS += core_hooks.o
OBJECTS += lspi_SPI.o
include ../makefiles/avr.mk

build/lspi_%.o: $(LSPI)/%.cpp
	$(COMPILE.cpp) $(OUTPUT_OPTION) $<

PICO_SDK_PATH ?= $(HOME)/data/tmp/install-build/pico-sdk

.PHONY: xiao
xiao:
	cmake -S . -B build-xiao -DPICO_SDK_PATH=$(PICO_SDK_PATH)
	cmake --build build-xiao -j`nproc`

.PHONY: xiao-flash
xiao-flash: xiao
	sudo picotool load -fx build-xiao/mesh.uf2

.PHONY: bom
bom: README.md
	@../makefiles/bom.awk $< | tee build/$<
	@cp build/$< $<
