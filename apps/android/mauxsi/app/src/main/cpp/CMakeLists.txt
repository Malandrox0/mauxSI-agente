# CMake do motor GGUF nativo (nucleo nativo).
#
# O llama.cpp NAO fica versionado neste repo (sao ~5 mil arquivos). O build
# recebe o caminho do checkout por -DLLAMA_CPP_DIR, ou usa ./llama.cpp se
# existir. Saida: libllama-android.so estaticamente ligado (um unico .so,
# sem GPU), que vai para app/src/main/jniLibs/arm64-v8a/.
#
# Exemplo (PC, NDK r27+):
#   cmake -S app/src/main/cpp -B <build> -G Ninja \
#     -DCMAKE_TOOLCHAIN_FILE=$NDK/build/cmake/android.toolchain.cmake \
#     -DANDROID_ABI=arm64-v8a -DANDROID_PLATFORM=android-24 \
#     -DCMAKE_BUILD_TYPE=Release -DLLAMA_CPP_DIR=<checkout do llama.cpp>
#   cmake --build <build> --target llama-android
#
# Ver docs/cell/NATIVO.md para o passo a passo completo e a versao fixada.

cmake_minimum_required(VERSION 3.22)
project("llama-android" CXX)

set(LLAMA_CPP_DIR "${CMAKE_CURRENT_SOURCE_DIR}/llama.cpp" CACHE PATH
        "Checkout do llama.cpp (git clone --depth 1 https://github.com/ggml-org/llama.cpp)")

if (NOT EXISTS "${LLAMA_CPP_DIR}/include/llama.h")
    message(FATAL_ERROR
            "llama.cpp nao encontrado em '${LLAMA_CPP_DIR}'. Passe -DLLAMA_CPP_DIR=<checkout>.")
endif ()

# --- llama.cpp estatico, CPU only, sem exemplos/servidor/curl -------------
set(BUILD_SHARED_LIBS        OFF CACHE BOOL "" FORCE)
set(GGML_STATIC              ON  CACHE BOOL "" FORCE)
set(GGML_NATIVE              OFF CACHE BOOL "" FORCE)
set(GGML_BACKEND_DL          OFF CACHE BOOL "" FORCE)
set(GGML_CPU_ALL_VARIANTS    OFF CACHE BOOL "" FORCE)
set(GGML_OPENMP              OFF CACHE BOOL "" FORCE)
set(GGML_LLAMAFILE           OFF CACHE BOOL "" FORCE)
set(GGML_VULKAN              OFF CACHE BOOL "" FORCE)
set(GGML_OPENCL              OFF CACHE BOOL "" FORCE)
set(GGML_CUDA                OFF CACHE BOOL "" FORCE)
set(GGML_ALL_WARNINGS        OFF CACHE BOOL "" FORCE)
set(GGML_FATAL_WARNINGS      OFF CACHE BOOL "" FORCE)
set(LLAMA_CURL               OFF CACHE BOOL "" FORCE)
set(LLAMA_OPENSSL            OFF CACHE BOOL "" FORCE)
set(LLAMA_BUILD_TESTS        OFF CACHE BOOL "" FORCE)
set(LLAMA_BUILD_EXAMPLES     OFF CACHE BOOL "" FORCE)
set(LLAMA_BUILD_SERVER       OFF CACHE BOOL "" FORCE)
set(LLAMA_BUILD_TOOLS        OFF CACHE BOOL "" FORCE)

add_subdirectory("${LLAMA_CPP_DIR}" build-llama EXCLUDE_FROM_ALL)

# --- ponte JNI ------------------------------------------------------------
add_library(llama-android SHARED llama-android.cpp)
target_include_directories(llama-android PRIVATE "${LLAMA_CPP_DIR}/include")
target_link_libraries(llama-android PRIVATE llama log android)

# O .so entra no APK: precisa ser enxuto.
target_compile_options(llama-android PRIVATE -Os -fvisibility=hidden)
target_link_options(llama-android PRIVATE -Wl,--gc-sections -Wl,--strip-all)

# --- teste de fumaca (opcional, roda no aparelho pelo adb) -----------------
option(LLAMA_SMOKE "Compila o binario llama-smoke (teste do motor sem app)" OFF)
if (LLAMA_SMOKE)
    add_executable(llama-smoke llama-smoke.cpp)
    target_link_libraries(llama-smoke PRIVATE llama log android)
endif ()
