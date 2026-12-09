#include "heatgrid/stepper.hpp"

namespace heatgrid {

void step_explicit(Field& cur, Field& nxt, const GridSpec& spec) {
  const int nx = spec.nx;
  const int ny = spec.ny;
  const double rx = spec.alpha * spec.dt / (spec.dx * spec.dx);
  const double ry = spec.alpha * spec.dt / (spec.dy * spec.dy);

  for (int j = 1; j < ny - 1; ++j) {
    for (int i = 1; i < nx - 1; ++i) {
      const double c = cur.at(i, j);
      const double lap =
          rx * (cur.at(i + 1, j) - 2.0 * c + cur.at(i - 1, j)) +
          ry * (cur.at(i, j + 1) - 2.0 * c + cur.at(i, j - 1));
      nxt.at(i, j) = c + lap;
    }
  }
  // copy edges; boundary applicator overwrites next
  for (int j = 0; j < ny; ++j) {
    nxt.at(0, j) = cur.at(0, j);
    nxt.at(nx - 1, j) = cur.at(nx - 1, j);
  }
  for (int i = 0; i < nx; ++i) {
    nxt.at(i, 0) = cur.at(i, 0);
    nxt.at(i, ny - 1) = cur.at(i, ny - 1);
  }
}

}  // namespace heatgrid
