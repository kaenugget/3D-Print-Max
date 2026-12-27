# Contribute a print trial

One negative result can save someone a plate. Open a [print trial](https://github.com/kaenugget/3D-Print-Max/issues/new?template=print-trial.yml) with the model, nozzle, material, process, changed variable, measured result and sample count. Keep a slicer estimate separate from a physical observation. Remove personal information, camera images, codes, local paths, projects and raw G-code.

For new sample models, submit original geometry you can license under MIT, a reproducible generator, dimensions, expected failure modes and tests. Keep each recipe specific to the hardware and material tested. For code changes run the commands in the [workflow guide](WORKFLOWS.md#using-the-package) and explain any skipped tests. Do not operate a printer as part of automated tests.

To report unsafe automation or accidentally exposed data, contact the maintainer privately before sharing details. Do not post secrets on issues.

## Give first-use feedback

Nothing goes to a server when you run the CLI. To share a small report, explicitly choose a topic and result. Review the output before deciding where to send it.

```sh
python3 printmax feedback --anonymous --topic installation --result blocked
python3 printmax feedback --anonymous --topic artwork --result helped --last-job
python3 printmax feedback --anonymous --topic slicing --result helped --recipe pla-release --outcome pass
```

The first command needs no job history. Adding `--last-job` includes broad warning categories and whether any intervention was logged. The anonymous card contains no paths, notes, file contents, timestamps, spool IDs or printer names. `feedback --last-job` without the anonymous flag gives the more detailed local diagnostic instead.

You can copy a card into [first-use feedback](https://github.com/kaenugget/3D-Print-Max/issues/new?template=first-use.yml). GitHub shows your account publicly. If you want to stay anonymous to the recipient, share the card through a channel that protects your identity. There is no automatic collection or upload.

## Community recipes

`python3 printmax recipes` lists the community trials and their sources. Filter by goal or material, or use `--tested-only` to see recipes with a physical report. A single report describes that setup. It does not establish reliability on another machine. A blank filter result means the library lacks evidence for that request.

For reproducible results use the [physical trial form](https://github.com/kaenugget/3D-Print-Max/issues/new?template=print-trial.yml). Include failures. After review, maintainers can reference a public report in [community.json](skills/print-guide/data/community.json) and reuse a named [preset](skills/print-guide/data/presets.csv). Keep unknown fields null. Only include a cooled test in `evidence`, with its source, outcome, sample count and observation. A category-only card or a successful slice alone cannot qualify a recipe. Run `python3 -m unittest discover -s tests -p test_beta.py` before submitting.

## Refresh the checks fingerprint

After changing skill Python, Swift or Markdown files, run the following from the project root and include the updated fingerprint in your change. The digest normalises CRLF and excludes bundled kits.

```sh
python3 -B -c "import sys; sys.path.insert(0,'skills/print-send/scripts'); import fleet; fleet.PIN.write_text(fleet.digest(fleet.installs.SKILLS)+chr(10),encoding='ascii')"
python3 printmax fleet
```
