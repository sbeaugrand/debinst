# ---------------------------------------------------------------------------- #
## \file CMakeLists.txt
## \author Sebastien Beaugrand
## \brief Seeed XIAO RP2350 + RFM95W
## \note  make xiao  # ou :
##        cmake -S . -B build-xiao -DPICO_SDK_PATH=~/data/tmp/install-build/pico-sdk
##        cmake --build build-xiao
# ---------------------------------------------------------------------------- #
cmake_minimum_required(VERSION 3.18)
if(NOT PICO_BOARD)
    set(PICO_BOARD seeed_xiao_rp2350)
endif()
include(${PICO_SDK_PATH}/pico_sdk_init.cmake)
project(mesh C CXX ASM)
pico_sdk_init()

add_executable(mesh
    mesh.cpp
    hal.cpp
    sx1276.cpp
    aes.cpp
)

target_compile_definitions(mesh PRIVATE MONTAGE_XIAO_RFM95W)
target_compile_options(mesh PRIVATE -Wall -Wextra)
target_link_libraries(mesh pico_stdlib hardware_spi)

pico_enable_stdio_usb(mesh 1)
pico_enable_stdio_uart(mesh 0)
pico_add_extra_outputs(mesh)
