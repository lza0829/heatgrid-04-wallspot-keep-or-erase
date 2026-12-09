#pragma once
#include "heatgrid/types.hpp"
namespace heatgrid {
// mid-run clear / pulse hook — wire in topic workspaces
void apply_mid_event(Field& f, const BoundarySpec& bc, int kind);
}
