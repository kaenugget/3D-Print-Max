"""Bounded straight access screen on deposited model beads, after plate removal."""

from collections import defaultdict
import math
from typing import Any

TOOL_MM = 2.0  # square probe, a screening policy rather than a particular cutter
MAX_BYTES = 64 * 1024 * 1024
MAX_PROBES = 24000
MAX_WORK = 8000000


class Screen:
    def __init__(self) -> None:
        # Half-mm Y/Z slabs with full-resolution X bitsets.
        self.slabs: dict[int, dict[int, int]] = {}
        self.points: list[tuple[int, float, float, float]] = []
        self.tools: dict[str, set[int]] = defaultdict(set)
        self.samples: list[tuple[float, float]] = []
        self.spent = self.work = self.support_moves = 0
        self.partial = False
        self.fragile: list[dict[str, Any]] = []
        self.last_tool: int | None = None
        self.switches = 0

    def move(self, role: str, tool: int, chords: list[Any]) -> None:
        if self.last_tool is not None and self.last_tool != tool:
            self.switches += 1
        self.last_tool = tool
        self.tools[role].add(tool)
        if role != "model":
            self.support_moves += 1
            if len(self.samples) < 8192:
                a, b = chords[len(chords) // 2]
                self.samples.append(((a[0]+b[0])/2, (a[1]+b[1])/2))
            else:
                self.partial = True

    def layer(self, number: int, z: float, model: dict[int, int], scale: int, origin: int, nozzle: float) -> None:
        if self.partial:
            return
        if not 0 < z < 10000:
            self.partial = True
            return
        slab = self.slabs.setdefault(math.floor(z*2), {})
        for row_index, bits in model.items():
            j = 2*row_index // scale
            old = slab.get(j, 0)
            merged = old | bits
            self.spent += (merged.bit_length() - old.bit_length()) // 7 + (150 if not old else 0)
            if self.spent > MAX_BYTES:
                self.partial = True
                return
            slab[j] = merged
        for x, y in self.samples[::max(1, math.ceil(len(self.samples)/16))]:
            if len(self.points) >= MAX_PROBES:
                self.partial = True
                return
            self.points.append((number, z, x, y))
            # Isolated thin horizontal bead runs close to a grip point are
            # candidates for damage, not a prediction of breaking strength.
            reach = math.ceil(scale * 1.5)
            left = round(scale*x) + origin - reach
            mid = round(scale*y)
            if len(self.fragile) < 4:
                for row in range(mid-reach, mid+reach+1):
                    bits = (model.get(row, 0) >> left) & ((1 << (2*reach+1))-1)
                    if bits and (bits & 1) == 0 and bits.bit_length() <= 2*reach:
                        span = bits.bit_length() - (bits & -bits).bit_length() + 1
                        if span <= math.ceil(2*nozzle*scale)+1:
                            self.fragile.append(dict(layer=number, z_mm=z, xy_mm=[round(x,3), round(y,3)]))
                            break
        self.samples.clear()

    def paths(self, z: float, x: float, y: float, scale: int, origin: int,
              side: float) -> set[str]:
        radius = side / 2
        lo = math.floor((x-radius)*scale) + origin
        hi = math.ceil((x+radius)*scale) + origin
        mask = (1 << (hi-lo+1)) - 1
        mask <<= lo
        low, high = math.floor(2*(y-radius)), math.floor(2*(y+radius))
        clear = {"left", "right", "front", "back", "up", "down"}
        for k, slab in self.slabs.items():
            if not clear:
                break
            near = math.floor(2*(z-radius)) <= k <= math.floor(2*(z+radius))
            vertical = "up" if k > math.floor(z*2) else "down"
            self.work += 1
            if self.work > MAX_WORK:
                self.partial = True
                return set()
            if not near and vertical not in clear:
                continue
            for j in range(low, high+1):
                bits = slab.get(j, 0)
                if bits & mask:
                    clear.discard(vertical)
                    if k == math.floor(z*2):
                        clear.difference_update(("up", "down"))
                if near:
                    if bits >> lo:
                        clear.discard("right")
                    if bits & ((1 << (hi+1))-1):
                        clear.discard("left")
            if near:
                self.work += len(slab)
                for j, bits in slab.items():
                    if bits & mask:
                        if j <= high:
                            clear.discard("front")
                        if j >= low:
                            clear.discard("back")
                    if "front" not in clear and "back" not in clear:
                        break
        return clear

    def report(self, config: dict[str, list[str]], scale: int, origin: int) -> dict[str, Any]:
        blocked = pinch = checked = 0
        examples: dict[str, list[dict[str, Any]]] = {}
        for layer, z, x, y in self.points:
            if self.partial:
                break
            paths = self.paths(z, x, y, scale, origin, TOOL_MM)
            # Compare a larger pull corridor to the narrower tool approach.
            wide = self.paths(z, x, y, scale, origin, TOOL_MM*2) if paths else set()
            if self.partial:
                break
            checked += 1
            if wide:
                continue
            kind = "tight-extraction" if paths else "blocked-access"
            blocked += int(not paths)
            pinch += int(bool(paths))
            items = examples.setdefault(kind, [])
            if len(items) < 4:
                items.append(dict(layer=layer, z_mm=z, xy_mm=[round(x, 3), round(y, 3)],
                                  approaches=sorted(paths)))
        if self.fragile:
            examples["thin-neighbor"] = self.fragile
        materials = config.get("filament_type", [])
        observed = {role: {str(t): materials[t] if 0 <= t < len(materials) else None
                           for t in sorted(tools)} for role, tools in self.tools.items()}
        conflicts = []
        for role, key in (("interface", "support_interface_filament"),
                          ("support", "support_filament")):
            value = config.get(key)
            tools = self.tools.get(role, set())
            if value and value != ["0"] and (tools or (role == "interface" and self.support_moves)):
                if len(value) != 1 or not value[0].isascii() or not value[0].isdigit() or len(value[0]) > 4 or tools != {int(value[0])-1}:
                    conflicts.append(key)
        missing = any(None in row.values() for row in observed.values())
        mixed = len(set().union(*self.tools.values())) > 1
        return dict(samples=checked, blocked=blocked, tight=pinch, tool_mm=TOOL_MM,
                    pull_mm=TOOL_MM*2, examples=examples, tools=observed,
                    conflicts=conflicts, partial=self.partial,
                    tool_changes=self.switches, review=bool(blocked or pinch or mixed or missing or self.fragile),
                    limits="Sampled straight square corridors after bed removal. Other supports, curved exits, grip, adhesion and breakage remain unverified.")
