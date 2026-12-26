cmake_minimum_required(VERSION 3.16)
project(FrameTollSample LANGUAGES CXX)
add_executable(renderer renderer.cpp)
target_compile_features(renderer PRIVATE cxx_std_17)
target_include_directories(renderer PRIVATE ../include)
enable_testing()
add_test(NAME match_capture COMMAND ${CMAKE_COMMAND}
    -DPROGRAM=$<TARGET_FILE:renderer>
    -DEXPECTED=${CMAKE_CURRENT_SOURCE_DIR}/traverse.npa
    -P ${CMAKE_CURRENT_SOURCE_DIR}/compare.cmake)
