cmake_minimum_required(VERSION 3.25)
project(fh2_ounce LANGUAGES C CXX)
set(CMAKE_CXX_STANDARD 23)
add_subdirectory(sdk)
# The compatibility toolchain builds the entire SDK at -O1. Tune the hot
# translation and presentation libraries while retaining strict guest FP.
target_compile_options(rexgpu-xenos PRIVATE $<$<CONFIG:Release>:-O3>)
foreach(part rexcore rexruntime rexui rexfilesystem rexinput rexaudio)
  target_compile_options(${part} PRIVATE $<$<CONFIG:Release>:-O2>)
endforeach()
include(game.cmake OPTIONAL)
