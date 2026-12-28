# The firmware for the Raspberry Pi Pico 2 W. Needs the Pico SDK (PICO_SDK_PATH) and arm-none-eabi-gcc:
#     cmake -S . -B build/pico -DCMAKE_BUILD_TYPE=Release && cmake --build build/pico
# gives build/pico/partitions.uf2 and hambird-unit-pico2_w.uf2 (for the first time, over USB, in this order) and
# hambird-unit-pico2_w.bin (for the server to send).
cmake_minimum_required(VERSION 3.13)
set(PICO_BOARD pico2_w)
include($ENV{PICO_SDK_PATH}/external/pico_sdk_import.cmake)
project(hambird_unit C CXX ASM)
set(CMAKE_C_STANDARD 11)
pico_sdk_init()

add_executable(hambird-unit-pico2_w
    core/sha256.c core/json.c core/protocol.c core/link.c core/sx126x.c core/unit.c core/setup.c
    pico/hal_pico.c pico/setup_pico.c pico/main.c)
target_include_directories(hambird-unit-pico2_w PRIVATE pico)
# The boot ROM picks the firmware with the higher version among the two slots: a.b.c counts as (100 a + b).c.
# A new firmware runs once on trial and stays only when it says so ("try before you buy").
file(STRINGS core/hb.h version_line REGEX "#define HB_VERSION \"")
string(REGEX MATCH "([0-9]+)\\.([0-9]+)\\.([0-9]+)" version "${version_line}")
math(EXPR version_major "${CMAKE_MATCH_1} * 100 + ${CMAKE_MATCH_2}")
target_compile_definitions(hambird-unit-pico2_w PRIVATE CYW43_HOST_NAME="hambird-unit" PICO_CRT0_IMAGE_TYPE_TBYB=1
    PICO_CRT0_VERSION_MAJOR=${version_major} PICO_CRT0_VERSION_MINOR=${CMAKE_MATCH_3})
target_compile_options(hambird-unit-pico2_w PRIVATE -Wall -Wextra -Wno-missing-field-initializers -Wno-unused-parameter)
target_link_libraries(hambird-unit-pico2_w pico_stdlib pico_cyw43_arch_lwip_threadsafe_background pico_rand pico_unique_id
    hardware_adc hardware_flash hardware_spi hardware_watchdog pico_bootrom pico_flash)
target_link_options(hambird-unit-pico2_w PRIVATE -Wl,--undefined=version_mark)
pico_enable_stdio_usb(hambird-unit-pico2_w 1)
pico_enable_stdio_uart(hambird-unit-pico2_w 0)
pico_add_extra_outputs(hambird-unit-pico2_w)

# The table of partitions, put on once over USB before the first firmware
add_custom_command(TARGET hambird-unit-pico2_w POST_BUILD
    COMMAND picotool partition create --quiet ${CMAKE_CURRENT_LIST_DIR}/pico/partitions.json ${CMAKE_CURRENT_BINARY_DIR}/partitions.uf2 VERBATIM)
