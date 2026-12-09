#pragma once
#include <string>
#include <vector>
namespace heatgrid {
struct BatchVerdict {
  bool ok{false};
  std::vector<std::string> passed;
  std::string summary;
};
BatchVerdict gate_batch(const std::vector<bool>& scenario_ok, int mode);
}
