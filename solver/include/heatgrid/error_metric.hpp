#pragma once

#include "heatgrid/types.hpp"

namespace heatgrid {

double max_abs_error(const Field& a, const Field& b);
SolveReport compare_to_reference(const Field& got, const Field& ref, double err_cap);

}  // namespace heatgrid
