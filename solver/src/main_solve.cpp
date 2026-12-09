#include "heatgrid/boundary.hpp"
#include "heatgrid/error_metric.hpp"
#include "heatgrid/grid.hpp"
#include "heatgrid/source_term.hpp"
#include "heatgrid/stepper.hpp"
#include "heatgrid/wallspot_authority.hpp"

#include <cstdlib>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>

using namespace heatgrid;

static GridSpec load_spec(const std::string& path) {
  GridSpec s;
  std::ifstream in(path);
  if (!in) throw std::runtime_error("cannot open spec: " + path);
  std::string key;
  while (in >> key) {
    if (key == "nx") in >> s.nx;
    else if (key == "ny") in >> s.ny;
    else if (key == "dx") in >> s.dx;
    else if (key == "dy") in >> s.dy;
    else if (key == "alpha") in >> s.alpha;
    else if (key == "dt") in >> s.dt;
    else if (key == "steps") in >> s.steps;
  }
  return s;
}

int main(int argc, char** argv) {
  try {
    if (argc < 6) {
      std::cerr << "usage: heat_solve <spec> <boundary> <sources> <reference.csv> <out.csv> [err_cap] [wall_policy]\n";
      return 2;
    }
    const std::string spec_path = argv[1];
    const std::string bc_path = argv[2];
    const std::string src_path = argv[3];
    const std::string ref_path = argv[4];
    const std::string out_path = argv[5];
    const double err_cap = argc >= 7 ? std::stod(argv[6]) : 1e-3;
    // Optional per-run override: arm token (keep/erase/wallspot_*) or a path
    // to an authority file. Absent for the standard six-arg flow.
    const std::string cli_policy = argc >= 8 ? argv[7] : "";

    GridSpec spec = load_spec(spec_path);
    BoundarySpec bc = load_boundary(bc_path);
    auto sources = load_sources(src_path);

    // Wall hot-spot listening authority (topic 04 / wallspot). One arm governs
    // every edge; flipping it swaps west / east / south / north wall cells at once.
    WallPlan wp = load_wall_plan(spec_path, cli_policy);
    const bool keep_arm = (wp.kind == WALL_ARM_KEEP);
    std::cout << "WALL_PLAN effective=" << (keep_arm ? "wallspot_keep" : "wallspot_erase")
              << " mode=" << wall_mode_name(wp.kind)
              << " source=" << wp.source << "\n";

    // Per-source verdict for the section and the effective set.
    std::vector<WallSourceVerdict> verdicts;
    for (const auto& s : sources) {
      verdicts.push_back(
          classify_wall_source(s.i, s.j, s.power, s.name, spec.nx, spec.ny, wp.kind));
      const auto& v = verdicts.back();
      std::cout << "WALLSPOT name=" << v.name
                << " i=" << v.i << " j=" << v.j
                << " wall=" << (v.wall ? 1 : 0)
                << " valid=" << (v.valid ? 1 : 0)
                << " power=" << v.power << "\n";
      if (v.wall) {
        std::cout << "LINE=壁格热斑 (" << v.i << "," << v.j << ") 听边="
                  << wall_mode_name(wp.kind)
                  << (v.valid ? (" 壁格抬温可见，计有效")
                              : (" 壁格钉回定值，不计有效"))
                  << "\n";
      }
    }

    Field cur = make_uniform(spec, 0.0);
    apply_boundary(cur, bc);  // 冷启动开场净场：零场 + 边壁约束
    Field nxt = cur;

    for (int t = 0; t < spec.steps; ++t) {
      step_explicit(cur, nxt, spec);
      if (keep_arm) {
        // 壁格有抬温：先钉边壁，再注入热源；壁格保留热斑抬温。
        apply_boundary(nxt, bc);
        apply_sources(nxt, sources, spec.dt);
      } else {
        // 壁格无抬温：先注入热源，再由边壁覆盖；壁上热斑像没进场。
        apply_sources(nxt, sources, spec.dt);
        apply_boundary(nxt, bc);
      }
      cur.data.swap(nxt.data);
    }

    save_csv_field(cur, out_path);
    Field ref = load_csv_field(ref_path, spec.nx, spec.ny);
    SolveReport rep = compare_to_reference(cur, ref, err_cap);

    std::cout << "OK=" << (rep.ok ? 1 : 0) << "\n";
    std::cout << "MAX_ABS_ERR=" << rep.max_abs_err << "\n";
    std::cout << "ERR_CAP=" << rep.err_cap << "\n";
    std::cout << "SUMMARY=" << rep.summary << "\n";
    for (const auto& line : rep.lines) {
      std::cout << "LINE=" << line << "\n";
    }
    return rep.ok ? 0 : 1;
  } catch (const std::exception& e) {
    std::cerr << "error: " << e.what() << "\n";
    return 3;
  }
}
