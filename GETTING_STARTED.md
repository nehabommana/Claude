# Getting started (no coding needed)

This guide is for non-programmers. It gets you from "I have the project" to
"I'm watching a video" with as little fuss as possible.

## What this tool does, plainly

You describe your video in a simple text file — scene by scene, like a shot
list. The tool reads that file and builds the video for you: it draws each
scene in layers, slides them around for the parallax / pull-back look, adds the
on-screen words and narration, and saves an MP4.

There's a finished example description already in the project:
`examples/street_food_story.json` — your 76-second street-food video.

## The important thing to know

The Kiro window in your browser **can't make the actual video file** (it has no
video software and no internet for downloads). The video gets made on a real
computer. You have two options, easiest first.

---

## Option A — Free online, nothing to install (recommended)

We use **Google Colab**: a free website that runs the tool for you in your
browser. You just press some "Run" buttons.

1. Open the notebook file `notebooks/sketchreel_preview.ipynb` in **Google
   Colab**:
   - Go to <https://colab.research.google.com>
   - Choose **File → Open notebook → GitHub**, paste your repo address
     (`nehabommana/Claude`), and pick `notebooks/sketchreel_preview.ipynb`.
   - (Or in GitHub, open that file and click the **"Open in Colab"** badge at
     the top.)
2. Press the **Run** button (▶) on each cell, top to bottom. Wait for one to
   finish before the next (the first takes a couple of minutes to set up).
3. The last cell **plays the video right there in the page**, and offers to
   download it.

That's it. The preview uses simple colored shapes instead of finished artwork —
that's expected at this stage. It's there to confirm the motion and timing look
right before we add real art.

> If the setup cell complains about "authentication" when downloading the
> project, your repository is private. Tell me and I'll give you the one extra
> step to connect it.

---

## Option B — On your own computer

A bit more setup, but everything stays on your machine.

1. Install two free programs:
   - **Python** (version 3.10 or newer) — <https://www.python.org/downloads/>
   - **FFmpeg** — <https://ffmpeg.org/download.html>
2. Download the project (on GitHub, the green **Code** button → **Download
   ZIP**), and unzip it.
3. Open a terminal (Command Prompt on Windows, Terminal on Mac) in that folder
   and run these two lines:

   ```bash
   pip install -e ".[render]"
   python -m sketchreel.cli render examples/street_food_story.json --placeholders -o preview.mp4
   ```

4. Open `preview.mp4`. Done.

---

## The hybrid way (recommended for a wedding-style video)

For a video like the Sonali & Priyanshu save-the-date, the best results come
from a **mix**: the AI draws the backgrounds and props (mountains, the food
stall, the plate, the sky), and **you supply a small set of hand-drawn pictures
of the two people** — one per pose. The tool layers your characters on top and
animates everything. This keeps the couple looking exactly right, which is the
one thing AI can't do reliably.

There's a ready-made storyboard for this: `examples/save_the_date.json`.

**How to find out which drawings you need.** Run this once (in Colab or on your
computer):

```bash
sketchreel gen-assets examples/save_the_date.json
```

It prints a list like *"provided art missing at art/characters/priyanshu/driving.png"*
for each pose, and drops a placeholder there. For the example, the pictures to
provide are:

- `art/characters/priyanshu/` : `driving`, `eating`, `faded`, `endcard`
- `art/characters/sonali/` : `passenger`, `eating`, `looking`, `at_fridge`, `endcard`

Each should be a **see-through (transparent) PNG** of just that person — no
background. Save your real drawing over the placeholder at the same path, then
build the video. The AI-drawn backgrounds/props land under `out/assets/` and are
redrawn automatically; your character pictures are never touched.

## Making it *your* video

To change the video, you edit the description file
(`examples/street_food_story.json`) — or better, just tell me what you want and
I'll write it for you. In plain terms, each scene has:

- **duration** — how many seconds it lasts.
- **layers** — what's in the scene (a sky, mountains, a food stall, the two
  characters, a prop like steam). Each has a short description of how it should
  look.
- **camera** — how it moves: `hold` (still), `pull_back`, or `parallax_drift`.
- **texts** — words shown on screen, and whether they're fancy (`serif`),
  handwritten (`script`), or plain (`sans`).
- **audio** — what the narrator says (`voiceover`).

No programming — you're filling in blanks.

## When you want *real* artwork (not colored shapes)

That's the next step after the preview. It needs an "art generator" connected —
free if you have a gaming-grade graphics card, or a few dollars with an online
art service. Just ask and I'll set it up and walk you through it gently.

## Stuck?

Tell me exactly what you see (copy any red error text) and I'll sort it out.
