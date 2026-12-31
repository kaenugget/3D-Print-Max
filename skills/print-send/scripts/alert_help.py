"""Offline printer warning guidance. Only explicit link checks contact the manufacturer."""
from html import escape
import re
from typing import TypedDict
from urllib.error import URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener
from http.client import HTTPException

WIKI = "https://wiki.bambulab.com/en/"
GUIDES = {
    "home": ("home", "Bambu Lab Wiki Homepage"),
    "a1": ("a1/maintenance/belt_tension", "A1 Belt Tensioning"),
    "mini": ("a1-mini/maintenance/belt_tension", "A1 mini Belt Tensioning"),
    "rail": ("a1/maintenance/lubricate-y-axis", "Guide on how to lubricate the A1 Y-axis guide rail"),
    "level": ("a1/troubleshooting/homing-leveling-failure", "Homing and leveling failure troubleshooting guide for A1 series"),
    "feed": ("a1-mini/troubleshooting/how-to-check-which-part-is-clogged", "A1 series printer extrusion abnormal troubleshooting"),
    "blob": ("a1-mini/maintenance/hotend_blob", "Hotend Clumping/Blob Cleaning Instructions-A series"),
    "bed": ("a1/troubleshooting/heatbed-not-heat-up", "Troubleshooting guide for A1 heatbed not heating up"),
}


class Help(TypedDict):
    title: str
    steps: list[str]
    guide: str
    url: str
    link_status: str


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args: object, **kwargs: object) -> None:
        return None


def check_link(url: str, title: str) -> str:
    page, _, anchor = url.partition("#")
    if (page, title) not in {(WIKI + path, name) for path, name in GUIDES.values()}:
        return "unverified"
    try:
        request = Request(page, headers={"User-Agent": "3D-Print-Max (+https://github.com/kaenugget/3D-Print-Max)"})
        with build_opener(NoRedirect()).open(request, timeout=6) as response:
            text = response.read(1_000_000).decode("utf-8", "replace")
        if f"<title>{title} | Bambu Lab Wiki</title>" in text and (
            not anchor or f'id="{anchor}"' in text
        ):
            return "page and title matched"
    except (OSError, URLError, HTTPException, ValueError):
        pass
    return "unverified"


def explain(model: str, warning: str, *, online: bool = False) -> Help:
    """Match conservative topic hints, never infer a repair from a code or nickname."""
    name = " ".join(model.casefold().split())
    machine = re.fullmatch(r"(?:bambu lab )?(a1|a1 mini)(?: [0-9.]+ nozzle)?", name)
    a1 = bool(machine and machine[1] == "a1")
    bambu = bool(machine or name.startswith("bambu lab "))
    text = " ".join(warning.casefold().replace("-", " ").split())
    axes = set(re.findall(r"\b([xyz]) axis\b", text))
    topic = "home" if bambu else ""
    anchor = ""
    title = "Identify the alert"
    steps = ["Open the printer alert and note the exact message, code and printer model.",
             "Check the manufacturer's current instructions for that code. If there is no match, contact support."]
    if re.search(r"\b(?:smoke|burning|overheat\w*|fire|sparks?|short circuit)\b", text):
        title = "Possible safety hazard"
        steps = ["Do not start or resume printing. Follow the manufacturer's emergency guidance and seek help."]
    elif a1 and re.search(r"\b(?:heatbed|heated bed|bed)\b.*(?:not heat|fail.*heat|heat.*fail)", text):
        topic, title = "bed", "Bed heating warning"
        steps = ["Keep the job on hold. Record the exact heater alert for support.",
                 "Check the official guide before troubleshooting. Do not bypass the heater warning."]
    elif machine and re.search(r"\b(?:blob|clumping)\b", text):
        topic, title = "blob", "Possible plastic buildup"
        steps = ["Check the nozzle area visually from a safe distance.",
                 "Follow the A-series guide before touching the hotend. If wiring is covered, contact support."]
    elif machine and ("homing" in text or "leveling" in text or "levelling" in text):
        topic, title = "level", "Homing or bed leveling"
        steps = ["Note which motion or leveling step failed.",
                 "With the printer stopped and cool, look for scraps or a misaligned plate. Follow the matching section below."]
    elif bambu and re.search(r"\b(?:ams|ptfe|buffer|filament (?:switch|track)|failed to (?:pull back|retract))\b", text):
        title = "Trace the filament path"
        steps = ["Identify the printer, AMS variant, slot and exact Device code. Note whether loading or retraction failed.",
                 "Look for a crossed spool, tight bend or broken filament. A switch or sensor alert alone cannot prove the tube is stuck.",
                 "Do not force the tube or bypass the sensor. Use the matching model and code in the Bambu Wiki before disconnecting anything. Keep the job held."]
    elif machine and ("clog" in text or "extrusion abnormal" in text):
        topic, title = "feed", "Find where filament stopped"
        steps = ["Note whether the problem started during loading or extrusion.",
                 "Use the guide to distinguish a feed problem from a nozzle blockage before taking anything apart."]
    elif a1 and "lubricat" in text and axes == {"y"}:
        topic, title = "rail", "Y guide rail lubrication"
        steps = ["Identify the guide rail in the picture before applying anything.",
                 "Follow the rail guide. Keep lubricant off the belt."]
    elif machine and (re.search(r"\bbelt\b", text) or "resonance" in text and "low" in text):
        topic = "a1" if a1 else "mini"
        title = "Check belt tension"
        steps = ["Confirm the axis shown in the Device alert and use its section in the guide."]
        if axes == {"y"}:
            title = "Check the Y belt under the moving bed"
            anchor = "#y-axis-belt-tensioning" if a1 else ""
            steps = ["The bed moves along Y. This alert alone cannot confirm a loose belt.",
                     "With the printer idle and cool, clear loose scraps and check the plate is seated.",
                     "Match the Y tensioner to the guide pictures before adjusting anything. Do not remove the tension screws."]
        if a1:
            steps.append("After following the guide, run Vibration Compensation and check Device again.")
    path, guide = GUIDES[topic] if topic else ("", "")
    url = WIKI + path + anchor if path else ""
    status = check_link(url, guide) if online and url else "offline reference" if url else "no matched guide"
    if status == "unverified":
        steps.append("The saved page could not be verified. Search the official wiki with the model and exact error code.")
        url, guide = WIKI + "home", "Bambu Lab Wiki"
    return Help(title=title, steps=steps, guide=guide, url=url, link_status=status)


def section(entries: list[Help]) -> str:
    if not entries:
        return ""
    parts = ["<section><h2>How to check the alert</h2>"]
    for i, entry in enumerate(entries, 1):
        parts.append(f'<b>{i}. {escape(entry["title"])}</b><ol>')
        parts.extend(f"<li>{escape(step)}</li>" for step in entry["steps"])
        parts.append("</ol>")
        if entry["url"]:
            parts.append(f'<p><a target="_blank" rel="noopener noreferrer" href="{escape(entry["url"])}">'
                         f'{escape(entry["guide"])}</a> · {escape(entry["link_status"])}</p>')
    return "".join(parts) + "<p>Keep the print on hold until each alert is resolved and the plate is checked.</p></section>"
