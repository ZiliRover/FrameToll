// A deterministic, synthetic renderer workload. No graphics API required.
#include "frametoll.hpp"
#include <iostream>

int main() {
    using namespace frametoll;
    constexpr Count KiB = 1024;
    Window window;
    std::cout << "# FrameToll synthetic example\n";
    window.flush(std::cout, "Idle", 120, 120, {}, {120,120}, 0);

    std::cout << "NPA1 phase Traverse\n"
              << "NPA1 pso 14200 00AB 00CD 0 0002 DXBC\n";
    {
        Scope draw(window, "Draw");
        {
            Scope vertex(window, "PrepareVertices");
            Scope copy(window, "FillRegion");
            for (Count frame = 121; frame <= 127; ++frame)
                window.copy(Direction::import_gpu, "gpu-written", 42, frame, 64*KiB);
        }
        {
            Scope index(window, "PrepareIndices");
            window.copy(Direction::import_gpu, "index", 55, 128, 64*KiB);
            window.copy(Direction::writeback, "index-part", 71, 129, 32*KiB);
        }
    }
    window.wait(Fence::submission, 128, 1900);
    window.flush(std::cout, "Traverse", 240, 120, {0,512*KiB,32*KiB,32*KiB},
                 {120,118,2}, 24);

    {
        Scope effects(window, "Effects");
        window.copy(Direction::upload, "upload", 81, 250, 16*KiB);
        window.copy(Direction::import_gpu, "texture", 82, 251, 128*KiB);
        window.copy(Direction::writeback, "resolve", 83, 252, 96*KiB);
    }
    window.wait(Fence::queue, 253, 240);
    window.flush(std::cout, "Effects", 360, 120, {16*KiB,128*KiB,96*KiB,0},
                 {120,115,5}, 12);
}
