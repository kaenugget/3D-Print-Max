# 3D Print Max

**Give your AI assistant the 3D printing experience you haven't had to earn yet.**

A friend wanted pink artwork on a coaster. They had magenta filament. The AI designed the artwork in baby pink. Somewhere between the design and the printer, the fill ended up assigned to white.

The printer did exactly what the file asked. The pink artwork came out white.

**How would a first-time maker know to ask which spool prints the design?** That's a question the assistant should be asking for you.

3D Print Max gives your AI assistant eight skills and local tools to check its own work. Keep using your favourite agent and Bambu Studio. Give the agent your design, describe what matters, and ask it to explain the first thing that could go wrong.

[Download the beta](https://github.com/kaenugget/3D-Print-Max/releases/tag/v0.7.0-beta.1) · [Install a skill set](docs/INSTALL.md) · [Browse 21 test kits](MODELS.md) · [Workflow guide](WORKFLOWS.md)

### Start with what you already use

- **Chat only** — [Download the one-file guide](https://github.com/kaenugget/3D-Print-Max/releases/download/v0.7.0-beta.1/3D-Print-Max-for-Chat.md), attach it to your chat and describe the part. [Read it first](skills/print-guide/CHAT.md). No terminal required.
- **Local assistant** — [Install the eight skills](docs/INSTALL.md) for one assistant or several. They share your local printer notebook and include all 21 test kits.
- **An app with MCP** — [Connect eight read-only tools](docs/ASSISTANTS.md#connect-a-local-mcp-client). Pick the slices an assistant can inspect.

## Could you spot both mistakes?

[![Watch the 42-second demo. Two strokes look magenta, but one has white underneath.](docs/media/coaster-demo.png)](https://github.com/kaenugget/3D-Print-Max/releases/download/v0.7.0-beta.1/coaster-demo.mp4)

[Watch the 42-second demo](https://github.com/kaenugget/3D-Print-Max/releases/download/v0.7.0-beta.1/coaster-demo.mp4) · [Read the walkthrough](docs/media/README.md)

## One symptom, three different fixes

> “I can barely see the logo. Can you make it thicker?”

| What the agent finds in the sliced plate | What to do first |
| --- | --- |
| The top of the logo uses the background filament | Correct the assignment and check the physical spool. |
| The intended filament covers the logo, but the layer is thinner than your tested sample | Add solid colour where it matters and slice again. |
| The sampled point has no clear toolpath | Zoom in on the stroke in Preview. Check whether it survived slicing and whether the sample landed on it. |

### See what will actually print

All three strokes below were meant to be magenta. The first two look identical in Preview. Only the left one meets this example's 0.36 mm target. The middle has just 0.28 mm of magenta. The right one is assigned to white.

<details>
<summary>Compare the measured slice before and after the fix</summary>

| First slice | Corrected slice |
| --- | --- |
| ![Colour proof with a thin stroke and a white stroke](examples/agent-check/proof.png) | ![All three corrected strokes meet the target](docs/prints/corrected.png) |

</details>

[Run this example or check your own plate](skills/print-send/PROOF.md). Your agent can find visible regions, compare them against the original design and check which spool Studio will use. Give it the original artwork too. A slice alone can't show a flower that disappeared.

[Try the artwork check](skills/print-guide/PLANNING.md#check-the-agents-work) with your own slice. It measures selected points. Only a cooled sample can show how opaque your filament looks in the intended light.

## The printer said “Finished.” The camera showed spaghetti.

We were printing five texture samples on a Bambu A1. At layer 4 the printhead blocked the camera. By layers 13 and 14, we could see tangled filament. Monitoring stopped while the printer kept going.

The final reading was **81/81 layers**. How many samples could we use? We still had to pick them up and check.

That print changed how we built the watch. It now asks for a check every minute through layer 15 and until adhesion looks stable. If the head blocks the view, adhesion stays unknown. If something looks loose, the agent checks again within seconds, using the moving plate as its reference.

It also changed what we check *before* printing. A brim setting can look right while one small ring has no brim of its own. So we look for separate paths around each ring in the slice. In a two-ring test, the retry produced ten brim loops per ring. We still need to print it to know whether they hold.

## What would ruin your print?

| You ask | What your agent can check |
| --- | --- |
| “The flowers should be magenta. Why did they come out white?” | [Trace points on the artwork](skills/print-send/PREFLIGHT.md#check-top-artwork-against-the-intended-spool) to the filament the slicer chose and compare it with the intended spool. |
| “Can I make this grip rougher without ruining the fit?” | [Compare the saved models](skills/print-model/SKILL.md), flag changes outside the grip and [test the mating parts](skills/print-fit/SKILL.md) in both orientations. |
| “My supports used to peel off cleanly. What changed?” | [Save a working recipe](skills/print-send/PREFLIGHT.md#preserve-an-approved-support-recipe) and compare it with the project, overrides and final slice. |
| “Two pieces came loose. Do I have to restart the whole plate?” | [Check which objects still have layers left](skills/print-recover/SKILL.md), count the good pieces and make a fresh plate for the missing ones. |
| “Can I finish this order tonight with what's left on the spool?” | [Compare complete sets, costs and finish times](skills/print-production/SKILL.md) using sliced plates and remaining filament. |

## Try it in a minute

Unzip the [full release](https://github.com/kaenugget/3D-Print-Max/releases/tag/v0.7.0-beta.1). From the folder containing `printmax`, run the coaster check with Python 3.11 or later. On Windows use `py -3` instead of `python3`.

```sh
python3 printmax demo
```

The demo measures the flawed synthetic slice, explains the two fixes and rechecks the result. It works offline without a printer or an AI account. To make your own before-and-after proof images run `python3 printmax demo --proofs first-check` with [the workshop dependencies](docs/INSTALL.md#first-run).

### Try a physical sample

Imagine you're making black coasters with white lettering. The preview looks crisp. Then you hold one under a light and the white looks grey. How much more white do you need?

```sh
python3 printmax plan "black coasters with white lettering for a wedding" --layer-height 0.12
```

The planner explains why a preview can look right while the backing shows through. Then it suggests a small experiment. Print **two, three and four layers of white** over the same black backing. At 0.12 mm per layer, that's 0.24, 0.36 and 0.48 mm. Pick the thinnest patch that hides the black under the light where the coaster will be used.

[Open the two-colour test in Bambu Studio](examples/workshop/verified-colour/colour.3mf) · [See the measured toolpaths](examples/workshop/verified-colour/report.json)

![Rendered test pieces including a two-colour swatch at upper right, snap catches, threaded parts and a hinge](examples/workshop/workshop.png)

*The render lifts the white layer so you can see the backing. The printable swatch joins them.*

## Catch a mistake before printing 80 copies

Try the same question we gave Codex and Claude. Both stopped this sample order. One stroke has just 0.28 mm of magenta, another uses white and the third has no path at the supplied point.

```sh
python3 printmax plan "80 magenta logo coasters" --slice examples/agent-check/artwork.gcode.txt \
  --artwork 5 2 0.48 2 0.36 --artwork 5 6 0.48 2 0.36 --artwork 5 9 0.48 2 0.36
```

Expect exit code 2. This is synthetic data for the checker only. Never print it. The [same exercise](tests/test_agent_copies.py) also runs offline against five copied skill layouts. [Compare how two local models handled twelve printing decisions](docs/BENCHMARK.md). Both missed the wrong spool in the text exercise. Use the toolpath check for your actual plate.

For your own project, [save a measured magnet or choose shorter replies](skills/print-guide/PLANNING.md#remember-a-measurement). If Studio reverts a setting, your agent can [correct a copy and slice it again](skills/print-send/PREFLIGHT.md#correct-a-copy).

## Use it with your AI assistant

The [eight skills](skills) are plain Markdown instructions for agents that support `SKILL.md`. No particular AI model is required. The local `printmax` commands do the measuring. You can inspect the results yourself.

With [uv](https://docs.astral.sh/uv/getting-started/installation/) installed, this command previews where the skills would go. Remove `--dry-run` to install for detected clients. Replace `auto` with names like `codex claude` to choose.

```sh
uvx --from https://github.com/kaenugget/3D-Print-Max/releases/download/v0.7.0-beta.1/three_d_print_max-0.7.0b1-py3-none-any.whl printmax install auto --dry-run
```

Already downloaded the full ZIP? Run `python3 printmax install codex` instead. [Check client paths, updates and removal](docs/INSTALL.md). Start a fresh assistant session and ask it to run the coaster demo. Then give it your own design, a sliced plate and a real constraint.

> I need 80 coasters by Friday. The logo must use the white spool in A1. Check the thinnest lettering, tell me how many plates I need and show me one test before we commit to the batch.

Run `./printmax doctor` to see which tools are available. [Compare six print orientations, choose a spool, cut out a fit test or investigate a failed layer](skills/print-edit/DESIGN_CHECKS.md) before spending a full plate.

Start with [design and materials](skills/print-guide/SKILL.md), [model preparation](skills/print-edit/WORKSHOP.md) or [monitoring a print](skills/print-watch/SKILL.md). The [workflow guide](WORKFLOWS.md) covers commands and dependencies. Use macOS for Studio control and window capture. See [Windows and Linux coverage](docs/INSTALL.md#compatibility) for offline tools. Some tools need uv, Blender or Bambu Studio.

## You stay in control

The CLI never sends a print. An agent needs your go-ahead for each send. Monitoring is optional and defaults to observation. You can [opt in to a single pause](skills/print-watch/SKILL.md#confirmed-failure-procedure) for confirmed spaghetti, detachment or a nozzle blob. That requires a supervising agent with computer access. It must verify the active run and alert you if it can't intervene. It never resumes or cancels automatically.

## Make the next print easier

If a white logo worked on black PLA, keep the measurement with the spool, orientation and slice. Next time, [compare your own trials](skills/print-send/LEARNING.md) before picking a thickness. A new roll or a different backing is a reason to test again. Your notebook stays on your machine. [Check what another local assistant can recall](docs/ASSISTANTS.md#switch-assistants) or [update the skills](docs/INSTALL.md#update-your-copies) without replacing your records.

## Learn from other prints

[Compare real prints before and after calibration and ironing](docs/prints/README.md). The researchers who made those parts photographed the surface changes. Our coaster walkthrough uses synthetic data.

Try `python3 printmax recipes --goal supports` to compare reported setups. Use `--tested-only` to require a physical observation. Keep your own successful settings alongside the spool and process.

## Help the next person waste less filament

[Share first-use feedback](CONTRIBUTING.md#give-first-use-feedback) with an optional anonymous card. The CLI sends nothing. Posting on GitHub reveals your profile.

A failed test is useful when someone else can repeat it. [Share a print trial](CONTRIBUTING.md) with your material, nozzle, the setting you changed and what happened after the part cooled. A photo of a perfect first layer can't tell us whether the latch survived its tenth use.

[MIT licensed code](LICENSE) · [Research photos and credits](docs/prints/README.md) · Independent of printer and slicer vendors.
