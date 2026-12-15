# 3D Print Max

**Catch a bad print before you make 80 of them.**

Give your AI assistant a model, a Bambu Studio project or a print that went wrong. 3D Print Max helps it check what the slicer will actually print, design a small test and work out what needs reprinting.

[Download the latest source](https://github.com/kaenugget/3D-Print-Max/archive/refs/heads/main.zip) · [Try it in a minute](#try-it-in-a-minute) · [Browse 21 model kits](MODELS.md) · [Read the workflow guide](WORKFLOWS.md)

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

Imagine you're making black coasters with white lettering. The preview looks crisp. Then you hold one under a light and the white looks grey. How much more white do you need?

With Python 3.11 or later, run this from the downloaded folder. No printer or AI account required.

```sh
python3 printmax plan "black coasters with white lettering for a wedding" --layer-height 0.12
```

The planner suggests a cheap experiment. Print **two, three and four layers of white** over the same black backing. At 0.12 mm per layer, that's 0.24, 0.36 and 0.48 mm. Pick the thinnest patch that hides the black under the light where the coaster will be used.

[Open the two-colour test in Bambu Studio](examples/workshop/verified-colour/colour.3mf) · [See the measured toolpaths](examples/workshop/verified-colour/report.json)

![Rendered test pieces including a two-colour swatch at upper right, snap catches, threaded parts and a hinge](examples/workshop/workshop.png)

*The render lifts the white layer so you can see the backing. The printable swatch joins them.*

## Use it with your AI assistant

The [eight skills](skills) teach a compatible agent how to work through a print. The local `printmax` commands do the measuring. You can inspect the results yourself.

1. [Download and unzip the repository](https://github.com/kaenugget/3D-Print-Max/archive/refs/heads/main.zip). Keep the whole folder for the examples.
2. For Codex, copy the eight folders inside `skills/` into `~/.agents/skills/` side by side. Start a fresh session in the repository. Other agents can use the same folders if they support `SKILL.md`.
3. Give the agent a real constraint. For example, attach a sliced plate and ask the agent to check the order.

> I need 80 coasters by Friday. The logo must use the white spool in A1. Check the thinnest lettering, tell me how many plates I need and show me one test before we commit to the batch.

Start with [design and materials](skills/print-guide/SKILL.md), [model preparation](skills/print-edit/WORKSHOP.md) or [monitoring a print](skills/print-watch/SKILL.md). The [workflow guide](WORKFLOWS.md) covers commands and dependencies. macOS is the tested platform. Some tools need uv, Blender or Bambu Studio.

## You stay in control

The CLI never sends a print. An agent needs your go-ahead for each send. Monitoring is optional and defaults to observation. You can [opt in to a single pause](skills/print-watch/SKILL.md#confirmed-failure-procedure) for confirmed spaghetti, detachment or a nozzle blob. That requires a supervising agent with computer access. It must verify the active run and alert you if it can't intervene. It never resumes or cancels automatically.

## Help the next person waste less filament

A failed test is useful when someone else can repeat it. [Share a print trial](CONTRIBUTING.md) with your material, nozzle, the setting you changed and what happened after the part cooled. A photo of a perfect first layer can't tell us whether the latch survived its tenth use.

[MIT licensed](LICENSE) · Independent of printer and slicer vendors.
