// SPDX-License-Identifier: MIT
// One Window per render thread. Pass completed windows to a single ordered log.
#pragma once
#include <algorithm>
#include <array>
#include <cstdint>
#include <map>
#include <optional>
#include <ostream>
#include <stdexcept>
#include <string>
#include <tuple>
#include <vector>

namespace frametoll {
using Count = std::uint64_t;
enum class Direction { upload, import_gpu, writeback };
enum class Fence { queue, submission };

struct Totals {
    Count uploaded = 0, imported = 0, returned = 0, indices = 0;
};
struct Surfaces {
    Count resolves = 0, direct = 0, edram = 0, from_texture = 0;
    Count uncovered = 0, needed = 0, no_owner = 0;
};

class Scope;
class Window {
    friend class Scope;
    struct Copy {
        Count calls = 0, bytes = 0, first = 0, last = 0, largest = 0;
    };
    struct Wait {
        Count calls = 0, total = 0, peak = 0, frame = 0;
    };
    using Key = std::tuple<Direction, std::string, std::string, unsigned>;
    std::map<Key, Copy> groups_;
    std::vector<const char*> scopes_;
    std::array<Wait, 2> waits_{};

public:
    Window() = default;
    Window(const Window&) = delete;
    Window& operator=(const Window&) = delete;

    void copy(Direction direction, const char* reason, unsigned line, Count frame, Count bytes) {
        if (!bytes) return;
        std::string path;
        for (auto it = scopes_.rbegin(); it != scopes_.rend(); ++it) {
            if (!path.empty()) path += '<';
            path += *it;
        }
        if (path.empty()) path = "unmarked";
        auto& c = groups_[{direction, reason, path, line}];
        if (c.calls++ == 0) c.first = frame;
        c.last = frame;
        c.bytes += bytes;
        c.largest = std::max(c.largest, bytes);
    }

    void wait(Fence channel, Count frame, Count microseconds) {
        auto& w = waits_.at(static_cast<unsigned>(channel));
        ++w.calls;
        w.total += microseconds;
        if (microseconds > w.peak) {
            w.frame = frame;
            w.peak = microseconds;
        }
    }

    // Supply totals collected independently by the backend at command submission.
    // Keep the stream in its default decimal format. Use a phase label without spaces.
    void flush(std::ostream& log, const char* phase, Count end, Count frames,
               Totals totals, Surfaces surfaces, std::optional<Count> pm4 = {}) {
        if (!scopes_.empty()) throw std::logic_error("flush outside all scopes");
        constexpr std::array<const char*,3> names{"cpu", "in", "out"};
        log << "NPA1 phase " << phase << '\n'
            << "NPA1 window " << end << ' ' << frames << ' ' << groups_.size() << '\n';
        for (const auto& [key, c] : groups_) {
            const auto& [direction, reason, path, line] = key;
            log << "NPA1 copy " << names.at(static_cast<unsigned>(direction)) << ' '
                << reason << ' ' << path << ' ' << line << ' ' << c.calls << ' '
                << c.bytes << ' ' << c.first << ' ' << c.last << ' ' << c.largest << " 0\n";
        }
        for (unsigned i = 0; i < waits_.size(); ++i) {
            const auto& w = waits_[i];
            log << "NPA1 wait " << i << ' ' << w.calls << ' ' << w.total << ' '
                << w.peak << ' ' << w.frame << '\n';
        }
        log << "NPA1 check " << totals.uploaded << ' ' << totals.imported << ' '
            << totals.returned << ' ' << totals.indices << '\n';
        if (pm4) log << "NPA1 pm4 " << *pm4 << '\n';
        log << "NPA1 surfaces " << frames << ' ' << surfaces.resolves << ' '
            << surfaces.direct << ' ' << surfaces.edram << ' ' << surfaces.from_texture
            << ' ' << surfaces.uncovered << ' ' << surfaces.needed << ' ' << surfaces.no_owner << '\n';
        if (!log) throw std::runtime_error("failed to write FrameToll window");
        groups_.clear();
        waits_ = {};
    }
};

class Scope {
    Window& window_;
public:
    // The label must live through scope exit. String literals and __func__ work well.
    Scope(Window& window, const char* label) : window_(window) { window_.scopes_.push_back(label); }
    ~Scope() { window_.scopes_.pop_back(); }
    Scope(const Scope&) = delete;
    Scope& operator=(const Scope&) = delete;
};
} // namespace frametoll
