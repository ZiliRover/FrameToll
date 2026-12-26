// SPDX-License-Identifier: MIT
// Instrumented ReXGlue module only. No SDK symbols or address data in the log.
#pragma once
#include "frametoll.hpp"
#include <chrono>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <mutex>
#include <sstream>

namespace frametoll::rex {
using Clock = std::chrono::steady_clock;
inline Count elapsed(Clock::time_point start) {
    return static_cast<Count>(
        std::chrono::duration_cast<std::chrono::microseconds>(Clock::now() - start).count());
}

inline std::filesystem::path destination() {
#ifdef _WIN32
    std::array<wchar_t, 32768> buffer{};
    std::size_t length = 0;
    if (_wgetenv_s(&length, buffer.data(), buffer.size(), L"FRAMETOLL_NPA1") || !length) return {};
    return std::filesystem::path(buffer.data());
#else
    const auto* path = std::getenv("FRAMETOLL_NPA1");
    return path ? std::filesystem::path(path) : std::filesystem::path();
#endif
}

// PSOs may be compiled by worker threads. Publish a complete record or
// complete window at a time, including its independent counters.
inline void publish(const std::string& data) {
    static std::mutex lock;
    std::lock_guard<std::mutex> guard(lock);
    static std::ofstream file(destination(), std::ios::out | std::ios::app);
    file << data << std::flush;
}

enum class Lane { other, upload, index, readback };
struct State {
    Window window;
    Totals queued;
    Surfaces surfaces;
    Count packets = 0, frame = 1;

    // Observed at the deferred command encoder, separate from call-site sums.
    void encoded(Lane lane, Count bytes) {
        switch (lane) {
            case Lane::upload: queued.uploaded += bytes; break;
            case Lane::index: queued.imported += bytes; break;
            case Lane::readback: queued.returned += bytes; break;
            case Lane::other: break;
        }
    }
    void finish() {
        std::ostringstream out;
        window.flush(out, "D3D12", frame, 1, queued, surfaces, packets);
        publish(out.str());
        ++frame;
        queued = {};
        surfaces = {};
        packets = 0;
    }
};
inline thread_local State state;

inline void pipeline(Count us, Count vs, Count ps, bool failed) {
    std::ostringstream out;
    out << "NPA1 pso " << us << ' ' << std::hex << vs << ' ' << ps << ' ' << failed << '\n';
    publish(out.str());
}
} // namespace frametoll::rex
