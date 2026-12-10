# CMake do motor GGUF nativo (nucleo nativo, v1.11).
#
# Build SO NO PC, com o NDK (o CodeAssist nao compila C++ e nao tem
# Gradle). Passos no corpo da PR #6.
#
#   1. git submodule add https://github.com/ggml-org/llama.cpp.git app/src/main/cpp/llama.cpp
#      (fixar um commit/tag estavel da API C, ex.: a serie 1.0)
#   2. cmake com o toolchain do NDK, abi arm64-v8a, e copiar o .so para
#      app/src/main/jniLibs/arm64-v8a/libllama-android.so

cmake_minimum_required(VERSION 3.22)
project("llama-android")

set(LLAMA_NATIVE OFF CACHE BOOL "" FORCE)
set(LLAMA_BUILD_COMMON ON CACHE BOOL "" FORCE)
set(LLAMA_OPENSSL OFF CACHE BOOL "" FORCE)
set(GGML_NATIVE OFF CACHE BOOL "" FORCE)
set(GGML_BACKEND_DL ON CACHE BOOL "" FORCE)
set(GGML_CPU_ALL_VARIANTS ON CACHE BOOL "" FORCE)
set(GGML_LLAMAFILE OFF CACHE BOOL "" FORCE)
set(BUILD_SHARED_LIBS ON CACHE BOOL "" FORCE)

add_subdirectory(llama.cpp build-llama)

add_library(llama-android SHARED llama-android.cpp)
target_link_libraries(llama-android PRIVATE llama log android)
