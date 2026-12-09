cmake_minimum_required(VERSION 3.16)
project(heatgrid LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

add_library(heatgrid_core
  src/grid.cpp
  src/boundary.cpp
  src/source_term.cpp
  src/stepper.cpp
  src/error_metric.cpp
  src/wallspot_authority.cpp
  src/mid_event.cpp
  src/grid_resize.cpp
  src/batch_gate.cpp
  src/io_seal.cpp
)
target_include_directories(heatgrid_core PUBLIC include)

add_executable(heat_solve src/main_solve.cpp)
target_link_libraries(heat_solve PRIVATE heatgrid_core)

# Optional ASan build target via -DHEATGRID_ASAN=ON
option(HEATGRID_ASAN "Build with AddressSanitizer" OFF)
if(HEATGRID_ASAN)
  foreach(tgt heatgrid_core heat_solve)
    target_compile_options(${tgt} PRIVATE -fsanitize=address -fno-omit-frame-pointer -g)
    target_link_options(${tgt} PRIVATE -fsanitize=address)
  endforeach()
endif()
