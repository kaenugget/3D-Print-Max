"""Read curated trials and construct opt-in, identifier-free feedback locally."""

import csv
import json

import settings
import workbench

TOPICS = (
    "installation",
    "artwork",
    "filament",
    "fit",
    "orientation",
    "slicing",
    "monitoring",
    "recovery",
    "production",
    "other",
)
RESULTS = ("helped", "missed", "false-alarm", "blocked", "unclear")
OUTCOMES = ("pass", "mixed", "failed")
BUCKETS = {
    "artwork": ("artwork-", "design-", "thin-colour", "foreground-", "wrong-or-missing-artwork"),
    "slicing": ("slice-", "changed-export", "incomplete-comparison", "script-review"),
    "filament": ("preset", "deposition-", "unmapped-tools", "source-unverified"),
    "fit": ("fit-", "pocket-", "simplified-fit"),
}


def configure(sub):
    p = sub.add_parser("recipes", help="Compare reported recipes and evidence before a trial")
    p.add_argument("--material", choices=("pla", "petg", "tpu"), type=str.lower)
    p.add_argument("--goal", choices=tuple(settings.GOALS))
    p.add_argument("--tested-only", action="store_true", help="Require a reported physical outcome")
    p = sub.add_parser("feedback", help="Review the last job or prepare a local, anonymous feedback card")
    p.add_argument("--last-job", action="store_true")
    p.add_argument("--anonymous", action="store_true", help="Produce a small, category-only report")
    p.add_argument("--topic", choices=TOPICS)
    p.add_argument("--result", choices=RESULTS)
    p.add_argument("--recipe", help="Published recipe ID, for a cooled trial")
    p.add_argument("--outcome", choices=OUTCOMES, help="Physical result of a recipe trial")


def recipes(material=None, goal=None, tested=False):
    data = settings.GUIDE / "data"
    with (data / "presets.csv").open(encoding="utf-8", newline="") as f:
        presets = {p["preset"]: p for p in csv.DictReader(f)}
    seen = set()
    output = []
    for row in json.loads((data / "community.json").read_text(encoding="utf-8")):
        if row["id"] in seen or row["goal"] not in settings.GOALS or row["sample"] not in workbench.MODELS:
            raise ValueError("Invalid community recipe index")
        seen.add(row["id"])
        evidence = row["evidence"]
        for observation in evidence:
            count = observation["count"]
            if (
                observation["outcome"] not in OUTCOMES
                or not observation["source"]
                or not observation["observation"]
                or count is not None
                and (type(count) is not int or count < 1)
            ):
                raise ValueError("Missing trial evidence")
        if (
            material
            and row["material"] != material
            or goal
            and row["goal"] != goal
            or tested
            and not evidence
        ):
            continue
        entry = presets[row["preset"]]
        output.append(
            dict(
                **row,
                values=entry["settings"],
                scope=entry["apply_to"],
                provenance=entry["source"],
                cautions=entry["notes"],
                status="physical-report" if evidence else "unverified",
            )
        )
    return output


def card(a, history):
    if not (a.topic and a.result):
        raise ValueError("For an anonymous card supply --topic and --result")
    report = {"schema": 1, "topic": a.topic, "result": a.result}
    if a.recipe or a.outcome:
        if not a.outcome or a.recipe not in {r["id"] for r in recipes()}:
            raise ValueError("Use a published recipe ID and the cooled trial outcome together")
        report.update(recipe=a.recipe, outcome=a.outcome)
    if a.last_job:
        if not history:
            raise ValueError("No preflight recorded yet")
        job = history[-1]
        issues = job.get("issues", [])
        # Emit constants only. Even a locally edited job cannot inject identifiers into a report.
        report["checks"] = sorted(
            {
                label
                for label, prefixes in BUCKETS.items()
                if any(str(code).startswith(prefixes) for code in issues)
            }
        )
        report["manual_intervention"] = bool(job.get("events"))
    return report
