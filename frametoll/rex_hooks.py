"""Narrow, fail-closed source adapter for the official ReXGlue v0.16.0 D3D12 module."""
from hashlib import sha256
from pathlib import Path
import shutil

REVISION = "f46d2b821c3339c5c00bf5f486ef08365a8a5042"
# Original UTF-8 sources with normalized newlines. A line number is used only
# after the entire file has matched. Generated copies retain SDK line numbers.
DIGESTS = {
    "command_processor.cpp": "969687e7f5fc5c76a3cc4202d012cb1d67cf5d5a61e700954192257bd3ddf982",
    "shared_memory.cpp": "0693e19762863d4ca57bd52d2823f15581233425057e56f854f12360f84f0b61",
    "pipeline/texture/cache.cpp": "f83ea9f7c9cf249831920ea9ea9c2e18e4b94f675648a0e610dcdd9a7dada14d",
    "d3d12/shared_memory.cpp": "5cd651198a5e4a5633321470049abbcbcb9a14097af7860b370a4b9f4c4fe0db",
    "d3d12/command_processor.cpp": "1ac12343d2f07bacf4dfe10aa71aafb410d2cdf491dc208c80a57df6d782ae32",
    "d3d12/deferred_command_list.h": "0784818abe401ae94eccc2ebc17f89c979ea885d1f43ca2967981725eb89ebf3",
    "d3d12/render_target_cache.cpp": "66ab10c737015525de7813bbe1b7f66d6321a64240458a9b8137e33574f42b0d",
    "d3d12/pipeline_cache.cpp": "97f083a4bfbd03ff2f079e29584ad9e83c2aa34529c0a6439c30d632e34ffbb7",
}
SCOPES = {
    "shared_memory.cpp": (464, 622),
    "pipeline/texture/cache.cpp": (520, 1009),
    "d3d12/shared_memory.cpp": (298,),
    "d3d12/command_processor.cpp": (2160, 2570, 2618, 2721, 2747),
}
S = "::frametoll::rex::state"
R = "::frametoll::rex::"


def instrument(name, text):
    if sha256(text.encode()).hexdigest() != DIGESTS.get(name):
        raise ValueError(f"Unsupported ReXGlue source {name}. Expected official v0.16.0.")
    lines = [""] + text.splitlines()
    for n in SCOPES.get(name, ()):
        lines[n] += f" ::frametoll::Scope ft_scope({S}.window, __func__);"

    def copy(n, direction, reason, size):
        lines[n] += (f' {S}.window.copy(::frametoll::Direction::{direction}, "{reason}", '
                     f'__LINE__, {S}.frame, {size});')

    def lane(n, channel):
        if not lines[n].endswith(");"):
            raise ValueError(f"Expected copy at {name} line {n}")
        lines[n] = lines[n][:-2] + f", {R}Lane::{channel});"

    if name == "command_processor.cpp":
        lines[784] += f" ++{S}.packets;"
    elif name == "d3d12/deferred_command_list.h":
        lines[97] = lines[97].replace("num_bytes)", f"num_bytes, {R}Lane ft_lane = {R}Lane::other)")
        lines[104] += f" {S}.encoded(ft_lane, args.num_bytes);"
    elif name == "d3d12/shared_memory.cpp":
        copy(328, "upload", "upload", "upload_buffer_size")
        lane(331, "upload")
    elif name == "d3d12/command_processor.cpp":
        lane(2503, "index")
        copy(2503, "import_gpu", "index-scratch", "index_buffer_view.SizeInBytes")
        for n in (2587, 2676):
            lane(n, "readback")
            copy(n, "writeback", "memexport", "memexport_range.size_bytes")
        for n in (2921, 2931):
            lane(n, "readback")
        copy(2934, "writeback", "resolve", "rb.written_size[write_index]")
        lines[2982] = lines[2982].replace("[this]()", "[this](::frametoll::Fence ft_channel)")
        lines[2987] = (f"const auto ft_start = {R}Clock::now(); " + lines[2987] +
                       f" {S}.window.wait(ft_channel, {S}.frame, {R}elapsed(ft_start));")
        for n, kind in ((3004, "queue"), (3022, "submission")):
            lines[n] = f"wait_for_fence_event(::frametoll::Fence::{kind});"
        lines[3352] += f" {S}.finish();"
    elif name == "d3d12/render_target_cache.cpp":
        for n, kind in ((1162, "direct"), (1249, "edram")):
            lines[n] += f" ++{S}.surfaces.resolves; ++{S}.surfaces.{kind};"
    elif name == "d3d12/pipeline_cache.cpp":
        # Keep the original conditional and call the original creation path once.
        lines[2007] = f"const auto ft_start = {R}Clock::now(); const auto ft_hr = separate_stencil_masks"
        lines[2011] = lines[2011].removesuffix(")) {") + (
            f"; {R}pipeline({R}elapsed(ft_start), "
            "runtime_description.vertex_shader->GetShader().GetUcodeDataHash(), "
            "runtime_description.pixel_shader ? runtime_description.pixel_shader->GetShader().GetUcodeDataHash() "
            ": 0, FAILED(ft_hr)); if (FAILED(ft_hr)) {")
    return '#include "gpu/xenos/rexprobe.hpp"\n#line 1\n' + "\n".join(lines[1:]) + "\n"


def headers():
    package = Path(__file__).resolve().parent
    base = package/"include" if (package/"include").is_dir() else package.parent/"include"
    return [base/name for name in ("frametoll.hpp", "rexprobe.hpp")]


def apply_to_copy(sdk):
    base = sdk/"src/gpu/xenos"
    generated = {base/name: instrument(name, (base/name).read_text(encoding="utf8"))
                 for name in DIGESTS}
    for header in headers():
        shutil.copyfile(header, base/header.name)
    for path, text in generated.items():
        path.write_text(text, encoding="utf8", newline="\n")
