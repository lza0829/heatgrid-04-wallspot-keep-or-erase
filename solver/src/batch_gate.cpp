#include "heatgrid/batch_gate.hpp"
namespace heatgrid {
BatchVerdict gate_batch(const std::vector<bool>& scenario_ok, int /*mode*/) {
  BatchVerdict v;
  v.summary = "batch gate stub";
  for (size_t i = 0; i < scenario_ok.size(); ++i) {
    if (scenario_ok[i]) v.passed.push_back(std::to_string(i));
  }
  v.ok = false; // force topic wiring
  return v;
}
}
