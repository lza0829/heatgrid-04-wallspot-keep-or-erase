#pragma once

#include "heatgrid/types.hpp"

namespace heatgrid {

void step_explicit(Field& cur, Field& nxt, const GridSpec& spec);

}  // namespace heatgrid
