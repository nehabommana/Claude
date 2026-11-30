"""Command-line entry point.

Phase 1 implements `validate` and `info`. The remaining subcommands are
declared so the roadmap is visible, and they report clearly that they arrive
in later phases rather than failing obscurely.
"""

from __future__ import annotations

import argparse
import sys

from .animate import compile_storyboard, save_render_spec
from .models import StoryboardError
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

    spec = compile_storyboard(sb, assets_dir=args.assets_dir)
    out = args.out or f"out/{sb.project.title.replace(' ', '_').lower()}.renderspec.json"
    save_render_spec(spec, out)

    kf = sum(len(c.keyframes) for c in spec.layers)
    print(f"planned '{sb.project.title}' -> {out}")
    print(f"  duration : {spec.duration:g}s @ {spec.fps}fps ({spec.width}x{spec.height})")
    print(f"  layers   : {len(spec.layers)} clips, {kf} keyframes")
    print(f"  texts    : {len(spec.texts)}   audio: {len(spec.audio)}   "
          f"transitions: {len(spec.transitions)}")
    return 0


def _not_yet(phase: str):
    def _run(args: argparse.Namespace) -> int:
        print(f"'{args.command}' lands in {phase}. Not implemented yet.", file=sys.stderr)
        return 3
    return _run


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
    pl.set_defaults(func=_cmd_plan)

    for name, phase in (
        ("gen-assets", "Phase 4 (image/layer generation)"),
        ("render", "Phase 3 (renderer)"),
        ("build", "Phase 6 (full pipeline + review loop)"),
    ):
        sp = sub.add_parser(name, help=f"[{phase}]")
        sp.add_argument("storyboard")
        sp.set_defaults(func=_not_yet(phase))

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
