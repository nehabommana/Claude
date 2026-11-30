"""Command-line entry point.

Phase 1 implements `validate` and `info`. The remaining subcommands are
declared so the roadmap is visible, and they report clearly that they arrive
in later phases rather than failing obscurely.
"""

from __future__ import annotations

import argparse
import sys

import json
import os

from .animate import compile_storyboard, save_render_spec
from .models import RenderSpec, StoryboardError
from .storyboard import load_storyboard_warnings


def _cmd_validate(args: argparse.Namespace) -> int:
    try:
        sb, warnings = load_storyboard_warnings(args.storyboard)
    except StoryboardError as exc:
        print(f"INVALID: {exc}", file=sys.stderr)
        return 1
    except (OSError, ValueError) as exc:
        print(f"ERROR: could not read storyboard: {exc}", file=sys.stderr)
        return 1

    print(f"OK: '{sb.project.title}' parsed — {len(sb.scenes)} scenes, "
          f"{sb.total_duration:g}s, {sb.project.width}x{sb.project.height} @ {sb.project.fps}fps")
    if warnings:
        print(f"\n{len(warnings)} warning(s):")
        for w in warnings:
            print(f"  - {w}")
        return 2 if args.strict else 0
    return 0


def _cmd_info(args: argparse.Namespace) -> int:
    try:
        sb, _ = load_storyboard_warnings(args.storyboard)
    except (StoryboardError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(f"{sb.project.title}  [{sb.project.width}x{sb.project.height} @ {sb.project.fps}fps]")
    print(f"characters: {', '.join(c.id for c in sb.characters) or '(none)'}")
    t = 0.0
    for s in sb.scenes:
        extra = f"{len(s.layers)} layers" if s.layers else (s.clip or "")
        print(f"  {t:6.1f}s  {s.type.value:<12} {s.id:<18} {s.duration:>5.1f}s  {extra}")
        t += s.duration
    print(f"total: {sb.total_duration:g}s")
    return 0


def _cmd_plan(args: argparse.Namespace) -> int:
    try:
        sb, warnings = load_storyboard_warnings(args.storyboard)
    except (StoryboardError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    for w in warnings:
        print(f"warning: {w}", file=sys.stderr)

    spec = compile_storyboard(sb, assets_dir=args.assets_dir, poses_dir=args.poses_dir)
    out = args.out or f"out/{sb.project.title.replace(' ', '_').lower()}.renderspec.json"
    save_render_spec(spec, out)

    kf = sum(len(c.keyframes) for c in spec.layers)
    print(f"planned '{sb.project.title}' -> {out}")
    print(f"  duration : {spec.duration:g}s @ {spec.fps}fps ({spec.width}x{spec.height})")
    print(f"  layers   : {len(spec.layers)} clips, {kf} keyframes")
    print(f"  texts    : {len(spec.texts)}   audio: {len(spec.audio)}   "
          f"transitions: {len(spec.transitions)}")
    return 0


def _cmd_placeholders(args: argparse.Namespace) -> int:
    from .assets import generate_placeholder_assets

    try:
        sb, _ = load_storyboard_warnings(args.storyboard)
    except (StoryboardError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    try:
        paths = generate_placeholder_assets(sb, assets_dir=args.assets_dir)
    except ImportError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"wrote {len(paths)} placeholder layer(s) under {args.assets_dir}/")
    return 0


def _load_spec_or_storyboard(path: str, assets_dir: str, poses_dir: str = "art/characters"):
    """Return a RenderSpec from either a storyboard file or a RenderSpec JSON.

    Returns (spec, storyboard_or_None). The storyboard is returned too so the
    caller can optionally generate placeholder assets for it.
    """
    ext = os.path.splitext(path)[1].lower()
    if ext == ".json":
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        # A RenderSpec has flat timeline keys; a storyboard has project/scenes.
        if "layers" in data and "scenes" not in data:
            return RenderSpec.from_dict(data), None
    sb, warnings = load_storyboard_warnings(path)
    for w in warnings:
        print(f"warning: {w}", file=sys.stderr)
    return compile_storyboard(sb, assets_dir=assets_dir, poses_dir=poses_dir), sb


def _cmd_render(args: argparse.Namespace) -> int:
    from .render import get_renderer

    try:
        spec, sb = _load_spec_or_storyboard(args.storyboard, args.assets_dir, args.poses_dir)
    except (StoryboardError, OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    if args.placeholders:
        if sb is None:
            print("ERROR: --placeholders needs a storyboard input, not a RenderSpec",
                  file=sys.stderr)
            return 1
        from .assets import generate_placeholder_assets
        try:
            paths = generate_placeholder_assets(sb, assets_dir=args.assets_dir,
                                                poses_dir=args.poses_dir)
            print(f"generated {len(paths)} placeholder layer(s)")
        except ImportError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1

    title = sb.project.title if sb is not None else "render"
    out = args.out or f"out/{title.replace(' ', '_').lower()}.mp4"
    try:
        renderer = get_renderer(args.renderer, codec=args.codec, crf=args.crf)
        written = renderer.render(spec, out)
    except ImportError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"rendered -> {written}")
    return 0


def _cmd_tts(args: argparse.Namespace) -> int:
    from .audio import generate_voiceovers, get_tts

    try:
        sb, _ = load_storyboard_warnings(args.storyboard)
    except (StoryboardError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    try:
        backend = get_tts(args.backend)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    try:
        manifest = generate_voiceovers(sb, backend, assets_dir=args.assets_dir,
                                       overwrite=args.overwrite)
    except ImportError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(f"TTS backend '{backend.name}' -> {len(manifest.tracks)} voiceover(s)")
    if manifest.skipped:
        print(f"  skipped (exist): {len(manifest.skipped)}  (use --overwrite)")
    for note in manifest.notes:
        print(f"  note: {note}", file=sys.stderr)
    return 0


def _cmd_gen_assets(args: argparse.Namespace) -> int:
    from .generate import generate_assets, get_backend, get_segmentation

    try:
        sb, warnings = load_storyboard_warnings(args.storyboard)
    except (StoryboardError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    for w in warnings:
        print(f"warning: {w}", file=sys.stderr)

    try:
        backend = get_backend(args.backend)
        seg = get_segmentation(args.segmentation) if args.mode == "segment" else None
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    try:
        manifest = generate_assets(
            sb, backend, assets_dir=args.assets_dir, mode=args.mode,
            segmentation=seg, overwrite=args.overwrite, poses_dir=args.poses_dir,
        )
    except ImportError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(f"backend '{backend.name}' (mode: {args.mode}) -> {manifest.count} asset(s)")
    print(f"  character sheets : {len(manifest.character_sheets)}")
    print(f"  layers           : {len(manifest.layers)}")
    if manifest.skipped:
        print(f"  skipped (exist)  : {len(manifest.skipped)}  (use --overwrite to regenerate)")
    for note in manifest.notes:
        print(f"  note: {note}", file=sys.stderr)
    return 0


def _cmd_build(args: argparse.Namespace) -> int:
    from .agent import build

    try:
        sb, warnings = load_storyboard_warnings(args.storyboard)
    except (StoryboardError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    for w in warnings:
        print(f"warning: {w}", file=sys.stderr)

    try:
        result = build(
            sb,
            assets_dir=args.assets_dir,
            out_dir=args.out_dir,
            image_backend=args.backend,
            tts_backend=args.tts,
            vision_backend=args.vision,
            mode=args.mode,
            scene_threshold=args.scene_threshold,
            character_threshold=args.character_threshold,
            max_retries=args.max_retries,
            review=not args.no_review,
            render=not args.no_render,
            renderer=args.renderer,
            overwrite=args.overwrite,
            out_path=args.out,
        )
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(f"build '{sb.project.title}':")
    print(f"  assets     : {result.assets}")
    print(f"  voiceovers : {result.voiceovers}")
    if result.review is not None:
        r = result.review
        status = "PASS" if r.passed else "INCOMPLETE"
        print(f"  review     : {status}  ({len(r.scenes)} scenes, "
              f"{r.regenerated} regenerated)")
        for s in r.scenes:
            mark = "ok " if s.passed else "!! "
            chars = " ".join(f"{k}={v:.2f}" for k, v in s.character_scores.items())
            print(f"    {mark}{s.scene_id:<18} scene={s.scene_score:.2f} "
                  f"attempts={s.attempts} {chars}")
    print(f"  renderspec : {result.spec_path}")
    print(f"  video      : {result.video_path or '(not rendered)'}")
    for note in result.notes:
        print(f"  note: {note}", file=sys.stderr)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="sketchreel", description="Storyboard-driven illustrated video agent.")
    sub = p.add_subparsers(dest="command", required=True)

    v = sub.add_parser("validate", help="parse and validate a storyboard")
    v.add_argument("storyboard")
    v.add_argument("--strict", action="store_true", help="treat warnings as failures")
    v.set_defaults(func=_cmd_validate)

    i = sub.add_parser("info", help="print a timeline summary of a storyboard")
    i.add_argument("storyboard")
    i.set_defaults(func=_cmd_info)

    pl = sub.add_parser("plan", help="compile a storyboard into a RenderSpec JSON")
    pl.add_argument("storyboard")
    pl.add_argument("-o", "--out", help="output RenderSpec path (default: out/<title>.renderspec.json)")
    pl.add_argument("--assets-dir", default="out/assets",
                    help="where generated layer assets will live (default: out/assets)")
    pl.add_argument("--poses-dir", default="art/characters",
                    help="where hand-drawn character poses live (default: art/characters)")
    pl.set_defaults(func=_cmd_plan)

    ph = sub.add_parser("placeholders", help="generate placeholder layer art for a preview")
    ph.add_argument("storyboard")
    ph.add_argument("--assets-dir", default="out/assets")
    ph.set_defaults(func=_cmd_placeholders)

    rd = sub.add_parser("render", help="render a storyboard or RenderSpec to mp4")
    rd.add_argument("storyboard", help="a storyboard (.json/.yaml) or a RenderSpec (.json)")
    rd.add_argument("-o", "--out", help="output mp4 (default: out/<title>.mp4)")
    rd.add_argument("--assets-dir", default="out/assets")
    rd.add_argument("--poses-dir", default="art/characters",
                    help="where hand-drawn character poses live (default: art/characters)")
    rd.add_argument("--placeholders", action="store_true",
                    help="generate placeholder art first (storyboard input only)")
    rd.add_argument("--renderer", default="moviepy")
    rd.add_argument("--codec", default="libx264")
    rd.add_argument("--crf", type=int, default=18)
    rd.set_defaults(func=_cmd_render)

    ga = sub.add_parser("gen-assets", help="generate layer art + character reference sheets")
    ga.add_argument("storyboard")
    ga.add_argument("--assets-dir", default="out/assets")
    ga.add_argument("--poses-dir", default="art/characters",
                    help="where hand-drawn character poses live (default: art/characters)")
    ga.add_argument("--backend", default="stub", help="image backend (default: stub)")
    ga.add_argument("--mode", default="separate", choices=["separate", "segment"])
    ga.add_argument("--segmentation", default="stub", help="segmentation backend for --mode segment")
    ga.add_argument("--overwrite", action="store_true", help="regenerate assets that already exist")
    ga.set_defaults(func=_cmd_gen_assets)

    ts = sub.add_parser("tts", help="synthesize scene voiceovers")
    ts.add_argument("storyboard")
    ts.add_argument("--assets-dir", default="out/assets")
    ts.add_argument("--backend", default="stub", help="TTS backend (default: stub/silent)")
    ts.add_argument("--overwrite", action="store_true")
    ts.set_defaults(func=_cmd_tts)

    bd = sub.add_parser("build", help="run the full pipeline: assets -> tts -> review -> render")
    bd.add_argument("storyboard")
    bd.add_argument("-o", "--out", help="output mp4 (default: out/<title>.mp4)")
    bd.add_argument("--assets-dir", default="out/assets")
    bd.add_argument("--out-dir", default="out")
    bd.add_argument("--backend", default="stub", help="image backend")
    bd.add_argument("--tts", default="stub", help="TTS backend")
    bd.add_argument("--vision", default="stub", help="vision review backend")
    bd.add_argument("--mode", default="separate", choices=["separate", "segment"])
    bd.add_argument("--scene-threshold", type=float, default=0.75)
    bd.add_argument("--character-threshold", type=float, default=0.75)
    bd.add_argument("--max-retries", type=int, default=2)
    bd.add_argument("--no-review", action="store_true", help="skip the vision review loop")
    bd.add_argument("--no-render", action="store_true", help="stop before rendering the mp4")
    bd.add_argument("--renderer", default="moviepy")
    bd.add_argument("--overwrite", action="store_true")
    bd.set_defaults(func=_cmd_build)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
