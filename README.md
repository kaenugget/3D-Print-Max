# 3D Print Max

**Design parts, set up your slicer and run prints with the AI assistant you already use.**

3D Print Max adds **eight skills, 21 printable test kits and a local notebook** to Codex, Claude Code, Gemini CLI and other assistants. Start with an idea, a photo or an existing model. Keep using Bambu Studio.

[Install](docs/INSTALL.md) · [Try it in chat](docs/ASSISTANTS.md#try-it-in-an-ordinary-chat) · [Test kits](MODELS.md)

## From one magnetic lid to ten finished boxes

> I want a little box with a magnetic lid. I have black PLA and some 6 mm magnets. Can we make ten by Friday?

1. **Design the box.** Tell your assistant what goes inside and give it the measurements. It can build an editable model or modify a copy of one you already have.
2. **Test the fit.** For a 6 mm magnet, it can make [a small strip with four pocket sizes](examples/disc-trial.stl). Tell it which one held best after cooling. It can carry that size into the lid for a test print.
3. **Prepare the plate.** Compare [six ways to place the box](skills/print-edit/DESIGN_CHECKS.md#compare-six-ways-to-place-one-part), see where supports would touch and try a [textured finish](skills/print-guide/FINISHING.md) on the outside. Open the project in Studio to make adjustments.
4. **Plan the batch.** [Compare sliced layouts](skills/print-production/SKILL.md), estimate the cost per box and see whether you have enough PLA and printer time for ten complete sets.
5. **Send and watch.** On macOS, an assistant with computer access can send the plate through Studio after you approve it, [watch through the printer camera or Tapo](skills/print-watch/SKILL.md) and save a timelapse.
6. **Reprint only what's missing.** If two lids fail, count the good pieces. Your assistant can [prepare a replacement plate](skills/print-recover/SKILL.md) with just those two lids.

**Next time, ask “Which pocket size worked with my black PLA?”** Save your measurements and results in the [local notebook](skills/print-send/LEARNING.md) and your assistant can look them up, even if you [switch assistants](docs/ASSISTANTS.md#switch-assistants).

## What can I ask it to do?

| Start with a real job | What you get |
| --- | --- |
| “I bought my first roll of PETG. Where do I start?” | [A calibration plan](skills/print-guide/ONBOARDING.md) with a suggested profile and small test models for that roll. |
| “Can you remake this broken plastic tab?” | [A traced outline and an STL](skills/print-edit/WORKSHOP.md#reconstruct-a-flat-replacement) from a straight-on photo and measurements of a flat part. |
| “Move these holes. Leave the latch alone.” | [A revised copy and matching views](skills/print-model/SKILL.md) showing what changed. |
| “Why does this connector jam halfway in?” | [An insertion test](skills/print-fit/SKILL.md) that locates collisions along the sampled motion. |
| “My supports used to peel off cleanly.” | [A comparison with your saved support settings](skills/print-send/PREFLIGHT.md#preserve-an-approved-support-recipe), including overrides on individual parts. |
| “How can I hide the seam on this vase?” | [A trial comparing seam settings](skills/print-guide/SLICING.md) with the same material and orientation. |
| “Will the white lettering show up on black?” | [A colour swatch](examples/workshop/verified-colour/colour.3mf) to print and [a map of thin or missing artwork](skills/print-send/PROOF.md) in your sliced file. |

[Explore all workflows](WORKFLOWS.md) · [Slicer settings for PLA, PETG and TPU](skills/print-guide/SLICING.md) · [Printable samples](MODELS.md)

## Make your first test piece

**Just want advice?** [Download the one-file chat guide](https://github.com/kaenugget/3D-Print-Max/releases/download/v0.7.0-beta.1/3D-Print-Max-for-Chat.md), attach it to a chat and describe your project. Add a photo or slicer screenshot. A chat attachment alone can't edit local files or operate Studio.

**Want your assistant to make something?** [Download the beta ZIP](https://github.com/kaenugget/3D-Print-Max/releases/download/v0.7.0-beta.1/3d-print-max-0.7.0-beta.1.zip), unzip it and open a terminal in the folder containing `printmax`. Use Python 3.11 or later. On Windows, use `py -3` in place of `python3`.

```sh
python3 printmax install auto --dry-run
```

Review the detected assistants, then remove `--dry-run` to install. Start a fresh session and try this prompt.

> Use 3D Print Max to make a test strip for a 6 mm magnet. Give me four pocket sizes, each 2 mm deep with 1 mm of plastic underneath. Save the STL and explain how to tell the sizes apart. Don't send anything to the printer.

You can also make the same file directly, offline, without an AI account or a printer.

```sh
python3 printmax gauge --diameter 6 --depth 2 --floor 1 --out magnet-fit.stl
```

Open `magnet-fit.stl` in your slicer. From the pointed end, the pocket diameters are **5.90, 6.00, 6.10 and 6.20 mm**. [How to test the fit](skills/print-guide/PLANNING.md#test-a-vertical-round-seat)

[Choose an assistant or install with uv](docs/INSTALL.md#pick-your-assistants) · [Connect read-only tools through MCP](docs/ASSISTANTS.md#connect-a-local-mcp-client) · [Update or uninstall](docs/INSTALL.md#update-your-copies)

## Why I built it

I knew how I wanted my prints to turn out. Getting useful help from AI often meant knowing what had gone wrong first.

On a bookmark I made, the backing showed through the red artwork. Adding more red layers helped. A friend had magenta loaded, but their pink coaster design printed white. Adding layers there would have just printed more white. The artwork was assigned to the wrong filament.

I put both mistakes into [one coaster you can open in Bambu Studio](docs/blossoms/README.md). The walkthrough shows how your assistant can tell the difference and measure the fix.

I also had an A1 print report **81/81 layers finished** after the camera showed tangled filament at layer 13. That's why Print Max tracks what the printer reported separately from how many usable parts you actually got.

## What needs your approval?

You decide when to print. The command-line tools never send jobs. An assistant controlling Studio needs a fresh go-ahead for each send. Monitoring is optional and defaults to observation. You can [allow one pause for a confirmed failure](skills/print-watch/SKILL.md#confirmed-failure-procedure). The assistant never resumes or cancels automatically.

Studio control and camera capture require macOS and an assistant with computer access. Some modelling tools need Blender or uv. [See platform support](docs/INSTALL.md#compatibility).

[Share a trial](CONTRIBUTING.md) · [Give first-use feedback](CONTRIBUTING.md#give-first-use-feedback) · [MIT licence](LICENSE) · [Photo credits](docs/prints/README.md)

Independent of printer and slicer vendors.
