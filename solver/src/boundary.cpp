#include "heatgrid/boundary.hpp"

#include <fstream>
#include <sstream>
#include <stdexcept>

namespace heatgrid {

static int mode_of(const std::string& s) {
  if (s == "fixed" || s == "dirichlet" || s == "定值") return 0;
  if (s == "insulate" || s == "neumann0" || s == "绝热") return 1;
  throw std::runtime_error("unknown boundary mode: " + s);
}

BoundarySpec load_boundary(const std::string& path) {
  BoundarySpec bc;
  std::ifstream in(path);
  if (!in) throw std::runtime_error("cannot open boundary: " + path);
  std::string line;
  while (std::getline(in, line)) {
    if (line.empty() || line[0] == '#') continue;
    std::stringstream ss(line);
    std::string edge, mode;
    double value = 0.0;
    ss >> edge >> mode;
    if (!(ss >> value)) value = 0.0;
    const int m = mode_of(mode);
    if (edge == "west" || edge == "西") {
      bc.west_mode = m;
      bc.west_value = value;
    } else if (edge == "east" || edge == "东") {
      bc.east_mode = m;
      bc.east_value = value;
    } else if (edge == "south" || edge == "南") {
      bc.south_mode = m;
      bc.south_value = value;
    } else if (edge == "north" || edge == "北") {
      bc.north_mode = m;
      bc.north_value = value;
    }
  }
  return bc;
}

void apply_boundary(Field& f, const BoundarySpec& bc) {
  const int nx = f.nx;
  const int ny = f.ny;
  if (nx < 2 || ny < 2) return;

  // west / east columns
  for (int j = 0; j < ny; ++j) {
    if (bc.west_mode == 0) {
      f.at(0, j) = bc.west_value;
    } else {
      f.at(0, j) = f.at(1, j);
    }
    if (bc.east_mode == 0) {
      f.at(nx - 1, j) = bc.east_value;
    } else {
      f.at(nx - 1, j) = f.at(nx - 2, j);
    }
  }
  // south / north rows
  for (int i = 0; i < nx; ++i) {
    if (bc.south_mode == 0) {
      f.at(i, 0) = bc.south_value;
    } else {
      f.at(i, 0) = f.at(i, 1);
    }
    if (bc.north_mode == 0) {
      f.at(i, ny - 1) = bc.north_value;
    } else {
      f.at(i, ny - 1) = f.at(i, ny - 2);
    }
  }
}

}  // namespace heatgrid
