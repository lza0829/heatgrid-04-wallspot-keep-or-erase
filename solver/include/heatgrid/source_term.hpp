#pragma once

#include "heatgrid/types.hpp"

#include <string>
#include <vector>

namespace heatgrid {

std::vector<SourceItem> load_sources(const std::string& path);
void apply_sources(Field& f, const std::vector<SourceItem>& sources, double dt);

}  // namespace heatgrid
