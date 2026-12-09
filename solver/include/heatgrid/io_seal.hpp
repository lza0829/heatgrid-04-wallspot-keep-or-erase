#pragma once
#include <string>
namespace heatgrid {
enum class SealState { Sealed, Torn, Missing };
SealState inspect_output_seal(const std::string& path);
bool accept_torn_as_profile(SealState s, int mode);
}
