"""Read-only Bambu profile resolution, owner preferences and executable section audit."""

import hashlib
import json
import os
import re
import zipfile
from pathlib import Path

import printlog

TEMPS = ("nozzle_temperature_initial_layer", "nozzle_temperature")
MACHINE = (
    "machine_start_gcode",
    "machine_end_gcode",
    "layer_change_gcode",
    "machine_pause_gcode",
    "change_filament_gcode",
    "time_lapse_gcode",
)
FILAMENT = ("filament_start_gcode", "filament_end_gcode")


def fingerprint(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def items(v):
    return v if isinstance(v, list) else [v]


def at(v, index=0):
    values = items(v)
    return values[index] if index < len(values) else None


def colour(value):
    s = value.strip().lower()
    return {"#000000": "black", "#ffffff": "white"}.get(s, s)


def code(value):
    return value.replace("\r\n", "\n") if isinstance(value, str) else value


def settings_delta(actual, factory):
    metadata = {
        "name",
        "inherits",
        "from",
        "version",
        "setting_id",
        "filament_settings_id",
        "filament_id",
        "include",
        "updated_time",
        "instantiation",
        "is_custom_defined",
    }
    return sorted(
        k for k in set(actual) | set(factory) if k not in metadata and actual.get(k) != factory.get(k)
    )


def script_diff(actual, factory, required):
    keys = set(required) | {
        k for k in set(actual) | set(factory) if k.endswith("_gcode") and (actual.get(k) or factory.get(k))
    }
    result = {}
    for k in sorted(keys):
        a, b = at(actual.get(k)), at(factory.get(k))
        if b is None and a:
            result[k] = "extra"
        elif not isinstance(a, str) or not isinstance(b, str):
            result[k] = "unassessed"
        else:
            result[k] = "match" if code(a) == code(b) else "changed"
    return result


def bundled_factory():
    exe = Path(os.environ.get("BAMBU_STUDIO_BIN", "/Applications/BambuStudio.app/Contents/MacOS/BambuStudio")).absolute()
    candidates = (exe.parent.parent/"Resources/profiles/BBL", exe.parent/"resources/profiles/BBL",
                  exe.parent.parent/"share/BambuStudio/profiles/BBL")
    return next((folder for folder in candidates if folder.is_dir()), candidates[0])


class Catalog:
    def __init__(self, *, factory_only=False):
        studio = Path(os.getenv("PRINTMAX_STUDIO", "~/Library/Application Support/BambuStudio")).expanduser()
        self.system = Path(os.getenv("PRINTMAX_FACTORY", studio / "system/BBL"))
        if not self.system.is_dir() and not os.getenv("PRINTMAX_FACTORY"):
            self.system = bundled_factory()
        self._factory_index = {}
        self.user = {}
        self.invalid = 0
        if factory_only:
            return
        for kind in ("filament", "machine", "process"):
            for path in sorted((studio / "user").glob("*/" + kind + "/*.json")):
                try:
                    data = json.loads(path.read_text("utf-8-sig"))
                    name = data.get("name") or path.stem
                    self.user.setdefault((kind, name), []).append(data)
                except (OSError, ValueError, AttributeError, TypeError):
                    self.invalid += 1

    def factory_files(self, kind):
        directory = self.system / kind
        if directory not in self._factory_index:
            index = {}
            for path in directory.rglob("*.json"):
                if not path.is_symlink():
                    index.setdefault(path.stem, []).append(path)
            self._factory_index[directory] = index
        return self._factory_index[directory]

    def factory_file(self, kind, name):
        paths = self.factory_files(kind).get(name, [])
        if len(paths) != 1:
            raise ValueError("Missing or ambiguous factory profile")
        return paths[0]

    def resolve(self, kind, name, factory=False, trail=()):
        if (
            not isinstance(name, str)
            or not name
            or Path(name).name != name
            or name in trail
            or len(trail) > 40
        ):
            raise ValueError("Invalid or circular profile reference")
        custom = [] if factory else self.user.get((kind, name), [])
        if len(custom) > 1:
            raise ValueError("Duplicate user preset identity")
        data = (
            custom[0]
            if custom
            else json.loads(self.factory_file(kind, name).read_text("utf-8-sig"))
        )
        chain = []
        effective = {}
        parent = data.get("inherits")
        for ref in ([parent] if parent else []) + items(data.get("include", [])):
            inherited, ancestors = self.resolve(kind, ref, not custom, trail + (name,))
            effective.update(inherited)
            chain.extend(ancestors)
        effective.update(data)
        chain.append((name, bool(custom)))
        return effective, chain

    def profile(self, kind, name):
        actual, chain = self.resolve(kind, name)
        base = name
        while (kind, base) in self.user:
            base = self.user[kind, base][0].get("inherits")
        factory, _ = self.resolve(kind, base, True)
        return actual, factory, [n for n, _ in chain]

    def choose(self, printer, machine, material, shade, slot, confirm=None, *, setup=None):
        key = [printer, machine, material.upper(), colour(shade), slot.upper()]
        pref = Path(printlog.HOME) / "preferences.json"
        rules = json.loads(pref.read_text()) if pref.exists() else []
        rules = [
            r
            for r in rules
            if all(
                r.get(k, v) == v for k, v in zip(("printer", "machine", "material", "colour", "slot"), key)
            )
            and r.get("model", machine.rsplit(" ", 2)[0]) == machine.rsplit(" ", 2)[0]
        ]
        # Spool-specific exceptions must never become automatic via successful-slot history.
        exceptions = [r for r in rules if r.get("manual_only")]
        rules = [r for r in rules if not r.get("manual_only")]
        history = []
        for e in printlog.for_advice(setup=setup):
            if e.get("printer") != printer:
                continue
            if e.get("event") == "nozzle":
                history.clear()
            if e.get("outcome") == "failed" and any(m["key"] == key for m in e.get("mappings", [])):
                history.clear()
            if e.get("outcome") == "ok":
                history.append(e)
        previous = next(
            ((m, e) for e in reversed(history) for m in e.get("mappings", []) if m.get("key") == key), None
        )
        results, rejected = [], []
        pool = list(self.user)
        for known in (confirm, previous[0]["preset"] if previous else None):
            if known and ("filament", known) not in pool:
                pool.append(("filament", known))
        for kind, name in pool:
            if kind != "filament":
                continue
            try:
                data, base, chain = self.profile(kind, name)
                if (
                    machine not in items(data.get("compatible_printers"))
                    or str(at(data.get("filament_type"))).upper() != key[2]
                ):
                    continue
                temps = [int(at(data[k])) for k in TEMPS]
                digest = fingerprint([name, data])
                bound = previous and previous[0]["digest"] == digest
                declared = at(data.get("filament_colour") or data.get("default_filament_colour"))
                match = any(
                    r.get("preset") == name
                    and r.get("temperature") == temps[1]
                    and r.get("first", temps[0]) == temps[0]
                    for r in rules
                )
                if declared and colour(declared) != key[3] and confirm != name and not match and not bound:
                    continue
                reason = (
                    "confirmed"
                    if confirm == name and not rules
                    else "owner"
                    if match
                    else "successful-slot"
                    if bound
                    else "profile-colour"
                    if declared
                    else "name-hint"
                    if re.search(r"(?<!\w)" + re.escape(key[3]) + r"(?!\w)", name.lower())
                    else "unknown-colour"
                )
                if confirm != name and any(r.get("preset") == name for r in exceptions):
                    reason = "manual-only"
                checks = script_diff(data, base, FILAMENT)
                changed = settings_delta(data, base)
                results.append(
                    dict(
                        key=key,
                        preset=name,
                        digest=digest,
                        temperatures=temps,
                        reason=reason,
                        ancestry=chain,
                        scripts=checks,
                        temperature_only=bool(changed) and set(changed) <= set(TEMPS),
                        other_settings=sorted(set(changed) - set(TEMPS)),
                        clean_prints=sum(name in e.get("filaments", []) for e in history),
                    )
                )
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                rejected.append(name)
        preferred = (
            "owner"
            if rules
            else "confirmed"
            if confirm
            else "successful-slot"
            if previous
            else "profile-colour"
        )
        picks = [r for r in results if r["reason"] == preferred and (not confirm or r["preset"] == confirm)]
        selected = picks[0] if len(picks) == 1 else None
        if exceptions and not confirm and not rules:
            selected = None
        return dict(
            owner_preferences=rules,
            manual_exceptions=exceptions,
            selected=selected,
            candidates=results,
            unresolved=rejected,
            unreadable=self.invalid,
            previous_calibration={k: previous[1].get(k) for k in ("leveling", "flow_cal")}
            if previous
            else None,
            status="matched" if selected else "confirm-preset",
        )

    def audit(self, path):
        with zipfile.ZipFile(path) as z:
            settings = json.loads(z.read("Metadata/project_settings.config"))
            events = any("custom_gcode" in n.lower() and b"<layer" in z.read(n) for n in z.namelist())
        ids = items(settings["filament_settings_id"])
        checks, ancestry, temperatures, installed_changes = {}, {}, [], {}
        for kind, names, required in [
            ("machine", [settings["printer_settings_id"]], MACHINE),
            ("filament", ids, FILAMENT),
        ]:
            for i, name in enumerate(names):
                label = kind + str(i)
                try:
                    profile, base, ancestry[label] = self.profile(kind, name)
                except (OSError, ValueError, KeyError, TypeError, AttributeError):
                    checks[label] = "unassessed"
                    continue
                delta = settings_delta(profile, base)
                installed_changes[label] = dict(
                    keys=delta, temperature_only=bool(delta) and set(delta) <= set(TEMPS)
                )
                extra = {
                    k
                    for k, v in settings.items()
                    if k.endswith("_gcode")
                    and any(items(v))
                    and k.startswith("filament_") == (kind == "filament")
                }
                project = {k: at(settings.get(k), i) for k in set(required) | extra}
                for source, record in [("installed", profile), ("project", project)]:
                    for k, status in script_diff(record, base, required).items():
                        checks[f"{label}.{source}.{k}"] = status
                if kind == "filament":
                    temperatures.append(
                        {
                            s: [at(record.get(k), idx) for k in TEMPS]
                            for s, record, idx in [
                                ("factory", base, 0),
                                ("installed", profile, 0),
                                ("project", settings, i),
                            ]
                        }
                    )
        process = settings.get("print_settings_id")
        process_diff = {}
        if process:
            try:
                effective, _, ancestry["process"] = self.profile("process", process)
                for k in (
                    "wall_generator",
                    "initial_layer_line_width",
                    "sparse_infill_pattern",
                    "layer_height",
                    "initial_layer_print_height",
                    "wall_loops",
                    "sparse_infill_density",
                ):
                    if k in effective and k in settings and effective[k] != settings[k]:
                        process_diff[k] = [effective[k], settings[k]]
            except (OSError, ValueError, TypeError, KeyError, AttributeError):
                ancestry["process"] = "unassessed"
        if events:
            checks["custom_layer_events"] = "review"
        ok = bool(ids) and all(v == "match" for v in checks.values())
        return dict(
            status="match" if ok else "review",
            checks=checks,
            temperatures=temperatures,
            ancestry=ancestry,
            installed_changes=installed_changes,
            process_overrides=process_diff,
            explanation=(
                "Installed and embedded script sections match factory templates. Custom settings can still change emitted commands. Review temperatures and the Studio warning."
                if ok
                else "Some executable sections differ or could not be compared. Stop and inspect before acknowledgement."
            ),
        )
