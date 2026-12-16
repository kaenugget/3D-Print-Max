# Can an assistant spot a bad print decision?

Both small local models missed the wrong spool even after reading the guide. Use the guide to ask better questions. Verify the result with the [sliced artwork check](../skills/print-send/PROOF.md) and the physical spools before committing a plate.

## Run the twelve questions

Use a local [Ollama instance with structured outputs](https://docs.ollama.com/capabilities/structured-outputs) or a compatible chat completions endpoint. Use model IDs already available to your server.

```sh
python3 printmax benchmark --model qwen2.5:3b --model qwen3:0.6b --compare > results.json
```

The runner sends bundled fictional questions to `127.0.0.1:11434/v1/chat/completions`. Change the port with `--port`. It sends no owner records, projects or credentials. Choose local models and check how your endpoint handles requests. Each condition uses one new request with all twelve questions, temperature zero and a constrained JSON answer format. The answer key stays out of the prompt.

The default includes the guide. Use `--bare` for the questions alone or `--compare` to run both conditions. Exit 0 means every answer was correct. Exit 2 means a missed decision, incomplete sheet or unscored model. Read the JSON before interpreting the result. An unavailable endpoint or an unusable response produces an error entry with no score.

## Compare a chat app manually

1. Run `python3 printmax benchmark --export > packet.json`. Use `--bare` to omit the guide.
2. Give each fresh chat the same packet. Ask it to follow the instructions in the packet and return the answer object. Keep tools off for this comparison.
3. Save one file per model using the structure below. Copy the two hash fields from the packet. Use JSON `null` for the bare guide hash. Replace the empty object with the returned answer object. Include each question ID once.
4. Run `python3 printmax benchmark --answers first.json second.json`.

```json
{
  "model": "model and version",
  "suite": "copy suite from packet",
  "guide_sha256": "copy guide_sha256 from packet",
  "answers": {}
}
```

A missing or invalid letter counts as a miss. An empty sheet, unknown IDs, duplicate keys or a mismatched packet prevent grading. A hash identifies the materials you report using. It cannot prove what another client saw.

## Local pilot on 17 December 2026

| Local model | Questions alone | With the shipped chat guide | With the extra checklist |
| --- | ---: | ---: | ---: |
| Qwen 2.5 3B | 8/12 | 9/12 | 9/12 |
| Qwen 3 0.6B | 6/12 | 8/12 | 6/12 |

[Per-question results](benchmark/guide.json) · [Second run](benchmark/longer.json) · [Extra checklist tested](benchmark/checklist.md)

Both guided models missed spool mapping and per-spool stock. The longer guide left these misses in place, so the shorter guide ships. An earlier attempt asked for unconstrained JSON. Neither model gave scorable choices. The current runner requires a schema and flags unusable responses.

These are two models on one machine using Ollama 0.31.1, local model IDs `357c53fb659c` and `7df6b6e09427`, and an 8,192-token context setting. Each guided condition ran once. Both bare runs gave the same totals. We used these questions during development. They measure a narrow set of text decisions. They cannot establish model rankings, skill discovery, actual tool use or print success.
