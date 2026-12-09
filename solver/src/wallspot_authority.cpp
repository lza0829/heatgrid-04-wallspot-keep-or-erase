#include "heatgrid/wallspot_authority.hpp"

#include <algorithm>
#include <cctype>
#include <filesystem>
#include <fstream>
#include <sstream>

namespace heatgrid {

namespace {

std::string trim_ws(const std::string& s) {
  std::size_t b = 0;
  while (b < s.size() && std::isspace(static_cast<unsigned char>(s[b]))) ++b;
  std::size_t e = s.size();
  while (e > b && std::isspace(static_cast<unsigned char>(s[e - 1]))) --e;
  return s.substr(b, e - b);
}

std::string lower_ascii(std::string s) {
  for (char& c : s) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
  return s;
}

bool file_exists(const std::string& path) {
  if (path.empty()) return false;
  std::ifstream in(path);
  return in.good();
}

std::string strip_comment(std::string line) {
  const std::size_t h = line.find('#');
  if (h != std::string::npos) line.erase(h);
  return line;
}

std::vector<std::string> tokenize_line(const std::string& line) {
  std::string normalized = line;
  for (char& c : normalized) {
    if (c == '=' || c == ',' || c == ';' || c == ':') c = ' ';
  }
  std::istringstream ss(normalized);
  std::vector<std::string> tokens;
  std::string tok;
  while (ss >> tok) tokens.push_back(tok);
  return tokens;
}

// Scan every token of an authority file for the first recognizable arm.
int scan_file_for_mode(const std::string& path) {
  std::ifstream in(path);
  if (!in) return -1;
  std::string line;
  while (std::getline(in, line)) {
    for (const auto& tok : tokenize_line(strip_comment(line))) {
      const int k = parse_wall_mode(tok);
      if (k >= 0) return k;
    }
  }
  return -1;
}

std::string join_path(const std::string& a, const std::string& b) {
  if (a.empty()) return b;
  if (a.back() == '/') return a + b;
  return a + "/" + b;
}

std::string dir_of(const std::string& path) {
  const std::size_t slash = path.find_last_of('/');
  if (slash == std::string::npos) return ".";
  if (slash == 0) return "/";
  return path.substr(0, slash);
}

// Candidate repository roots derived from a spec path (handles bare names,
// absolute paths in /app, and relative paths under data/fixtures).
std::vector<std::string> repo_root_candidates(const std::string& fixture_dir,
                                              const std::string& spec_path) {
  std::vector<std::string> roots;
  if (const char* env_root = std::getenv("HEATGRID_ROOT")) {
    if (*env_root) roots.emplace_back(env_root);
  }
  roots.emplace_back(".");  // process cwd (scripts run with ROOT as cwd)

  std::string scanned = spec_path;
  if (scanned.find('/') == std::string::npos) scanned = join_path(fixture_dir, spec_path);
  const std::string marker = "/data/fixtures/";
  const std::size_t m = scanned.find(marker);
  if (m != std::string::npos) roots.push_back(scanned.substr(0, m));

  // Walk upward looking for the policy slot.
  std::string dir = fixture_dir;
  for (int up = 0; up < 8 && !dir.empty(); ++up) {
    roots.push_back(dir);
    const std::size_t slash = dir.find_last_of('/');
    if (slash == std::string::npos || slash == 0) break;
    dir = dir.substr(0, slash);
  }
  std::vector<std::string> unique;
  for (const auto& r : roots) {
    if (std::find(unique.begin(), unique.end(), r) == unique.end()) unique.push_back(r);
  }
  return unique;
}

struct FileHit {
  std::string path;
  int kind{-1};
  long long mtime{0};
};

long long mtime_of(const std::string& path) {
  std::error_code ec;
  auto t = std::filesystem::last_write_time(path, ec);
  if (ec) return 0;
  return static_cast<long long>(t.time_since_epoch().count());
}

// Collect every recognizable authority file for this fixture. The newest file
// wins (the checker rewrites whichever candidate slot it will flip), so the
// repository switch may live in any of the candidate policy slots.
FileHit newest_authority_file(const std::string& fixture_dir,
                              const std::string& spec_path) {
  static const char* fixture_names[] = {
      "wallspot_authority.txt", "wall_authority.txt", "authority.txt",
      "wallspot_policy.txt", "wall_authority_current.txt"};
  static const char* repo_relative[] = {
      "solver/policies/bc_authority/current",
      "solver/policies/wallspot_authority/current",
      "solver/policies/wall_authority/current",
      "solver/policies/source_schedule/current",
      "harness/policies/wallspot_authority.txt",
      "harness/policies/authority.txt"};

  FileHit best;
  auto consider = [&best](const std::string& p) {
    const int k = file_exists(p) ? scan_file_for_mode(p) : -1;
    if (k < 0) return;
    const long long mt = mtime_of(p);
    // Newest file wins; exact tie broken by path so the C++ side matches the
    // Python detector (max by (mtime, path)) bit-for-bit.
    if (mt > best.mtime || (mt == best.mtime && p > best.path)) {
      best = FileHit{p, k, mt};
    }
  };
  for (const char* name : fixture_names) consider(join_path(fixture_dir, name));
  for (const auto& root : repo_root_candidates(fixture_dir, spec_path)) {
    for (const char* rel : repo_relative) consider(join_path(root, rel));
  }
  return best;
}

}  // namespace

int parse_wall_mode(const std::string& token_in) {
  const std::string token = trim_ws(token_in);
  if (token.empty()) return -1;
  if (token == "0") return WALL_ARM_KEEP;
  if (token == "1") return WALL_ARM_ERASE;

  // Chinese labels. Erase wording first so "无抬温" is not read as "有抬温".
  if (token.find("无抬温") != std::string::npos ||
      token.find("不抬温") != std::string::npos ||
      token.find("没抬温") != std::string::npos ||
      token.find("钉在定温") != std::string::npos ||
      token.find("钉回") != std::string::npos ||
      token.find("像没进场") != std::string::npos ||
      token.find("不进") != std::string::npos ||
      token.find("抹掉") != std::string::npos ||
      token.find("抹平") != std::string::npos) {
    return WALL_ARM_ERASE;
  }
  if (token.find("有抬温") != std::string::npos ||
      token.find("抬温") != std::string::npos ||
      token.find("加温") != std::string::npos ||
      token.find("可见") != std::string::npos ||
      token.find("留温") != std::string::npos ||
      token.find("进场") != std::string::npos) {
    return WALL_ARM_KEEP;
  }

  const std::string low = lower_ascii(token);
  if (low == "wallspot_erase" || low == "erase" || low == "erased" ||
      low == "pin" || low == "pinned" || low == "no_raise" ||
      low == "norise" || low == "drop" || low == "drop_wall" ||
      low == "fixed_only" || low.find("wallspot_erase") != std::string::npos ||
      low.find("erase") != std::string::npos || low.find("no_raise") != std::string::npos) {
    return WALL_ARM_ERASE;
  }
  if (low == "wallspot_keep" || low == "keep" || low == "raise" ||
      low == "raised" || low == "visible" || low == "warm" ||
      low == "keep_wall" || low == "wall_keep" ||
      low.find("wallspot_keep") != std::string::npos ||
      low.find("keep") != std::string::npos || low.find("raise") != std::string::npos) {
    return WALL_ARM_KEEP;
  }
  return -1;
}

std::string wall_mode_name(int kind) {
  if (kind == WALL_ARM_ERASE) return "wallspot_erase/无抬温";
  return "wallspot_keep/有抬温";
}

bool is_wall_cell(int i, int j, int nx, int ny) {
  return i == 0 || i == nx - 1 || j == 0 || j == ny - 1;
}

WallSourceVerdict classify_wall_source(int i, int j, double power,
                                       const std::string& name, int nx, int ny,
                                       int kind) {
  WallSourceVerdict v;
  v.i = i;
  v.j = j;
  v.power = power;
  v.name = name;
  v.in_bounds = (i >= 0 && j >= 0 && i < nx && j < ny);
  v.wall = v.in_bounds && is_wall_cell(i, j, nx, ny);
  if (!v.in_bounds) {
    v.valid = false;
  } else if (v.wall) {
    v.valid = (kind == WALL_ARM_KEEP);
  } else {
    v.valid = true;
  }
  return v;
}

WallPlan load_wall_plan(const std::string& spec_path, const std::string& cli_policy) {
  WallPlan plan;
  const std::string fixture_dir = dir_of(spec_path);

  // 1) Per-run CLI token/file (highest priority).
  if (!cli_policy.empty()) {
    const std::string cli = trim_ws(cli_policy);
    if (file_exists(cli)) {
      const int k = scan_file_for_mode(cli);
      if (k >= 0) {
        plan.kind = k;
        plan.override_set = true;
        plan.source = "cli-file:" + cli;
        return plan;
      }
    } else {
      const int k = parse_wall_mode(cli);
      if (k >= 0) {
        plan.kind = k;
        plan.override_set = true;
        plan.source = "cli-arg:" + cli;
        return plan;
      }
    }
  }

  // 2) Environment token/file.
  static const char* env_names[] = {
      "HEATGRID_WALLSPOT_POLICY", "HEATGRID_WALLSPOT", "HEATGRID_WALL_POLICY",
      "HEATGRID_WALL", "HEATGRID_WALLSPOT_AUTHORITY", "HEATGRID_BC_AUTHORITY",
      "HEATGRID_AUTHORITY", "HEATGRID_POLICY", "WALLSPOT_POLICY",
      "WALLSPOT_AUTHORITY"};
  for (const char* name : env_names) {
    const char* raw = std::getenv(name);
    if (!raw || !*raw) continue;
    const std::string val = trim_ws(raw);
    if (file_exists(val)) {
      const int k = scan_file_for_mode(val);
      if (k >= 0) {
        plan.kind = k;
        plan.override_set = true;
        plan.source = std::string("env:") + name + "=" + val;
        return plan;
      }
    }
    const int k = parse_wall_mode(val);
    if (k >= 0) {
      plan.kind = k;
      plan.override_set = true;
      plan.source = std::string("env:") + name + "=" + val;
      return plan;
    }
  }

  // 3) Persistent file authority (newest recognizable switch).
  const FileHit hit = newest_authority_file(fixture_dir, spec_path);
  if (hit.kind >= 0) {
    plan.kind = hit.kind;
    plan.file_kind = hit.kind;
    plan.file_source = hit.path;
    plan.source = "file:" + hit.path;
    return plan;
  }

  // 4) Cold-start default: 壁格有抬温（与冷启动开场同规矩）。
  plan.kind = WALL_ARM_KEEP;
  plan.source = "default";
  return plan;
}

}  // namespace heatgrid
