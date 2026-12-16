# Coaster demo

[Watch the 42-second video](coaster-demo.mp4). The clip uses on-screen text and has no audio.

Two of the three sample strokes look pink from above. The target for this example is 0.36 mm of magenta. The first stroke has 0.48 mm. The second has just 0.28 mm above white. The third uses the white spool. Correct the third stroke's assignment and extend the second stroke through the bottom layer. All three now measure 0.48 mm. Check opacity with a cooled physical sample before repeating a plate.

Run `python3 printmax demo --proofs sample` to regenerate the [before](../../examples/agent-check/proof.png) and [after](../prints/corrected.png) sheets. The video uses the actual command output with an exploded illustration of the layers. Vertical distances are exaggerated.

To reproduce the silent clip from the repository root, use Node.js with `@napi-rs/canvas@0.1.80` available to Node, Python 3.11+, Arial and Menlo or system substitutes, and FFmpeg with libx264. Use a shell that preserves binary pipes.

```sh
node scripts/demo.cjs | ffmpeg -f rawvideo -pixel_format rgba -video_size 1280x720 -framerate 24 -i - -an -c:v libx264 -crf 16 -preset fast -pix_fmt yuv420p -movflags +faststart coaster-demo.mp4
```
