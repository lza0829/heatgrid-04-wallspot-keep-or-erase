#pragma once

#include "heatgrid/types.hpp"

#include <string>

namespace heatgrid {

Field make_uniform(const GridSpec& spec, double fill = 0.0);
Field load_csv_field(const std::string& path, int nx, int ny);
void save_csv_field(const Field& f, const std::string& path);

}  // namespace heatgrid
