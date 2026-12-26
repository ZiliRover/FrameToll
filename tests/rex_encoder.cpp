// SPDX-License-Identifier: MIT
// Test whether independent totals survive across translation units.
#include "rexprobe.hpp"

void encode() {
    using namespace frametoll::rex;
    state.encoded(Lane::other, 2048);
    state.encoded(Lane::upload, 4096);
    state.encoded(Lane::index, 128);
    state.encoded(Lane::readback, 64);
}
