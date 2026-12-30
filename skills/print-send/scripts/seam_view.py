"""Outer-wall start locations and band risks from sliced G-code, with an offline 3D view.

Positions and speeds are commanded values. The screen predicts likely marks, not a surface finish.
"""

import hashlib
import json
import math
import zipfile
from collections import Counter
from contextlib import ExitStack

from slices import PARAM, segments

SIDES = ("front", "back", "left", "right")
KEEP = ("seam_position", "seam_slope_type", "wall_sequence", "outer_wall_speed", "printer_settings_id")
WALLS = ("Outer wall", "Overhang wall")
IGNORE = ("Custom", "Prime tower", "Purge")
VIEW_POINTS = 100_000
MAX_CHANGES = 5000


def simplify(points, tolerance=0.05):
    """Douglas-Peucker without recursion. Only the drawing uses the result."""
    if len(points) < 3:
        return points
    keep, stack = {0, len(points) - 1}, [(0, len(points) - 1)]
    while stack:
        i, j = stack.pop()
        far, at = tolerance, None
        for k in range(i + 1, j):
            d = to_segment(points[k], points[i], points[j])
            if d > far:
                far, at = d, k
        if at is not None:
            keep.add(at)
            stack += [(i, at), (at, j)]
    return [points[i] for i in sorted(keep)]


def to_segment(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    square = dx * dx + dy * dy
    t = max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / square)) if square else 0
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def closes(points, length):
    """The second half returns to the start. Allows a seam gap or a scarf overlap."""
    travelled = 0
    for a, b in zip(points, points[1:]):
        travelled += math.dist(a, b)
        if travelled > max(length / 2, 1.5) and to_segment(points[0], a, b) <= 0.6:
            return True
    return False


def inside(p, polygon):
    hit = False
    for (x1, y1), (x2, y2) in zip(polygon, polygon[1:] + polygon[:1]):
        if (y1 > p[1]) != (y2 > p[1]) and p[0] < x1 + (p[1] - y1) * (x2 - x1) / (y2 - y1):
            hit = not hit
    return hit


def bounds(points):
    xs, ys = zip(*points)
    return min(xs), min(ys), max(xs), max(ys)


class Walls:
    """Collect continuous wall extrusion. Travel, retraction or another feature ends a run."""

    def __init__(self):
        self.run = None
        self.runs = []
        self.ambiguous = 0

    def add(self, feature, chords, start_z, z, layer, obj, speed):
        run = self.run
        if run and (run["object"] != obj or math.dist(run["end"], chords[0][0]) > 0.002):
            self.finish()
            run = None
        if run is None:
            run = self.run = dict(start=[*chords[0][0], start_z], layer=layer, object=obj, speed=speed,
                                  last=speed, outer=False, pieces=[], changes=[], by_layer={})
        if run["last"] and speed and run["last"] != speed:
            low, high = sorted((run["last"], speed))
            if high - low >= 15 and high >= low * 1.25:
                run["changes"].append(dict(at=[*chords[0][0], start_z], layer=layer, object=obj,
                                           from_mm_s=round(run["last"], 1), to_mm_s=round(speed, 1)))
        run["last"] = speed or run["last"]
        run["outer"] |= feature == "Outer wall"
        if not run["pieces"] or run["pieces"][-1][0] != layer:
            run["pieces"].append((layer, z, [chords[0][0]]))
        run["pieces"][-1][2].extend(b for _, b in chords)
        run["end"] = chords[-1][1]
        length = sum(math.dist(a, b) for a, b in chords)
        row = run["by_layer"].setdefault(layer, [0, 0])
        row[0] += length
        row[1] += length / speed if speed else 0

    def finish(self):
        run, self.run = self.run, None
        if not run:
            return
        if not run["outer"]:
            self.ambiguous += 1
            return
        run["length"] = sum(r[0] for r in run["by_layer"].values())
        run["closed"] = len(run["pieces"]) == 1 and closes(run["pieces"][0][2], run["length"])
        run["pieces"] = [(n, z, simplify(p[i:i + 2001])) for n, z, p in run["pieces"]
                         for i in range(0, max(1, len(p) - 1), 2000)]
        self.runs.append(run)


def scan(path, plate):
    walls, errors, config = Walls(), set(), {}
    digest = hashlib.sha256()
    times, layer_z, bridges = Counter(), {}, set()
    x = y = z = width = speed = None
    e, absolute, relative_e = 0, True, None
    layer, feature, obj = 0, "", None
    with ExitStack() as stack:
        if zipfile.is_zipfile(path):
            archive = stack.enter_context(zipfile.ZipFile(path))
            name = f"Metadata/plate_{plate}.gcode"
            if archive.namelist().count(name) != 1:
                raise ValueError(f"Plate {plate} is missing, ambiguous or not sliced")
            source = stack.enter_context(archive.open(name))
        else:
            if plate != 1:
                raise ValueError("Plate selection requires a sliced archive")
            source = stack.enter_context(open(path, "rb"))
        for raw in source:
            digest.update(raw)
            line = raw.decode("utf-8", "replace").strip()
            if line.startswith(";"):
                text = line[1:].strip()
                if text == "CHANGE_LAYER":
                    layer += 1
                    obj = None
                elif text.startswith("Z_HEIGHT:"):
                    layer_z[layer] = float(text.split(":")[1])
                elif text.startswith("FEATURE:"):
                    feature = text.split(":", 1)[1].strip()
                elif text.startswith("OBJECT_ID:"):
                    obj = text.split(":", 1)[1].strip()
                elif text.startswith("LINE_WIDTH:"):
                    width = float(text.split(":")[1])
                elif " = " in text:
                    key, value = text.split(" = ", 1)
                    if key in KEEP:
                        config[key] = value
                continue
            command = line.split(";", 1)[0].strip().upper()
            if not command:
                continue
            op = command.split()[0]
            if op in ("M82", "M83"):
                relative_e = op == "M83"
            elif op in ("G90", "G91"):
                absolute = op == "G90"
            elif op in ("G28", "G92"):
                args = dict(PARAM.findall(command[len(op):]))
                if op == "G92" and "E" in args:
                    e = float(args["E"])
                if op == "G28" or "X" in args or "Y" in args:
                    x = y = None
                    walls.finish()
                if op == "G28" or "Z" in args:
                    z = None
            elif op in ("G0", "G1", "G2", "G3"):
                args = {k: float(v) for k, v in PARAM.findall(command[len(op):])}
                if "F" in args:
                    speed = args["F"] / 60
                previous, start_z = (x, y), z

                def moved(axis, old):
                    if axis not in args:
                        return old
                    if absolute:
                        return args[axis]
                    return None if old is None else old + args[axis]

                x, y, z = moved("X", x), moved("Y", y), moved("Z", z)
                delta = (args["E"] if relative_e else args["E"] - e) if "E" in args else 0
                e += delta
                planar = "X" in args or "Y" in args or op in ("G2", "G3")
                if not planar and "Z" not in args and delta >= 0:
                    continue  # feed-rate change or prime in place
                if not layer or not planar or None in (*previous, x, y):
                    if layer and feature in WALLS and planar and delta > 0:
                        errors.add("unknown-wall-position")
                    walls.finish()
                    continue
                if delta <= 0 or feature not in WALLS:
                    walls.finish()
                    if feature not in IGNORE and speed:
                        times[layer] += math.dist(previous, (x, y)) / speed
                    if delta > 0 and "bridge" in feature.lower():
                        bridges.add(layer)
                    continue
                if relative_e is None:
                    errors.add("unknown-extrusion-mode")
                height = z if z is not None else layer_z.get(layer)
                chords = segments(previous, (x, y), op, args, width or 0.4)
                if height is None or not chords:
                    errors.add("unsupported-wall-move")
                    walls.finish()
                    continue
                if speed:
                    times[layer] += sum(math.dist(*c) for c in chords) / speed
                else:
                    errors.add("unknown-wall-speed")
                walls.add(feature, chords, start_z if start_z is not None else height, height, layer, obj, speed)
            elif layer and op in ("G5", "G5.1", "G18", "G19", "G20", "G90.1"):
                errors.add("unsupported-motion")
    walls.finish()
    if not walls.runs:
        errors.add("no-outer-walls")
    return walls, errors, config, digest.hexdigest(), times, layer_z, bridges


def place(runs):
    """Side is the nearest edge of the object's outer-wall box on that layer. Holes stay flagged."""
    layers = {}
    for run in runs:
        points = [p for n, _, ps in run["pieces"] if n == run["layer"] for p in ps]
        run["box"] = bounds(points)
        run["polygon"] = points if run["closed"] else None
        layers.setdefault((run["object"], run["layer"]), []).append(run)
    for group in layers.values():
        box = [f(r["box"][i] for r in group) for i, f in enumerate((min, min, max, max))]
        for run in group:
            px, py, _ = run["start"]
            gaps = dict(front=py - box[1], back=box[3] - py, left=px - box[0], right=box[2] - px)
            run["side"] = min(SIDES, key=gaps.get)
            run["corner"] = sorted(gaps.values())[1] <= 1
            depth = sum(
                inside((px, py), r["polygon"]) for r in group
                if r is not run and r["polygon"]
                and r["box"][0] < px < r["box"][2] and r["box"][1] < py < r["box"][3]
            )
            run["hole"] = run["closed"] and depth % 2 == 1


def changed(a, b):
    return abs(b - a) / max(a, b) if a and b else 0


def find_bands(runs, times, layer_z, bridges):
    objects = {}
    for run in runs:
        for n, (length, seconds) in run["by_layer"].items():
            row = objects.setdefault(run["object"], {}).setdefault(n, dict(loops=0, mm=0, s=0))
            row["mm"] += length
            row["s"] += seconds
            row["loops"] += run["closed"]
    found = []
    for obj, rows in objects.items():
        events = []
        numbers = sorted(rows)
        for a, b in zip(numbers, numbers[1:]):
            # First-layer speed always differs. A gap in layers is not one transition.
            if a == 1 or b != a + 1 or b not in layer_z:
                continue
            old, new = rows[a], rows[b]
            if old["loops"] == new["loops"] and changed(old["mm"], new["mm"]) < 0.2:
                continue
            v1, v2 = (r["mm"] / r["s"] if r["s"] else 0 for r in (old, new))
            speed, seconds = changed(v1, v2), changed(times[a], times[b])
            if speed < 0.2 and seconds < 0.25:
                continue
            events.append(dict(
                object=obj, layer=b, z=layer_z[b], z_from=layer_z[b], z_to=layer_z[b], loops=[old["loops"], new["loops"]],
                wall_mm=[round(old["mm"], 1), round(new["mm"], 1)],
                wall_speed_mm_s=[round(v1, 1), round(v2, 1)],
                commanded_layer_s=[round(times[a], 1), round(times[b], 1)],
                bridge=b in bridges, score=round(max(speed, seconds), 3)))
        merged = []
        for event in events:
            last = merged[-1] if merged else None
            if last and event["z"] - last["z_to"] <= 1:
                span = dict(z_from=last["z_from"], z_to=event["z"])
                merged[-1] = dict(max(last, event, key=lambda r: r["score"]), **span)
            else:
                merged.append(event)
        found += merged
    return sorted(found, key=lambda r: r["z"])


def describe(band):
    a, b = band["loops"]
    shape = f"outer-wall loops change {a} to {b}" if a != b else "outer-wall length changes {} to {} mm".format(*band["wall_mm"])
    name = f"Object {band['object']}: " if band["object"] is not None else ""
    return (
        f"{name}likely horizontal band near Z {band['z']:g} mm (layer {band['layer']}). An opening or step: {shape}, "
        "average wall speed {:g} to {:g} mm/s, ".format(*band["wall_speed_mm_s"])
        + "commanded layer time {:g} to {:g} s".format(*band["commanded_layer_s"])
        + (", with bridging on this layer." if band["bridge"] else ".")
    )


def drawing(runs, layer_z, bands):
    """Thin whole layers to a point budget. Starts are never thinned."""
    totals = Counter()
    for run in runs:
        for n, _, points in run["pieces"]:
            totals[n] += len(points)
    marked = {n for n, z in layer_z.items() if any(b["z_from"] - 1e-6 <= z <= b["z_to"] + 1e-6 for b in bands)}
    step = max(1, math.ceil(sum(totals.values()) / VIEW_POINTS))
    numbers = sorted(totals)
    chosen = set(numbers[::step]) | set(numbers[-1:]) | (marked if len(marked) * 4 < len(numbers) else set())
    result, below, last = [], {}, {}
    for run in sorted(runs, key=lambda r: r["layer"]):
        obj = run["object"]
        for n, z, points in run["pieces"]:
            if n not in chosen:
                continue
            z = layer_z.get(n, z)
            if last.get(obj, 0) != z:
                below[obj], last[obj] = last.get(obj, 0), z
            result.append(dict(z=round(z, 3), base=round(below.get(obj, 0), 3), object=obj,
                               points=[round(c, 2) for p in points for c in p]))
    return result, step


def analyze(path, plate):
    walls, errors, config, digest, times, layer_z, bridges = scan(path, plate)
    runs = walls.runs
    place(runs)
    bands = find_bands(runs, times, layer_z, bridges)
    changes = [c for run in runs for c in run["changes"]]
    total = len(changes)
    changes.sort(key=lambda c: -abs(c["to_mm_s"] - c["from_mm_s"]))
    for c in changes[:MAX_CHANGES]:
        c["at"] = [round(v, 3) for v in c["at"]]
    counts = Counter(r["side"] for r in runs)
    view, step = drawing(runs, layer_z, bands)
    return dict(
        starts=[[round(v, 3) for v in r["start"]] for r in runs],
        sides={s: counts[s] for s in SIDES},
        risks=[describe(b) for b in bands],
        errors=sorted(errors),
        start_details=[dict(layer=r["layer"], object=r["object"], side=r["side"], corner=r["corner"],
                            hole=r["hole"], closed=r["closed"], length_mm=round(r["length"], 2),
                            speed_mm_s=round(r["speed"], 1) if r["speed"] else None) for r in runs],
        speed_changes=changes[:MAX_CHANGES], speed_change_count=total,
        bands=bands,
        overhang_only_runs=walls.ambiguous,
        walls=view, wall_layer_step=step,
        layers=len(layer_z), settings=config, plate=plate, gcode_sha256=digest,
        limits="Commanded positions and speeds on bed coordinates; front is minimum Y. "
               "Side is the nearest edge of each object's wall box on that layer. "
               "Bands are predictions from outline, speed and layer-time changes. "
               "Acceleration, cooling and real surface finish are not simulated.",
    )


def render(data):
    payload = json.dumps(data, allow_nan=False, separators=(",", ":"))
    for char in "<>&\u2028\u2029":
        payload = payload.replace(char, f"\\u{ord(char):04x}")
    return PAGE.replace("__DATA__", payload)


PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Seam view</title>
<style>
*{box-sizing:border-box}body{margin:0;font:15px/1.45 system-ui,sans-serif;color:#1d2529;background:#eef1f2;display:grid;grid-template-columns:minmax(0,1fr) 340px;height:100vh}
#stage{position:relative;min-height:0;overflow:hidden}canvas{width:100%;height:100%;display:block;touch-action:none;cursor:grab}
aside{background:#fff;padding:20px;overflow:auto;border-left:1px solid #d3dadd}h1{font-size:21px;margin:0 0 4px}h2{font-size:15px;margin:22px 0 6px}
p{margin:6px 0}small,.quiet{color:#566369}.views{position:absolute;left:12px;top:12px;display:flex;gap:6px;flex-wrap:wrap}
button{font:inherit;padding:6px 12px;border:1px solid #b9c4c8;border-radius:6px;background:#fff;color:inherit;cursor:pointer}button:hover{background:#e4eaec}
label{display:block;padding:4px 0}i{display:inline-block;width:12px;height:12px;border-radius:50%;margin:0 6px 0 4px;vertical-align:-1px}
table{border-collapse:collapse;width:100%}td{padding:3px 0;border-bottom:1px solid #e6ebed}td:last-child{text-align:right;font-variant-numeric:tabular-nums}
ul{padding-left:18px;margin:6px 0}li{margin:6px 0}input[type=range]{width:100%}
.tag{position:absolute;transform:translate(-50%,-50%);font-weight:600;font-size:13px;pointer-events:none;color:#33444c}
#tip{position:absolute;display:none;background:#1d2529;color:#fff;padding:6px 9px;border-radius:5px;font-size:13px;pointer-events:none;white-space:pre;z-index:2}
#warn{color:#a02412;font-weight:600}
@media(max-width:760px){body{grid-template-columns:1fr;grid-template-rows:60vh auto;height:auto}aside{border-left:0}}
</style></head><body>
<div id="stage"><canvas id="c" aria-label="Rotatable model with outer wall starts"></canvas><div class="views" id="views"></div><div id="tip"></div></div>
<aside><h1>Outer wall starts</h1><p class="quiet" id="sum"></p><p id="warn"></p>
<table id="sides"></table>
<h2>Show</h2>
<label><input type="checkbox" id="s" checked><i style="background:#d81b60"></i>Wall starts</label>
<label><input type="checkbox" id="v"><i style="background:#1565c0"></i>Speed jumps</label>
<label><input type="checkbox" id="b" checked><i style="background:#f0a020"></i>Likely bands</label>
<label><input type="checkbox" id="t">See marks through walls</label>
<label>Up to Z <span id="zt"></span><input type="range" id="z" min="0" max="1000" value="1000"></label>
<h2>Likely bands</h2><ul id="risks"></ul><small id="limits"></small></aside>
<script id="data" type="application/json">__DATA__</script>
<script>
"use strict";
const D=JSON.parse(document.getElementById("data").textContent),$=id=>document.getElementById(id),cv=$("c"),stage=$("stage"),tip=$("tip");
const add=(p,t,s)=>{const n=document.createElement(t);if(s!==undefined)n.textContent=s;p.appendChild(n);return n};
const holes=D.start_details.filter(d=>d.hole).length;
$("sum").textContent=`${D.starts.length} starts on ${D.layers} layers, ${holes} inside holes. ${D.speed_change_count} speed jumps. Drag to rotate, scroll to zoom.`;
$("warn").textContent=D.errors.length?"Incomplete reading: "+D.errors.join(", "):"";
for(const [k,n] of Object.entries(D.sides)){const r=add($("sides"),"tr");add(r,"td",k[0].toUpperCase()+k.slice(1)+(k=="front"?" (minimum Y)":""));add(r,"td",n)}
for(const r of D.risks)add($("risks"),"li",r);
if(!D.risks.length)add($("risks"),"li",D.errors.length?"Not fully assessed":"None found");
$("limits").textContent=D.limits+(D.wall_layer_step>1?` Walls drawn from about 1 in ${D.wall_layer_step} layers; every start is kept.`:"")+(D.speed_changes.length<D.speed_change_count?` Largest ${D.speed_changes.length} speed jumps drawn.`:"");
const lo=[1/0,1/0,0],hi=[-1/0,-1/0,.1];
const grow=(x,y,z)=>{[x,y,z].forEach((v,i)=>{lo[i]=Math.min(lo[i],v);hi[i]=Math.max(hi[i],v)})};
for(const w of D.walls)for(let i=0;i<w.points.length;i+=2)grow(w.points[i],w.points[i+1],w.z);
for(const p of D.starts)grow(...p);
if(!isFinite(lo[0])){lo[0]=lo[1]=0;hi[0]=hi[1]=1}
const mid=lo.map((v,i)=>(v+hi[i])/2),R=Math.hypot(...lo.map((v,i)=>hi[i]-v))/2||1;
let yaw=-.5,pitch=.35,zoom=1,pan=[0,0],queued=false;
const gl=cv.getContext("webgl",{antialias:true});
if(!gl)$("warn").textContent+=" This browser cannot draw the 3D view. The counts and bands are still valid.";
let prog,wallBuf,markBuf,wallN=0,markN=[0,0],U={};
function setup(){
 const sh=(t,s)=>{const o=gl.createShader(t);gl.shaderSource(o,s);gl.compileShader(o);if(!gl.getShaderParameter(o,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(o));return o};
 prog=gl.createProgram();
 gl.attachShader(prog,sh(gl.VERTEX_SHADER,"attribute vec3 p;attribute vec4 c;uniform vec3 r,u,f,m;uniform vec2 s,o;uniform float R,size,bias,band;varying vec3 k;varying float h;void main(){vec3 q=p-m;gl_Position=vec4(dot(q,r)*s.x+o.x,dot(q,u)*s.y+o.y,dot(q,f)/(R*1.1)-bias,1.);gl_PointSize=size;k=mix(vec3(.72,.77,.79),vec3(.94,.63,.13),c.a*band)*c.r;if(c.r<0.)k=vec3(-c.r-1.,c.g,c.b);h=p.z;}"));
 gl.attachShader(prog,sh(gl.FRAGMENT_SHADER,"precision mediump float;varying vec3 k;varying float h;uniform float top,round;void main(){if(h>top)discard;if(round>.5&&length(gl_PointCoord-.5)>.5)discard;gl_FragColor=vec4(k,1.);}"));
 gl.linkProgram(prog);gl.useProgram(prog);for(const n of ["r","u","f","m","s","o","R","size","bias","band","top","round"])U[n]=gl.getUniformLocation(prog,n);
 let n=0;for(const w of D.walls)n+=(w.points.length/2-1)*6;
 const a=new Float32Array(n*7);let i=0;
 for(const w of D.walls){const g=w.points,on=D.bands.some(b=>b.object===w.object&&w.z>=b.z_from-1e-3&&w.z<=b.z_to+1e-3)?1:0;
  for(let j=0;j+3<g.length;j+=2){const x=g[j],y=g[j+1],X=g[j+2],Y=g[j+3],l=Math.hypot(X-x,Y-y)||1,q=.72+.28*Math.abs((Y-y)/l*.45+(X-x)/l*.89);
   for(const [px,py,pz] of [[x,y,w.base],[X,Y,w.base],[X,Y,w.z],[x,y,w.base],[X,Y,w.z],[x,y,w.z]]){a.set([px,py,pz,q,0,0,on],i);i+=7}}}
 wallN=n;wallBuf=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,wallBuf);gl.bufferData(gl.ARRAY_BUFFER,a,gl.STATIC_DRAW);
 const m=[];for(const p of D.starts)m.push(...p,-1.847,.106,.376,0);for(const v of D.speed_changes)m.push(...v.at,-1.082,.396,.753,0);
 markN=[D.starts.length,D.speed_changes.length];markBuf=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,markBuf);gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(m),gl.STATIC_DRAW);
 gl.enable(gl.DEPTH_TEST);
}
function axes(){const c=Math.cos(yaw),s=Math.sin(yaw),C=Math.cos(pitch),S=Math.sin(pitch);return{r:[c,s,0],u:[-s*S,c*S,C],f:[-s*C,c*C,-S]}}
const dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
function scale(){const w=stage.clientWidth,h=stage.clientHeight,k=Math.min(w,h)/(2.25*R)*zoom;return{w,h,k}}
function project(p,A,q){const d=p.map((v,i)=>v-mid[i]);return[q.w/2+dot(d,A.r)*q.k+pan[0],q.h/2-dot(d,A.u)*q.k+pan[1],dot(d,A.f)]}
const tags=[["Front",0,-1],["Back",0,1],["Left",-1,0],["Right",1,0]].map(([t,x,y])=>{const n=add(stage,"div",t);n.className="tag";return[n,[x?(x<0?lo[0]:hi[0])+x*R*.12:mid[0],y?(y<0?lo[1]:hi[1])+y*R*.12:mid[1],0]]});
const cutZ=()=>lo[2]+(hi[2]-lo[2])*$("z").value/1000+1e-3;
function draw(){queued=false;const A=axes(),q=scale(),dp=devicePixelRatio||1;$("zt").textContent=cutZ().toFixed(1)+" mm";
 for(const [n,p] of tags){const v=project(p,A,q);n.style.left=v[0]+"px";n.style.top=v[1]+"px";n.style.visibility=v[2]>0&&Math.abs(pitch)<.2&&Math.abs(v[0]-project(mid,A,q)[0])<60?"hidden":"visible"}
 if(!gl)return;const W=Math.round(q.w*dp),H=Math.round(q.h*dp);if(cv.width!=W||cv.height!=H){cv.width=W;cv.height=H}
 gl.viewport(0,0,W,H);gl.clearColor(.933,.945,.949,1);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
 gl.uniform3fv(U.r,A.r);gl.uniform3fv(U.u,A.u);gl.uniform3fv(U.f,A.f);gl.uniform3fv(U.m,mid);gl.uniform2f(U.s,2*q.k/q.w,2*q.k/q.h);gl.uniform2f(U.o,2*pan[0]/q.w,-2*pan[1]/q.h);
 gl.uniform1f(U.R,R);gl.uniform1f(U.top,cutZ());gl.uniform1f(U.band,$("b").checked?1:0);
 const bind=b=>{gl.bindBuffer(gl.ARRAY_BUFFER,b);for(const [n,s,o] of [["p",3,0],["c",4,12]]){const l=gl.getAttribLocation(prog,n);gl.enableVertexAttribArray(l);gl.vertexAttribPointer(l,s,gl.FLOAT,false,28,o)}};
 bind(wallBuf);gl.uniform1f(U.size,1);gl.uniform1f(U.bias,0);gl.uniform1f(U.round,0);gl.drawArrays(gl.TRIANGLES,0,wallN);
 bind(markBuf);gl.uniform1f(U.round,1);gl.uniform1f(U.bias,Math.min(.02,.6/R));
 if($("t").checked)gl.clear(gl.DEPTH_BUFFER_BIT);
 if($("v").checked){gl.uniform1f(U.size,5*dp);gl.drawArrays(gl.POINTS,markN[0],markN[1])}
 if($("s").checked){gl.uniform1f(U.size,7*dp);gl.drawArrays(gl.POINTS,0,markN[0])}
}
const ask=()=>{if(!queued){queued=true;requestAnimationFrame(draw)}};
for(const [t,a,p] of [["Front",0,0],["Right",Math.PI/2,0],["Back",Math.PI,0],["Left",-Math.PI/2,0],["Top",0,Math.PI/2],["Reset",-.5,.35]]){add($("views"),"button",t).onclick=()=>{yaw=a;pitch=p;zoom=1;pan=[0,0];ask()}}
for(const id of ["s","v","b","t","z"])$(id).oninput=ask;
let held=null;
cv.onpointerdown=e=>{held=[e.clientX,e.clientY];cv.setPointerCapture(e.pointerId);tip.style.display="none"};
cv.onpointerup=cv.onpointercancel=()=>{held=null};
cv.onpointermove=e=>{if(held){const x=e.clientX-held[0],y=e.clientY-held[1];held=[e.clientX,e.clientY];if(e.shiftKey){pan[0]+=x;pan[1]+=y}else{yaw-=x*.008;pitch=Math.max(-Math.PI/2,Math.min(Math.PI/2,pitch+y*.008))}ask();return}
 const b=cv.getBoundingClientRect(),X=e.clientX-b.left,Y=e.clientY-b.top,A=axes(),q=scale(),T=cutZ();let best=-1,depth=1/0;
 if($("s").checked)D.starts.forEach((p,i)=>{if(p[2]>T)return;const v=project(p,A,q);if(Math.hypot(v[0]-X,v[1]-Y)<7&&v[2]<depth){best=i;depth=v[2]}});
 if(best<0){tip.style.display="none";return}
 const p=D.starts[best],d=D.start_details[best];tip.textContent=`X ${p[0]}  Y ${p[1]}  Z ${p[2]} mm\nLayer ${d.layer}, ${d.hole?"hole, nearest ":""}${d.side}${d.corner?" corner":""}\nStarts at ${d.speed_mm_s??"unknown"} mm/s`;
 tip.style.display="block";tip.style.left=Math.max(0,Math.min(X+14,q.w-tip.offsetWidth-4))+"px";tip.style.top=Math.max(0,Math.min(Y+14,q.h-tip.offsetHeight-4))+"px"};
cv.onpointerleave=()=>{tip.style.display="none"};
cv.addEventListener("wheel",e=>{e.preventDefault();zoom=Math.max(.3,Math.min(40,zoom*Math.exp(-e.deltaY*.0015)));ask()},{passive:false});
new ResizeObserver(ask).observe(stage);if(gl)setup();draw();
</script></body></html>
"""
