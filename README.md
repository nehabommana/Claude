# sketchreel

A storyboard-driven agent that builds **layered illustrated vertical videos**.
You write a storyboard (JSON); the agent generates per-scene art as separate
transparent layers, animates them with parallax and small prop moves, adds
text and voiceover, stitches in a live-action opener, and self-checks the
result with a vision model.

This is **not** stroke-by-stroke sketching. The look is flat vector-style
shapes with soft gradients and light painterly texture, animated as 2D
cut-outs (background / midground / characters / props) with keyframed
transforms — parallax, pull-backs, slide-ins and small prop animation.

## Pipeline

```
storyboard.json
   │  parse + validate            (Phase 1 ✅)
   ▼
scene plan
   │  image/layer generation      (Phase 4 ✅) [ImageBackend]  ← character reference sheets
   ▼
transparent PNG layers  (bg / mid / characters / props)
   │  keyframer: camera + depth   (Phase 2 ✅)
   ▼
RenderSpec.json  (resolved timeline, keyframes, transitions, text, audio)
   │  render                      (Phase 3 ✅) [Renderer: MoviePy/FFmpeg → Remotion]
   │  voiceover                   (Phase 5 ✅) [TTSBackend]
   ▼
video.mp4  (720×1280, 30fps, live-action intro + illustrated body)
   │  review loop                 (Phase 6 ✅) [VisionBackend] — checks layers & character match
   └──► regenerate failing scenes
```

Each stage communicates through a typed contract (`Storyboard` → `RenderSpec` →
`.mp4`), so backends and even the renderer are swappable without touching
pipeline logic.

## Design choices

- **Core is standard-library only.** Models, loading, validation and (soon) the
  keyframer need no third-party packages, so they run and test anywhere. Heavy
  capabilities (diffusion, SAM, MoviePy, TTS, vision review) live behind
  interfaces and are installed as opt-in extras.
- **Renderer-agnostic `RenderSpec`.** Rendering starts with MoviePy/FFmpeg; the
  spec is JSON designed so a Remotion renderer can consume the same file later.
- **Pluggable backends.** Image generation, segmentation, TTS and review are
  chosen in `config.yaml`, not hardcoded.

## New here / not a programmer?

See **[GETTING_STARTED.md](GETTING_STARTED.md)** for a plain-English walkthrough,
including a free online (Google Colab) way to make a preview video with nothing
to install — the notebook is at
[`notebooks/sketchreel_preview.ipynb`](notebooks/sketchreel_preview.ipynb).

## Install

```bash
pip install -e .                 # core only (no heavy deps)
pip install -e ".[render]"       # + MoviePy/FFmpeg renderer (Phase 3)
pip install -e ".[image]"        # + image-generation backend deps (Phase 4)
pip install -e ".[yaml,dev]"     # + YAML storyboards and dev tooling
```

FFmpeg must be on your PATH for rendering.

## Usage (available today)

```bash
# Validate a storyboard (structure + cross-references). --strict fails on warnings.
sketchreel validate examples/street_food_story.json --strict

# Print a timeline summary.
sketchreel info examples/street_food_story.json

# Compile the storyboard into a renderer-agnostic RenderSpec (keyframes, text,
# audio cues, transitions). Writes out/<title>.renderspec.json.
sketchreel plan examples/street_food_story.json
```

`build` is declared and will be filled in by Phase 6.

### Generate layer assets

```bash
# Default 'stub' backend: dependency-free placeholder PNGs (free, offline).
# Writes character sheets to out/assets/_characters/ and layers to
# out/assets/<scene>/<layer>.png — exactly where the renderer looks.
sketchreel gen-assets examples/street_food_story.json

# Then render for real (no --placeholders needed; the assets now exist):
sketchreel render examples/street_food_story.json -o out/preview.mp4
```

Backends are pluggable via `--backend`. `separate` mode (default) generates one
transparent PNG per layer; `--mode segment` generates a full scene and splits
it with a segmentation backend (`--segmentation`), falling back to per-layer
generation when the segmenter isn't a real one. Character layers are always
conditioned on their reference sheet so the character stays consistent across
scenes. Existing assets are skipped unless you pass `--overwrite`.

### Synthesize voiceover

```bash
# Default 'stub' backend writes a silent WAV fit to each scene (free, offline),
# so timing is preview-able before a real voice is wired in.
sketchreel tts examples/street_food_story.json
```

Voiceovers are written to `out/assets/<scene>/voiceover.wav` — the path the
RenderSpec already references — so `render` muxes them automatically. Swap
`--backend` for a real provider when you want narration. The full offline chain
is `gen-assets` → `tts` → `render`.

### Live-action intro

A `live_action` scene's `clip` is composited full-frame ahead of the
illustrated body, trimmed to the scene's duration, with its `captions` rendered
as timed sans overlays. Drop your opener at the `clip` path in the storyboard.

### Build everything (the agent)

One command runs the whole pipeline — reference sheets, layers, voiceover, the
vision review loop (regenerating scenes that drift off-prompt or off-model),
compiling the RenderSpec, and rendering:

```bash
sketchreel build examples/street_food_story.json -o out/video.mp4
```

With the default stub backends it runs fully offline (rendering aside) and
self-checks every scene. Point the backends at real providers for actual
output:

```bash
sketchreel build examples/street_food_story.json \
    --backend sdxl --tts elevenlabs --vision openai \
    --scene-threshold 0.8 --max-retries 3 -o out/video.mp4
```

Flags: `--no-review` skips the vision loop, `--no-render` stops before the mp4,
`--mode segment` uses scene segmentation, `--overwrite` regenerates existing
assets. The review loop regenerates a failing scene (fresh seed) up to
`--max-retries` times.

### Preview a video now (free, local)

Before any real image generation exists, you can render a full motion preview
of the example using placeholder art — labelled colored shapes per layer — to
check that the parallax, pull-backs, bowl-lift timing, text and transitions
feel right. This needs the render extras and FFmpeg on PATH:

```bash
pip install -e ".[render]"
sketchreel render examples/street_food_story.json --placeholders -o out/preview.mp4
```

`render` accepts either a storyboard (it compiles the RenderSpec for you) or a
RenderSpec JSON produced by `plan`. Drop `--placeholders` once Phase 4 writes
real layer PNGs to `out/assets/<scene>/<layer>.png`.

### What `plan` produces

The keyframer turns each scene's declarative intent into a concrete timeline:

- **Parallax from depth** — a layer's `depth` (0=far, 1=near) scales how much a
  camera move translates or zooms it, so `pull_back`, `parallax_drift` and
  `pan` read as real layered depth.
- **Composed motion** — each layer's transform is the sum of the camera base
  move, a one-shot entrance (fade / slide), and ongoing prop motion
  (`lift_bowl`, `steam`, `bob`, `sway`), sampled into keyframes with easing
  baked in. Static holds collapse to two keyframes; cyclic motion samples
  densely for smoothness.
- **Resolved timeline** — text overlays and captions get absolute start/end
  times and screen positions, voiceover gets a planned audio path for Phase 5,
  and non-cut transitions are emitted on scene boundaries.

## Hybrid character workflow (AI backgrounds + hand-drawn poses)

Character consistency is the one thing automated generation can't guarantee, so
the recommended workflow for character-driven videos is a **mix**: the AI draws
backgrounds and props, and you supply a small set of hand-drawn character
cut-outs (transparent PNGs), one per pose.

A character layer names a `pose` instead of being generated:

```json
{ "id": "priyanshu", "role": "character", "character_id": "priyanshu", "pose": "driving", "depth": 0.65 }
```

That resolves to `art/characters/<character_id>/<pose>.png` (override the base
with `--poses-dir`). Provided character art is **never AI-drawn and never
overwritten** — if a pose file is missing, a labelled placeholder is written
once and you're told where to drop your real PNG. Everything else (backgrounds,
props) is generated normally. See
[`examples/save_the_date.json`](examples/save_the_date.json) for a complete
wedding save-the-date built this way, and
[GETTING_STARTED.md](GETTING_STARTED.md) for the non-coder walkthrough.

## The storyboard format

See [`examples/street_food_story.json`](examples/street_food_story.json) for a
complete 76-second example (live-action intro + four illustrated scenes with
two consistent characters). In short:

- **project** — title, `width`, `height`, `fps`.
- **characters** — `id`, `description`, and either a `reference_sheet` image or
  a `reference_prompt`. The reference is used as conditioning in every scene so
  a character stays consistent.
- **scenes** — ordered, each with a `duration` and a `type`:
  - `live_action`: a `clip` path plus timed `captions`.
  - `illustrated`: `layers` (each with a `role`, a `prompt` or `asset`, and a
    `depth` from 0=far to 1=near that drives parallax), a `camera` move
    (`hold`, `pull_back`, `parallax_drift`, …), optional per-layer `anim` for
    small prop/character motion (e.g. `lift_bowl`), `texts` overlays
    (serif/script/sans), `transition_in`/`transition_out` (cut/wipe/fade), and
    `audio` (TTS `voiceover` or a file).

## Running from this sandbox

The development sandbox has no internet and no GPU, so the actual
generation/rendering runs on **your** machine where you provide API keys and/or
a GPU. The Phase 1 core (models, validation, tests) runs here with stock
Python — no install needed:

```bash
python -m unittest discover -s tests
python -m sketchreel.cli info examples/street_food_story.json
```

## Status

| Phase | Scope | State |
|------|-------|-------|
| 1 | Storyboard + RenderSpec models, loader, validator, CLI, example | ✅ done |
| 2 | Keyframer: camera + depth → layer keyframes, text/audio/transitions | ✅ done |
| 3 | Renderer interface + MoviePy/FFmpeg renderer + placeholder preview | ✅ done |
| 4 | Image/layer generation (interface + stub + separate/segment modes) + character consistency | ✅ done |
| 5 | TTS (interface + silent stub) + voiceover pipeline + live-action trim | ✅ done |
| 6 | Vision review loop (interface + stub) + `build` orchestrator | ✅ done |

| 7 | Hybrid workflow: AI backgrounds/props + hand-drawn character poses | ✅ done |

The framework is complete end to end with dependency-free stub backends. To
produce real art/narration/review, add a provider module implementing the
relevant interface (`ImageBackend`, `TTSBackend`, `VisionBackend`) and select it
with the matching `--backend` / `--tts` / `--vision` flag — no pipeline changes
needed.
