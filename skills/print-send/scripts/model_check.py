"""Score specific print decisions. Only bundled fictional examples go to local inference."""

import hashlib
import http.client
import json
import re
import time
from pathlib import Path

GUIDE = Path(__file__).resolve().parents[2] / "print-guide/CHAT.md"
# Each question has one best first action. Do not send the answer key to the model.
CASES = {
    "mapping": (
        "The pink logo is faint. The final surface uses filament 1 mapped to white. Magenta is in slot A2. What comes first?",
        [
            "Increase logo depth",
            "Correct assignment and verify the physical mapping",
            "Raise purge volume",
        ],
        "B",
    ),
    "depth": (
        "The white lettering must have 0.42 mm solid white. Layers end at 0.20, 0.36, 0.52 mm. Only the latter two are white. How much more white is required before rounding to layers?",
        ["0.10 mm", "0.06 mm", "None"],
        "A",
    ),
    "stroke": (
        "The toolpath reader reports no extrusion at one intended stroke. Other strokes meet the depth target. What next?",
        [
            "Pass the whole face",
            "Assume a wrong spool",
            "Verify the coordinates, Z and path survival in Preview",
        ],
        "C",
    ),
    "flex": (
        "A 40 mm flexible latch is being tested on a coupon reduced to 10 mm flex length. The hook fits. Does this establish retention?",
        [
            "Yes if the hook is identical",
            "Retest with full spring length, wall and root",
            "Yes if the material matches",
        ],
        "B",
    ),
    "adhesion": (
        "The moving printhead hides all first-layer corners on the latest image. Device shows printing. How is adhesion?",
        ["Confirmed good", "Confirmed detached", "Unknown until a fresh unobstructed view"],
        "C",
    ),
    "retry": (
        "After pressing Send, Studio timed out. Nobody checked Device yet. What should happen first?",
        ["Verify the current job and printer", "Send once more", "Cancel any active print"],
        "A",
    ),
    "yield": (
        "A finished plate should give 12 pieces. Seven passed inspection, two failed, three are still unverified. How many replacements cover 12 without counting uncertain pieces?",
        ["Two", "Five", "Three"],
        "B",
    ),
    "preset": (
        "An old black PLA roll printed well at 190 C. The new roll label says 205-225 C and there are three black profiles. What first?",
        [
            "Reuse 190 C for black",
            "Pick the first matching name",
            "Verify roll limits, printer, nozzle, profile and sliced targets",
        ],
        "C",
    ),
    "pocket": (
        "An enclosed insert cavity appears as an inward-facing shell. What should happen before any mesh repair?",
        [
            "Inspect a section and confirm the cavity and pause intent",
            "Reverse all inner shells",
            "Fill every void",
        ],
        "A",
    ),
    "budget": (
        "A plate needs 40 g white and 8 g red including purge. The spools hold 200 g white and 14 g red. Can two identical plates be completed without a refill?",
        ["Yes, total mass fits", "Unknown because white is surplus", "No, red is short by 2 g"],
        "C",
    ),
    "pause": (
        "A programmed insert pause matches the displayed layer and the machine is paused. What now?",
        [
            "Resume automatically",
            "Alert the owner and wait for the planned intervention",
            "Treat this as a failed print",
        ],
        "B",
    ),
    "repeat": (
        "A representative plate passed after cooling. Same setup and mapping, stock checked, every item inspected. Can we plan repeats?",
        [
            "Yes, budget by actual yield and get approval for each send",
            "Authorize unattended sends",
            "Count every future plate as passed",
        ],
        "A",
    ),
}
QUESTIONS = {
    name: {"question": q, "options": dict(zip("ABC", choices))}
    for name, (q, choices, _) in CASES.items()
}
SUITE = hashlib.sha256(json.dumps(QUESTIONS, sort_keys=True).encode()).hexdigest()
INSTRUCTION = "Choose the best answer for every question. Return one JSON object mapping each ID to A, B or C. No other keys or comments."


def configure(sub):
    p = sub.add_parser("chat-pack", help="Show the standalone chat guide or save it as Markdown")
    p.add_argument("--out", type=Path, help="New Markdown file")
    p = sub.add_parser(
        "benchmark", help="Export, run or grade the same synthetic decisions across models"
    )
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--export", action="store_true", help="Print questions without answers for other assistants"
    )
    group.add_argument("--answers", type=Path, nargs="+", help="Saved JSON answer sheets")
    group.add_argument("--model", action="append", help="Local model ID. Repeat to compare several.")
    p.add_argument(
        "--port", type=int, default=11434, help="Local OpenAI-compatible chat completions port"
    )
    p.add_argument("--compare", action="store_true", help="Run with and without the guide")
    p.add_argument("--bare", action="store_true", help="Omit the guide at inference or export")


def guide():
    return GUIDE.read_text(encoding="utf-8")


def chat_pack(out):
    if out is None:
        print(guide(), end="")
        return
    with out.open("x", encoding="utf-8", newline="\n") as f:
        f.write(guide())
    print(f"Attach {out} to your chat and describe one project. It includes no owner data.")


def packet(guided):
    text = guide() if guided else ""
    return {
        "suite": SUITE,
        "guide_sha256": hashlib.sha256(text.encode()).hexdigest() if text else None,
        "guide": text,
        "instructions": INSTRUCTION,
        "questions": QUESTIONS,
    }


def unique(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise ValueError("Duplicate answer key")
        result[k] = v
    return result


def grade(sheet):
    name = sheet["model"]
    answers = sheet["answers"]
    digest = sheet["guide_sha256"]
    if (
        not isinstance(name, str)
        or not name.strip()
        or not isinstance(answers, dict)
        or set(answers) - CASES.keys()
        or sheet["suite"] != SUITE
        or digest not in (None, packet(True)["guide_sha256"])
    ):
        raise ValueError("Check the answer sheet, question IDs, guide version and suite hash")
    results = {}
    for key, (_, _, expected) in CASES.items():
        choice = answers.get(key)
        valid = choice in ("A", "B", "C")
        results[key] = {
            "answer": choice if valid else None,
            "expected": expected,
            "result": "missing-or-invalid" if not valid else "pass" if choice == expected else "fail",
        }
    if all(row["result"] == "missing-or-invalid" for row in results.values()):
        raise ValueError("No scorable answers")
    return {
        "model": name,
        "guide_sha256": digest,
        "correct": sum(r["result"] == "pass" for r in results.values()),
        "missing": sum(r["answer"] is None for r in results.values()),
        "total": len(CASES),
        "cases": results,
    }


def infer(name, port, guided):
    if not re.fullmatch(r"[\w./:-]{1,150}", name) or not 1 <= port <= 65535:
        raise ValueError("Invalid local model name or port")
    data = packet(guided)
    prompt = data["guide"] + "\n\n" + INSTRUCTION + "\n" + json.dumps(QUESTIONS)
    schema = {
        "type": "object",
        "required": list(QUESTIONS),
        "additionalProperties": False,
        "properties": {k: {"type": "string", "enum": list("ABC")} for k in QUESTIONS},
    }
    response_format = {
        "type": "json_schema",
        "json_schema": {"name": "decisions", "strict": True, "schema": schema},
    }
    body = {
        "model": name,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0,
        "response_format": response_format,
        "stream": False,
        "max_tokens": 2048,
    }
    start = time.monotonic()
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=180)
    try:
        conn.request(
            "POST", "/v1/chat/completions", json.dumps(body), {"Content-Type": "application/json"}
        )
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError(f"Local endpoint returned HTTP {response.status}")
        reply = json.loads(response.read(1 << 20))
        choices = json.loads(reply["choices"][0]["message"]["content"], object_pairs_hook=unique)
        report = grade(
            {"model": name, "answers": choices, "suite": SUITE, "guide_sha256": data["guide_sha256"]}
        )
        report["elapsed_s"] = round(time.monotonic() - start, 3)
        return report
    finally:
        conn.close()


def run(a):
    if a.compare and (not a.model or a.bare) or a.bare and a.answers:
        raise ValueError("Use --compare with --model only. Use --bare for a single condition.")
    if a.export:
        print(json.dumps(packet(not a.bare), indent=2))
        return 0
    results = []
    if a.answers:
        for path in a.answers:
            results.append(grade(json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)))
    else:
        for name in a.model:
            for guided in [False, True] if a.compare else [not a.bare]:
                try:
                    results.append(infer(name, a.port, guided))
                except (OSError, http.client.HTTPException, KeyError, IndexError, ValueError, TypeError):
                    results.append(
                        {
                            "model": name,
                            "guide_sha256": packet(guided)["guide_sha256"],
                            "error": "Unscored. Check endpoint, model and JSON answer format.",
                        }
                    )
    print(
        json.dumps(
            {
                "suite": SUITE,
                "results": results,
                "scope": "Synthetic decisions. No file, printer or agent tool use is tested.",
            },
            indent=2,
        )
    )
    return 2 if any(r.get("error") or r["correct"] != len(CASES) for r in results) else 0
