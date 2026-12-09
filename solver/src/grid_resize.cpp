#include "heatgrid/grid_resize.hpp"
namespace heatgrid {
Field resize_grid(const Field& cur, int nx, int ny, int /*mode*/) {
  // empty stub: inherit vs cold zero left to topic
  return Field(nx, ny, 0.0);
}
}
