# ---------------------------------------------------------------------------- #
## \file CMakeLists.txt
## \author Sebastien Beaugrand
## \sa http://beaugrand.chez.com/
## \copyright CeCILL 2.1 Free Software license
# ---------------------------------------------------------------------------- #
cmake_minimum_required(VERSION 3.18)
include(${PICO_SDK_PATH}/pico_sdk_init.cmake)
project(rc-switch)
pico_sdk_init()

add_subdirectory(../CH9120 CH9120)
include_directories(../CH9120)

add_executable(main
    main.c
    aes.c
)

target_link_libraries(main CH9120 hardware_pio pico_rand)

# AES-128 key shared with client.py : 32 hexadecimal digits in aes.key
# (not versioned), generated with :
# python3 -c 'import secrets; print(secrets.token_hex(16))' > aes.key
set(AES_KEY_FILE ${CMAKE_CURRENT_LIST_DIR}/aes.key)
if(NOT EXISTS ${AES_KEY_FILE})
    message(FATAL_ERROR "${AES_KEY_FILE} missing, see CMakeLists.txt")
endif()
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS ${AES_KEY_FILE})
file(READ ${AES_KEY_FILE} AES_KEY)
string(STRIP "${AES_KEY}" AES_KEY)
if(NOT AES_KEY MATCHES "^[0-9a-fA-F]+$")
    message(FATAL_ERROR "${AES_KEY_FILE} : 32 hexadecimal digits expected")
endif()
string(LENGTH "${AES_KEY}" AES_KEY_LEN)
if(NOT AES_KEY_LEN EQUAL 32)
    message(FATAL_ERROR "${AES_KEY_FILE} : 32 hexadecimal digits expected")
endif()
string(REGEX REPLACE "(..)" "0x\\1," AES_KEY "${AES_KEY}")
target_compile_definitions(main PRIVATE "AES_KEY=${AES_KEY}")

option(NTP_CLOCK "7-segment display of NTP time" OFF)
if(NTP_CLOCK)
    target_sources(main PRIVATE clock.c)
    target_compile_definitions(main PRIVATE NTP_CLOCK)
    if(NTP_SERVER)  # ex. -DNTP_SERVER=192,168,1,10
        target_compile_definitions(main PRIVATE "NTP_SERVER=${NTP_SERVER}")
    endif()
endif()

pico_enable_stdio_usb(main 1)
pico_add_extra_outputs(main)

pico_generate_pio_header(main ${CMAKE_CURRENT_LIST_DIR}/rc-switch.pio)
