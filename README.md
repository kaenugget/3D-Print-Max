# 3D Print Max

**You can ask AI anything about 3D printing. The hard part is knowing what to ask.**

When you're new to 3D printing, everything can look right on screen. Hours later, you find out the hinge won't turn, the supports are trapped inside the part or the lettering is so thin you can see the colour underneath.

Your AI assistant can miss those details too.

**3D Print Max brings practical 3D printing knowledge to your AI assistant.** Its eight skills include guides, 30 printable reference kits and tools to inspect your model and the file your slicer sends to the printer.

Tell it what you're making and how it should work. It can flag something you overlooked, explain why it matters and suggest a small test before you print the whole thing.

[Install the skills](docs/INSTALL.md) · [Chat guide](docs/ASSISTANTS.md#try-it-in-an-ordinary-chat) · [Model library](MODELS.md)

## The details that are easy to miss

| You say | What your assistant can bring up |
| --- | --- |
| “Add a latch I can open every day.” | Does the arm have room to bend? Try [three different catches](MODELS.md#try-the-latch-with-your-assistant) and see which still holds after repeated use. |
| “Make this connector fit.” | Two parts can fit in their final position and still collide [on the way in](skills/print-fit/SKILL.md). |
| “Add supports under this ledge.” | How will you get them out? [Turning the part](skills/print-edit/DESIGN_CHECKS.md#compare-six-ways-to-place-one-part) could make the supports easier to reach or remove the need for them. |
| “Give it a grippy texture.” | [Fuzzy skin](skills/print-guide/FINISHING.md) can also roughen threads and sliding surfaces. Keep those areas smooth. |
| “Print this logo in pink.” | Which spool will the printer use? [Count the layers of pink](docs/blossoms/README.md) at the thinnest stroke before changing the design. |

## Try a small print first

A logo can lose a stroke before the printer even starts. On our A1 test, changing one slicer setting brought back the four thinnest lines. [Compare the actual paths](MODELS.md#will-the-letters-survive-slicing).

Tell your assistant what you see. It can suggest a [test for easier support removal](MODELS.md#support-release-experiment), a [way to tell layer steps from a seam](MODELS.md#which-lines-can-you-see) or a [calibration check for a new roll](MODELS.md#where-should-i-start).

## Reference models for you and your AI

You shouldn't have to know the term “snap fit” to ask for a lid that clicks shut.

Browse the [model library](MODELS.md) by what you want the part to do. You'll find [snap latches](examples/workshop/snap), [hinges](examples/workshop/hinge), [sliding joints](examples/workshop/slide), [hooks](examples/workshop/hooks), [threads](examples/workshop/thread) and [magnet pockets](examples/workshop/fit). Open the files in your slicer, ask your assistant to explain how they work or adapt one to your project.

The latch kit has **one flexible arm and three catches** with different amounts of space between the parts. Print them with your own filament to feel how much difference a tenth of a millimetre makes.

**Shortening the arm makes it harder to bend.** Even if you're only printing a small test piece, keep the full arm and the wall it attaches to. Save the result in your [local notebook](skills/print-send/LEARNING.md) so your next project can start with what worked.

## Why I built it

On a bookmark I made, the backing showed through the red artwork. Adding more red layers helped. Later, a friend's pink coaster design printed white even though they had magenta loaded. The artwork was assigned to the white filament. Making it thicker would have printed more white.

I wanted my assistant to investigate both possibilities even if all I said was “the colour looks wrong.”

In a [small test with two local AI models](docs/BENCHMARK.md), both missed the wrong spool even after reading the guide. That's why the package also includes tools that read the instructions the slicer generated. [Open the coaster example](docs/blossoms/README.md) to see where the filament was wrong and where there was too little of it.

## Help throughout a print

- **Design and edit.** [Recreate a flat part from a photo and measurements](skills/print-edit/WORKSHOP.md#reconstruct-a-flat-replacement), modify a model and [compare the new copy with the original](skills/print-model/SKILL.md).
- **Learn your printer.** [Set up a new roll](skills/print-guide/ONBOARDING.md), try calibration pieces and choose [settings for PLA, PETG or TPU](skills/print-guide/SLICING.md). Compare a new slice with the [support settings that worked last time](skills/print-send/PREFLIGHT.md#preserve-an-approved-support-recipe).
- **Plan a batch.** [Compare layouts, cost, time and filament per spool](skills/print-production/SKILL.md). If some pieces fail, [prepare a replacement plate](skills/print-recover/SKILL.md) for just the ones you need.
- **Send and monitor.** On macOS, an assistant with computer access can send a job through Bambu Studio with your approval, [watch the printer camera or Tapo](skills/print-watch/SKILL.md), flag trouble and save a timelapse.

## Try it with your own project

> I'm new to 3D printing. Here's what I want to make and how I'll use it. What am I likely to overlook? Show me a similar part from the library, explain what could go wrong and help me test that first.

**In a chat app**, [download the one-file guide](https://raw.githubusercontent.com/kaenugget/3D-Print-Max/main/skills/print-guide/CHAT.md) and attach it with a photo, sketch or slicer screenshot. You can [browse the reference parts](MODELS.md) yourself. The attachment gives advice only.

**With Codex, Claude Code, Gemini CLI or another local assistant**, [download the current source ZIP with all 30 kits](https://github.com/kaenugget/3D-Print-Max/archive/refs/heads/main.zip), unzip it and open a terminal in the folder containing `printmax`. Use Python 3.11 or later. On Windows, use `py -3` in place of `python3`.

```sh
python3 printmax install auto --dry-run
```

Review the detected assistants, remove `--dry-run` to install and start a fresh session. The eight skills share the reference kits and can [look up the same local notes](docs/ASSISTANTS.md#switch-assistants).

[Installation options](docs/INSTALL.md) · [Read-only MCP tools](docs/ASSISTANTS.md#connect-a-local-mcp-client) · [All workflows](WORKFLOWS.md)

## At the printer

You approve each send. The command-line tools never send a print. Monitoring is optional and defaults to observation. You can [allow one pause for a confirmed failure](skills/print-watch/SKILL.md#confirmed-failure-procedure). The assistant never resumes or cancels automatically.

Studio control and camera capture require macOS. Some modelling tools need Blender or uv. [See platform support](docs/INSTALL.md#compatibility).

[Share a print trial](CONTRIBUTING.md) · [Give feedback](CONTRIBUTING.md#give-first-use-feedback) · [MIT licence](LICENSE) · [Photo credits](docs/prints/README.md)

Independent of printer and slicer vendors.
