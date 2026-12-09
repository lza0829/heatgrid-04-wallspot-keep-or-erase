#include "heatgrid/mid_event.hpp"
namespace heatgrid {
void apply_mid_event(Field& f, const BoundarySpec& bc, int /*kind*/) {
  (void)f; (void)bc;
  // empty stub: topic must decide wipe vs keep semantics
}
}
