"""The orchestrator: run the whole agent end to end.

    reference sheets + layers  (generate)
        -> voiceover            (tts)
        -> review + regenerate  (vision loop)
        -> compile RenderSpec   (keyframer)
        -> render               (renderer)  -> final mp4

Each step uses a pluggable backend; the defaults are the dependency-free stubs,
so a full dry run (everything except the FFmpeg render) works offline. Pass
``render=False`` to stop before rendering, or point the backends at real
providers for actual art, narration and checking.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Optional

from .animate import compile_storyboard, save_render_spec
from .audio import generate_voiceovers, get_tts
from .generate import generate_assets, get_backend, get_segmentation
from .models import Storyboard
from .review import ReviewReport, get_vision, review_and_fix


@dataclass
class BuildResult:
    spec_path: str
    video_path: Optional[str] = None
    review: Optional[ReviewReport] = None
    notes: list[str] = field(default_factory=list)
    assets: int = 0
    voiceovers: int = 0


def build(
    sb: Storyboard,
    *,
    assets_dir: str = "out/assets",
    out_dir: str = "out",
    image_backend: str = "stub",
    tts_backend: str = "stub",
    vision_backend: str = "stub",
    mode: str = "separate",
    scene_threshold: float = 0.75,
    character_threshold: float = 0.75,
    max_retries: int = 2,
    review: bool = True,
    render: bool = True,
    renderer: str = "moviepy",
    overwrite: bool = False,
    out_path: Optional[str] = None,
) -> BuildResult:
    os.makedirs(out_dir, exist_ok=True)
    slug = sb.project.title.replace(" ", "_").lower()
    notes: list[str] = []

    # 1) Art: reference sheets + layers.
    img = get_backend(image_backend)
    seg = get_segmentation("stub") if mode == "segment" else None
    gen = generate_assets(sb, img, assets_dir=assets_dir, mode=mode,
                          segmentation=seg, overwrite=overwrite)
    notes.extend(gen.notes)

    # 2) Voiceover.
    voice = generate_voiceovers(sb, get_tts(tts_backend), assets_dir=assets_dir,
                                overwrite=overwrite)
    notes.extend(voice.notes)

    # 3) Review + targeted regeneration.
    report: Optional[ReviewReport] = None
    if review:
        report = review_and_fix(
            sb, get_vision(vision_backend), img, assets_dir=assets_dir,
            scene_threshold=scene_threshold, character_threshold=character_threshold,
            max_retries=max_retries, mode=mode,
        )
        if not report.passed:
            failing = [s.scene_id for s in report.scenes if not s.passed]
            notes.append(f"review: {len(failing)} scene(s) still below threshold "
                         f"after retries: {', '.join(failing)}")

    # 4) Compile the RenderSpec.
    spec = compile_storyboard(sb, assets_dir=assets_dir)
    spec_path = os.path.join(out_dir, f"{slug}.renderspec.json")
    save_render_spec(spec, spec_path)

    result = BuildResult(
        spec_path=spec_path, review=report, notes=notes,
        assets=gen.count, voiceovers=len(voice.tracks),
    )

    # 5) Render.
    if render:
        from .render import get_renderer
        out_path = out_path or os.path.join(out_dir, f"{slug}.mp4")
        try:
            result.video_path = get_renderer(renderer).render(spec, out_path)
        except ImportError as exc:
            notes.append(f"render skipped: {exc}")
    return result
