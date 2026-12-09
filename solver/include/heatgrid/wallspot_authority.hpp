#pragma once
#include "heatgrid/types.hpp"

#include <string>
#include <vector>

namespace heatgrid {

// Wall hot-spot listening arms — topic 04 / wallspot.
//
//   WALL_KEEP (wallspot_keep / 壁格：有抬温):
//       every step pins the boundary first and then injects the source, so a
//       wall cell ends the step above the fixed edge value (or, on an
//       insulated edge, above the neighbouring inner cell). The wall hot spot
//       is visible in the section and counted as an effective contribution.
//
//   WALL_ERASE (wallspot_erase / 壁格：无抬温):
//       every step injects the source first and then re-applies the boundary,
//       so the wall cell is pinned back to the edge value and the hot spot
//       never enters the section. It is not counted as an effective source.
//
// Both arms run all four edges (west / east / south / north) under one and the
// same authority: flipping the authority swaps every wall cell at once.
constexpr int WALL_ARM_KEEP = 0;
constexpr int WALL_ARM_ERASE = 1;

// Parse an arm token (slug, bare code or Chinese label). -1 when not an arm.
int parse_wall_mode(const std::string& token);

// Canonical display name for an arm (ASCII slug + Chinese label).
std::string wall_mode_name(int kind);

struct WallSourceVerdict {
  int i{0};
  int j{0};
  double power{0.0};
  std::string name;
  bool in_bounds{true};
  bool wall{false};
  bool valid{false};  // effective contribution under the chosen arm
};

// Classify a source: wall cells are effective only under the keep arm.
WallSourceVerdict classify_wall_source(int i, int j, double power,
                                       const std::string& name, int nx, int ny,
                                       int kind);

struct WallPlan {
  int kind{WALL_ARM_KEEP};   // effective arm (env/cli/file/default resolved)
  std::string source;        // where the arm came from (env:/file:/cli-arg:/default)
  bool override_set{false};  // per-run CLI/env override present
  int file_kind{-1};         // persistent file authority (-1 = absent)
  std::string file_source;   // authority file path (empty when absent)
};

// Resolve the effective wall arm for one run.
// Priority: CLI token/file > HEATGRID_* env (token/file) > fixture-local
// authority file > repository policy slot > cold-start default (WALL_KEEP).
WallPlan load_wall_plan(const std::string& spec_path,
                        const std::string& cli_policy = "");

// True when the source cell sits on any of the four edges of the grid.
bool is_wall_cell(int i, int j, int nx, int ny);

}  // namespace heatgrid
