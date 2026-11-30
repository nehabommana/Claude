"""sketchreel — a storyboard-driven agent for layered illustrated videos.

Pipeline (each stage is a swappable contract):

    storyboard JSON -> scene plan -> layer assets -> RenderSpec -> video.mp4
                                                          |-> review loop

Phase 1 (this commit) ships the typed models, loading and validation. Later
phases add the keyframer, renderers, image/segmentation backends, TTS and the
vision-model review loop.
"""

__version__ = "0.1.0"
