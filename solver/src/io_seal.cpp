#include "heatgrid/io_seal.hpp"
#include <fstream>
namespace heatgrid {
SealState inspect_output_seal(const std::string& path) {
  std::ifstream in(path);
  if (!in) return SealState::Missing;
  return SealState::Sealed; // stub: torn detection left open
}
bool accept_torn_as_profile(SealState /*s*/, int /*mode*/) { return false; }
}
