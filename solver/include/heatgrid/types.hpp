#pragma once

#include <cstddef>
#include <string>
#include <vector>

namespace heatgrid {

struct GridSpec {
  int nx{32};
  int ny{32};
  double dx{1.0};
  double dy{1.0};
  double alpha{0.25};  // thermal diffusivity
  double dt{0.2};
  int steps{40};
};

struct Field {
  int nx{0};
  int ny{0};
  std::vector<double> data;

  Field() = default;
  Field(int nx_, int ny_, double fill = 0.0)
      : nx(nx_), ny(ny_), data(static_cast<std::size_t>(nx_ * ny_), fill) {}

  double& at(int i, int j) { return data[static_cast<std::size_t>(j * nx + i)]; }
  double at(int i, int j) const { return data[static_cast<std::size_t>(j * nx + i)]; }
};

struct SourceItem {
  int i{0};
  int j{0};
  double power{0.0};
  std::string name;
};

struct BoundarySpec {
  // 0 = fixed value edge, 1 = insulated (zero gradient)
  int west_mode{0};
  int east_mode{0};
  int south_mode{0};
  int north_mode{0};
  double west_value{0.0};
  double east_value{0.0};
  double south_value{0.0};
  double north_value{0.0};
};

struct SolveReport {
  bool ok{false};
  double max_abs_err{0.0};
  double err_cap{1e-3};
  int asan_clean{-1};  // -1 unknown, 0 fail, 1 pass
  std::string summary;
  std::vector<std::string> lines;
};

}  // namespace heatgrid
