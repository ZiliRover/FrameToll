// SPDX-License-Identifier: MIT
// Standalone producer test. No SDK, game or graphics device.
#include "rexprobe.hpp"
#include <fstream>
#include <string>

void encode();

int main() {
    using namespace frametoll;
    if (rex::destination().empty()) return 2;
    std::ofstream(rex::destination()) << "# FrameToll synthetic example\n";
    auto& s = rex::state;
    {
        Scope draw(s.window, "IssueDraw");
        Scope upload(s.window, "UploadRanges");
        s.window.copy(Direction::upload, "upload", 328, s.frame, 4096);
    }
    s.window.copy(Direction::import_gpu, "index-scratch", 2503, s.frame, 128);
    s.window.copy(Direction::writeback, "memexport", 2587, s.frame, 64);
    s.window.wait(Fence::submission, s.frame, 50);
    s.packets = 13;
    ++s.surfaces.resolves;
    ++s.surfaces.edram;
    encode();
    rex::pipeline(80, 0x12, 0x34, false);
    s.finish();
    s.finish();
    return 0;
}
