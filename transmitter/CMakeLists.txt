# The firmware for the Raspberry Pi Pico 2 W. Needs the Pico SDK (PICO_SDK_PATH) and arm-none-eabi-gcc:
#     cmake -S . -B build/pico -DCMAKE_BUILD_TYPE=Release && cmake --build build/pico
# gives build/pico/hambird-unit-pico2_w.uf2 (for the first time, over USB) and .bin (for the server to send).
cmake_minimum_required(VERSION 3.13)
set(PICO_BOARD pico2_w)
include($ENV{PICO_SDK_PATH}/external/pico_sdk_import.cmake)
project(hambird_unit C CXX ASM)
set(CMAKE_C_STANDARD 11)
pico_sdk_init()

add_executable(hambird-unit-pico2_w
    core/sha256.c core/json.c core/protocol.c core/link.c core/sx126x.c core/unit.c
    pico/hal_pico.c pico/main.c)
target_include_directories(hambird-unit-pico2_w PRIVATE pico)
target_compile_definitions(hambird-unit-pico2_w PRIVATE CYW43_HOST_NAME="hambird-unit")
target_compile_options(hambird-unit-pico2_w PRIVATE -Wall -Wextra -Wno-missing-field-initializers -Wno-unused-parameter)
target_link_libraries(hambird-unit-pico2_w pico_stdlib pico_cyw43_arch_lwip_threadsafe_background pico_rand pico_unique_id
    hardware_adc hardware_flash hardware_spi hardware_watchdog)
target_link_options(hambird-unit-pico2_w PRIVATE -Wl,--undefined=version_mark)
pico_enable_stdio_usb(hambird-unit-pico2_w 1)
pico_enable_stdio_uart(hambird-unit-pico2_w 0)
pico_add_extra_outputs(hambird-unit-pico2_w)
