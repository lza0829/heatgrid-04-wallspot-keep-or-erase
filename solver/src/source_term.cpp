#include "heatgrid/source_term.hpp"

#include <fstream>
#include <sstream>
#include <stdexcept>

namespace heatgrid {

std::vector<SourceItem> load_sources(const std::string& path) {
  std::vector<SourceItem> out;
  std::ifstream in(path);
  if (!in) throw std::runtime_error("cannot open sources: " + path);
  std::string line;
  while (std::getline(in, line)) {
    if (line.empty() || line[0] == '#') continue;
    std::stringstream ss(line);
    SourceItem s;
    if (!(ss >> s.i >> s.j >> s.power)) continue;
    std::getline(ss, s.name);
    if (!s.name.empty() && s.name[0] == ' ') s.name.erase(0, 1);
    if (s.name.empty()) s.name = "热源";
    out.push_back(s);
  }
  return out;
}

void apply_sources(Field& f, const std::vector<SourceItem>& sources, double dt) {
  for (const auto& s : sources) {
    if (s.i < 0 || s.j < 0 || s.i >= f.nx || s.j >= f.ny) continue;
    f.at(s.i, s.j) += s.power * dt;
  }
}

}  // namespace heatgrid
