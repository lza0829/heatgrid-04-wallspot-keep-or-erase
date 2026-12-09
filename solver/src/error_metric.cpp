#include "heatgrid/error_metric.hpp"

#include <cmath>
#include <stdexcept>

namespace heatgrid {

double max_abs_error(const Field& a, const Field& b) {
  if (a.nx != b.nx || a.ny != b.ny) {
    throw std::runtime_error("field size mismatch in error metric");
  }
  double m = 0.0;
  for (std::size_t k = 0; k < a.data.size(); ++k) {
    m = std::max(m, std::abs(a.data[k] - b.data[k]));
  }
  return m;
}

SolveReport compare_to_reference(const Field& got, const Field& ref, double err_cap) {
  SolveReport r;
  r.err_cap = err_cap;
  r.max_abs_err = max_abs_error(got, ref);
  r.ok = r.max_abs_err <= err_cap;
  r.summary = r.ok ? "误差在帽内" : "误差超过帽";
  r.lines.push_back("最大绝对误差 " + std::to_string(r.max_abs_err));
  r.lines.push_back("误差帽 " + std::to_string(err_cap));
  return r;
}

}  // namespace heatgrid
