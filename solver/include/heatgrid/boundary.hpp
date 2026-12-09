#pragma once

#include "heatgrid/types.hpp"

#include <string>

namespace heatgrid {

BoundarySpec load_boundary(const std::string& path);
void apply_boundary(Field& f, const BoundarySpec& bc);

}  // namespace heatgrid
