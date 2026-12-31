# 3D Print Max

**Give your AI assistant the 3D printing experience you wish you had on day one.**

You ask for a coaster with your friend's name on it. The preview looks great. Two hours later the thin strokes are missing, the white letters look grey and there's a ridge down the side.

Would you have known to ask about line width, colour depth and seam placement? Your AI can miss all three, too.

**3D Print Max teaches your assistant to bring those things up before you print.** Tell it what you're making and which face needs to look good. It can inspect the model, suggest a small test, edit a copy and check the paths your slicer actually produced. You keep using your usual slicer.

[Install the 12 skills](docs/INSTALL.md) · [Try it in a chat](docs/ASSISTANTS.md#try-it-in-an-ordinary-chat) · [Browse 39 printable kits](MODELS.md)

Start with **3D Print Max**. In Codex, try `$print-max Design and print this figurine. Can I get the supports out of its mouth?` You can also describe your 3D print in ordinary language. The assistant chooses the relevant checks and waits for approval before sending.

## “How do I make this print look better?”

**“I just opened a new roll. What should I calibrate?”**

Start with the right filament profile and a [first-layer square](examples/workshop/first-layer/first-layer.stl). Your assistant can walk you through [flow dynamics and flow rate](skills/print-guide/ONBOARDING.md), then help you read a small flat tile. Look for gaps between lines and ridges you can feel.

**“I want the supports to come off cleanly.”**

First, try turning the part so it needs fewer supports. If it still needs them, check where you'll get a finger or tool in. Try the [small ledge](MODELS.md#support-release-experiment) before printing the whole model. On our A1 with PLA, try a 0.20 mm top gap first. If it sticks, compare 0.24 mm. If the underside sags, try less.

**“Can I see where the supports go before I print?”**

Ask for a [layer preview](skills/print-send/PREFLIGHT.md#track-a-single-job) from the sliced plate. Press Play, rotate the build and pause just before a roof closes. Toggle the orange supports to see whether you could actually reach them inside a drawer or hinge. The preview runs offline and leaves the slice alone. If support might lock a moving part, [compare new slices on private copies](skills/print-fit/PRINT_IN_PLACE.md#try-corrections-on-private-copies) before committing to a print.

**“Supports were on. Why did the smile on my vase collapse?”**

Our old check counted 108 layers of support and missed a failed smile. When we reconstructed the slice, the supports stopped at the legs. The middle of the smile started in thin air. Print Max now [checks the paths under each new piece](skills/print-send/SUPPORTS.md), shows the affected layer up close and can try support settings on disposable copies.

**“Can we hide those layer lines?”**

Steps across a dome, a vertical scar and ridges on a flat top need [different fixes](MODELS.md#which-lines-can-you-see). Compare 0.20 and 0.12 mm layers on the dome if your profile supports both. Move the seam to the back for the scar. Check flow before trying ironing on the flat top.

**“Are the lines in my logo thick enough?”**

Check that the slicer kept the thinnest stroke **and** left the hole in the “e” open. In [our A1 test](MODELS.md#will-the-letters-survive-slicing), switching the wall generator from Classic to Arachne restored strokes from 0.20 to 0.35 mm, but widened some lines. If the whole logo is there and still looks pale, check the spool assignment and [how many solid layers cover the backing](docs/blossoms/README.md).

## Try it on your next print

> I'm new to printing. Here's my model and the filament I have. The front needs to look good. What am I likely to miss? Show me the smallest test worth doing before I print the whole thing.

With the local tools, your assistant can [review a model before slicing](skills/print-guide/FINISHING.md) and point out narrow details, visible slopes and areas that may need supports. After a cooled test, you can [save what worked for that roll](skills/print-guide/FINISHING.md#remember-a-finish) and reuse it in a matching project.

## Reference models for you and your AI

You shouldn't have to know the term “snap fit” to ask for a lid that clicks shut.

**Will the hinge actually turn?** A slider can look fine on screen and print shut. Ask your assistant to [check a print-in-place joint](skills/print-fit/PRINT_IN_PLACE.md). It can try the intended movement, find the tightest gap in the sliced layers and show where a brim or support could lock the parts together. Then try one cooled print before making a batch.

Browse the [model library](MODELS.md) by what you want the part to do. Try a [push-button catch](examples/workshop/button-release), [print a hinge in one piece](MODELS.md#print-in-place), [mesh two gears](examples/workshop/gears) or [track down a leak](MODELS.md#where-is-the-water-getting-out). There are also [threads, magnet pockets and screw seats](MODELS.md#holes-and-fasteners). Open the files in your slicer, ask your assistant to explain how they work or adapt one to your project.

The [snap latch kit](examples/workshop/snap) has **one flexible arm and three catches** with different amounts of space between the parts. Print them with your own filament to feel how much difference a tenth of a millimetre makes.

**Shortening the arm makes it harder to bend.** Even if you're only printing a small test piece, keep the full arm and the wall it attaches to. Save the result in your [local notebook](skills/print-send/LEARNING.md) so your next project can start with what worked.

## Why I built it

On a bookmark I made, the backing showed through the red artwork. Adding more red layers helped. Later, a friend's pink coaster design printed white even though they had magenta loaded. The artwork was assigned to the white filament. Making it thicker would have printed more white.

I wanted my assistant to investigate both possibilities even if all I said was “the colour looks wrong.”

In a [small test with two local AI models](docs/BENCHMARK.md), both missed the wrong spool even after reading the guide. That's why the package also includes tools that read the instructions the slicer generated. [Open the coaster example](docs/blossoms/README.md) to see where the filament was wrong and where there was too little of it.

## The drawer that came off the bed at layer 880

Studio estimated nearly ten hours for my 200 mm tall under-desk drawer. By layer 880 of 1,000, the drawer had come loose and the printer was laying down loops of white filament.

<img src="docs/drawer-watch.png" width="600" alt="Loose white filament across the empty build plate and the assistant’s report that it pressed Pause">

*Excerpts from the Tapo camera and the assistant’s alert. The printer name is hidden.*

I’d opted into automatic pauses for confirmed failures. The assistant pressed **Pause** once. The head parked and Studio offered **Resume**, but it still said **Printing**. Monitoring ended with that contradiction unresolved. [Print Watch](skills/print-watch/SKILL.md) now calls for another check within five seconds and an immediate alert, without pressing Pause again.

**What could we have caught before sending?** The drawer stood on a 40 mm base along the direction the bed moves, with no brim. Turning it a quarter turn put 124.4 mm along that axis. An outer brim also ran between moving parts. Either change needed a closer look in Preview.

We don’t know what knocked the drawer loose. [Preflight](skills/print-send/PREFLIGHT.md#tall-parts-and-detachment) now holds tall, narrow slices for review and remembers reported adhesion problems on the same printer and project. The watch checks more often as those prints get taller.

## Help throughout a print

- **Design and edit.** [Recreate a flat part from a photo and measurements](skills/print-edit/WORKSHOP.md#reconstruct-a-flat-replacement), modify a model and [compare the new copy with the original](skills/print-model/SKILL.md).
- **Will my filter be due during this print?** [Track print hours](skills/print-send/SHOP.md#print-hours-and-filter-changes) for each printer. Set separate reminders for filters and nozzles. Even a failed print counts toward use.
- **Will the roll last?** [Track each roll](skills/print-inventory/SKILL.md) and see what will remain after the plate, startup allowance and reserve. Correct a failed job with a scale and check monthly spending.
- **Can you still reach that screw once the lid is on?** [Play the assembly](skills/print-assembly/SKILL.md), check tool access and magnet polarity, then get a shopping list. Try `python3 printmax assembly --demo --out lamp-study`. The sample leaves two physical checks open and exits 2.
- **Investigate a snapped clip.** [Compare two frame designs](skills/print-strength/SKILL.md) at the same push distance. See where stress moves and what happens to the force needed for insertion. Try `python3 printmax strength --demo --out clip-study`.
- **Learn your printer.** [Set up a new roll](skills/print-guide/ONBOARDING.md), try calibration pieces and choose [settings for PLA, PETG or TPU](skills/print-guide/SLICING.md). Compare a new slice with the [support settings that worked last time](skills/print-send/PREFLIGHT.md#preserve-an-approved-support-recipe).
- **Plan a batch.** [Compare layouts, cost, time and filament per spool](skills/print-production/SKILL.md). If some pieces fail, [prepare a replacement plate](skills/print-recover/SKILL.md) for just the ones you need.
- **See what will print.** Before you say go, [review a picture of the sliced plate](skills/print-send/PREFLIGHT.md#track-a-single-job), quantities, spool colours, time, cost and why your assistant chose those settings. A white logo mapped to the wrong slot needs a different fix from a white layer thin enough to see through.
- **Keep an eye on it.** On macOS, an assistant with computer access can send once through Bambu Studio with your approval and [watch the printer camera or Tapo](skills/print-watch/SKILL.md#watching-over-time). Choose quiet alerts, progress photos or every inspection. The timelapse stays local.
- **Carry the result forward.** Tell your assistant how the cooled part fit or which colours showed through. [Keep those requirements with the design](skills/print-send/LEARNING.md), then test one piece and a full plate before repeating a large order.

## Get started

**In a chat app**, [download the one-file guide](https://raw.githubusercontent.com/kaenugget/3D-Print-Max/main/skills/print-guide/CHAT.md) and attach it with a photo, sketch or slicer screenshot. You can [browse the reference parts](MODELS.md) yourself. The attachment gives advice only.

**With Codex, Claude Code, Gemini CLI or another local assistant**, [download the current source ZIP with all 39 kits](https://github.com/kaenugget/3D-Print-Max/archive/refs/heads/main.zip), unzip it and open a terminal in the folder containing `printmax`. Use Python 3.11 or later. On Windows, use `py -3` in place of `python3`.

```sh
python3 printmax install auto --dry-run
```

Review the detected assistants, remove `--dry-run` to install and start a fresh session. The 12 skills share the reference kits and can [look up the same local notes](docs/ASSISTANTS.md#switch-assistants).

[Installation options](docs/INSTALL.md) · [Read-only MCP tools](docs/ASSISTANTS.md#connect-a-local-mcp-client) · [All workflows](WORKFLOWS.md)

## Will it work with my printer?

Try asking **“I switched to a 0.6 mm nozzle on my P1S. Will the small letters still print?”** The assistant can flag strokes and gaps that need a closer look, prepare a fresh slice and help you check what survived in Preview.

Run `python3 printmax printers` to [find your printer and nozzle](skills/print-guide/PRINTERS.md). Offline checks have run with 0.2, 0.4, 0.6 and 0.8 mm nozzles across Bambu, Prusa and Creality profiles in Bambu Studio. Sending and device monitoring remain Bambu-specific.

## At the printer

**“Will the underside of this drawer lip look clean?”** A bridge can reach both ends and still sag between them. The [support check](skills/print-send/SUPPORTS.md#review-the-underside) marks examples in layer playback and holds the job for a finish review. Try the part on its side and compare the sliced paths before committing a plate.

If you design on one computer and print from another, [check both installations](docs/INSTALL.md#keep-two-computers-on-the-same-build). Run `python3 printmax fleet --online` to compare with GitHub main.

You approve each send. The command-line tools never send a print. Monitoring is optional and defaults to observation. You can [allow one pause for a confirmed failure](skills/print-watch/SKILL.md#confirmed-failure-procedure). The assistant never resumes or cancels automatically.

Studio control and camera capture require macOS. Some modelling tools need Blender or uv. [See platform support](docs/INSTALL.md#compatibility).

[Share a print trial](CONTRIBUTING.md) · [Give feedback](CONTRIBUTING.md#give-first-use-feedback) · [MIT licence](LICENSE) · [Photo credits](docs/prints/README.md)

Independent of printer and slicer vendors.
