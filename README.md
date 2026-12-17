# 3D Print Max

**Give your AI assistant a way to check its work before you hit Print.**

Tell it what you're making in plain English. 3D Print Max gives Codex, Claude Code and other assistants eight skills to inspect your model, measure the paths Bambu Studio generated and test a fix on a copy.

[Install](docs/INSTALL.md) · [Chat guide](docs/ASSISTANTS.md#try-it-in-an-ordinary-chat) · [21 test kits](MODELS.md)

## Would you print 80 of these?

> I need 80 white coasters with three magenta flowers on each. Can you check one before I start?

| Before | Check | After |
| :---: | :---: | :---: |
| ![Two magenta flowers appear on a white coaster. The top flower is missing.](docs/blossoms/before.png) | ![The checker marks the top flower red for wrong filament and the right flower orange for too little magenta.](docs/blossoms/check.png) | ![Three magenta flowers appear after correcting the assignment and deepening the right inlay.](docs/blossoms/after.png) |

*3D Print Max output from two Bambu Studio slices. The middle image compares the first slice with the intended design.*

You can spot the missing flower. **Can you tell which of the other two is too thin?** Both look the same shade in Preview.

- **Right flower, marked orange.** One layer of magenta covers the white base here. The left flower has four. I deepened the right inlay to match, keeping the coaster flat.
- **Top flower, marked red.** The file assigned it to white. Making it thicker would just add more white. I switched it to magenta.

I put both mistakes in this example because I've run into both. More layers helped when the backing showed through the red artwork on my bookmark. A friend's pink coaster design came out white even with magenta loaded. That one came down to the filament assignment.

**Would I start the batch?** I'd test one first. The revised slice measured **0.48 mm of magenta** at all three sample points, above this design's 0.36 mm target. The full scan still flagged some edges, and only a [cooled swatch](examples/workshop/verified-colour/colour.3mf) can show how well this filament hides the white.

[Download both coaster models and see the measurements](docs/blossoms/README.md) · [Check your own artwork](skills/print-send/PROOF.md)

## Try it on your next print

**In a chat app**, [download the one-file guide](https://github.com/kaenugget/3D-Print-Max/releases/download/v0.7.0-beta.1/3D-Print-Max-for-Chat.md) and attach it with a screenshot of your plate in Preview. You'll get advice on what to check. For measurements like the ones above, use the local tools.

**With a local assistant**, [download the beta ZIP](https://github.com/kaenugget/3D-Print-Max/releases/download/v0.7.0-beta.1/3d-print-max-0.7.0-beta.1.zip), unzip it and open a terminal in the folder containing `printmax`. Use Python 3.11 or later. On Windows, use `py -3` in place of `python3`.

```sh
python3 printmax demo
python3 printmax install auto --dry-run
```

The demo checks a simpler three-stroke logo offline. The second command shows which assistants it found. Remove `--dry-run` to install, then start a fresh session. Give your assistant the original design, the sliced plate and a question in your own words.

> Check this plate before I print it. Show me the biggest risk, what you measured and the smallest test I can run. Leave my original file alone.

[Choose an assistant or install with uv](docs/INSTALL.md#pick-your-assistants) · [Connect read-only tools through MCP](docs/ASSISTANTS.md#connect-a-local-mcp-client) · [Watch the 42-second demo](https://github.com/kaenugget/3D-Print-Max/releases/download/v0.7.0-beta.1/coaster-demo.mp4)

## What else can I ask?

| Ask your assistant | What it can do |
| --- | --- |
| “Will this magnet stay in without glue?” | [Make a small fit test](examples/workshop/fit) and [check the sliced pocket](skills/print-send/PREFLIGHT.md) before you print the whole part. |
| “I've only printed PLA. Where do I start with PETG?” | [Choose a profile and a few calibration prints](skills/print-guide/ONBOARDING.md) for the new roll. |
| “Make the grip rougher, but keep the lid fitting.” | [Compare the edited model with the original](skills/print-model/SKILL.md) and [check the mating surfaces](skills/print-fit/SKILL.md). |
| “My supports used to peel off cleanly. What changed?” | [Compare the slice with a saved recipe](skills/print-send/PREFLIGHT.md#preserve-an-approved-support-recipe), including settings on individual parts. |
| “Two pieces came loose. Do I have to start over?” | [Identify the affected parts](skills/print-recover/SKILL.md) and build a replacement plate once you've counted the good pieces. |
| “Can I finish by Friday with what's left on these spools?” | [Estimate time, cost and filament per colour](skills/print-production/SKILL.md) from a sliced plate and the number of usable sets. |

When a test works, [save the result in your local notebook](skills/print-send/LEARNING.md). Next time you use that spool and backing, your assistant can start with your measurement, even if you've [switched assistants](docs/ASSISTANTS.md#switch-assistants).

## What happens at the printer?

One of my A1 jobs reported **81/81 layers finished**. The camera had shown tangled filament at layer 13. That's why [print-watch](skills/print-watch/SKILL.md) checks the early layers closely and asks how many parts actually came off the bed in usable shape.

The CLI never sends a print. An assistant controlling Studio needs your approval for each send. Watching is optional and starts in observe-only mode. You can opt in to one verified pause for a confirmed failure. The assistant never resumes or cancels automatically.

Studio control and camera capture currently require macOS. [See platform support and dependencies](docs/INSTALL.md#compatibility).

[All workflows](WORKFLOWS.md) · [Share a print result](CONTRIBUTING.md) · [Report first-use feedback](CONTRIBUTING.md#give-first-use-feedback) · [MIT licence](LICENSE) · [Photo credits](docs/prints/README.md)

Independent of printer and slicer vendors.
