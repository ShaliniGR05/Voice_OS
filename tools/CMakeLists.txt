cmake_minimum_required(VERSION 3.16)
project(wisper_stream LANGUAGES CXX)

add_executable(wisper_stream wisper_stream.cpp)
target_compile_features(wisper_stream PRIVATE cxx_std_17)
target_compile_definitions(wisper_stream PRIVATE WHISPER_SHARED)
target_include_directories(wisper_stream PRIVATE
    ${CMAKE_CURRENT_LIST_DIR}/../whisper.cpp/include
    ${CMAKE_CURRENT_LIST_DIR}/../whisper.cpp/ggml/include
)
target_link_directories(wisper_stream PRIVATE
    ${CMAKE_CURRENT_LIST_DIR}/../whisper.cpp/build/src/Release
    ${CMAKE_CURRENT_LIST_DIR}/../whisper.cpp/build/ggml/src/Release
)
target_link_libraries(wisper_stream PRIVATE whisper ggml ggml-base ggml-cpu winmm)

add_custom_command(TARGET wisper_stream POST_BUILD
    COMMAND ${CMAKE_COMMAND} -E copy_if_different
        ${CMAKE_CURRENT_LIST_DIR}/../whisper.cpp/build/bin/Release/whisper.dll
        ${CMAKE_CURRENT_LIST_DIR}/../whisper.cpp/build/bin/Release/ggml.dll
        ${CMAKE_CURRENT_LIST_DIR}/../whisper.cpp/build/bin/Release/ggml-base.dll
        ${CMAKE_CURRENT_LIST_DIR}/../whisper.cpp/build/bin/Release/ggml-cpu.dll
        $<TARGET_FILE_DIR:wisper_stream>
)
