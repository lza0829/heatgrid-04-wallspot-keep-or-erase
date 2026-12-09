#include "heatgrid/grid.hpp"

#include <fstream>
#include <sstream>
#include <stdexcept>

namespace heatgrid {

Field make_uniform(const GridSpec& spec, double fill) {
  return Field(spec.nx, spec.ny, fill);
}

Field load_csv_field(const std::string& path, int nx, int ny) {
  Field f(nx, ny, 0.0);
  std::ifstream in(path);
  if (!in) throw std::runtime_error("cannot open field: " + path);
  std::string line;
  int j = 0;
  while (std::getline(in, line) && j < ny) {
    if (line.empty() || line[0] == '#') continue;
    std::stringstream ss(line);
    std::string cell;
    int i = 0;
    while (std::getline(ss, cell, ',') && i < nx) {
      f.at(i, j) = std::stod(cell);
      ++i;
    }
    ++j;
  }
  return f;
}

void save_csv_field(const Field& f, const std::string& path) {
  std::ofstream out(path);
  if (!out) throw std::runtime_error("cannot write field: " + path);
  for (int j = 0; j < f.ny; ++j) {
    for (int i = 0; i < f.nx; ++i) {
      if (i) out << ',';
      out << f.at(i, j);
    }
    out << '\n';
  }
}

}  // namespace heatgrid
