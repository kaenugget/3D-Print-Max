"""Small offline owner summary. No acceptance or printer controls."""

import base64
import hashlib
import json
from html import escape
import re
import alert_help


def render(card, png, reasons, *, example=False, model=None, layer=None, playback=None):
    def esc(value):
        return escape(str(value))

    def fact(label, value):
        return f"<div><small>{esc(label)}</small><b>{esc(value)}</b></div>"

    settings = card["evidence"]["settings"]

    def setting(key):
        return " / ".join(map(str, settings.get(key) or ["Unknown"]))

    items = " · ".join(f"{n} × {name}" for name, n in card["items"].items())
    studio = card["studio"]
    seconds = studio["seconds"]
    minutes = round(seconds / 60) if seconds is not None else None
    time = f"{minutes // 60}h {minutes % 60:02d}m" if minutes is not None else "Unknown"
    grams = f"{studio['grams']} g" if studio["grams"] is not None else "Unknown"
    cost = card["material_cost"]
    metrics = fact("Print time", time) + fact("Filament", grams)
    metrics += fact("Printer", card["printer"])
    if cost:
        metrics += fact("Cost", f"{cost['currency']} {cost['amount']:.2f}")
    brim = setting("brim_type")
    facts = "".join(
        [
            fact("Walls", setting("wall_loops")),
            fact(
                "Infill",
                setting("sparse_infill_density")
                + " "
                + setting("sparse_infill_pattern"),
            ),
            fact(
                "Supports",
                {"0": "Off", "1": "On"}.get(setting("enable_support"), "Unknown"),
            ),
            fact("Support top gap (mm)", setting("support_top_z_distance")),
            fact("Brim gap (mm)", setting("brim_object_gap")),
            fact("Brim", "Off" if brim == "no_brim" else brim.replace("_", " ")),
        ]
    )
    risks = card["evidence"].get("stability", [])
    stability = ""
    prior = card["evidence"].get("previous_adhesion_issue")
    if risks or prior:
        lines = []
        if prior:
            lines.append("<li>Previous adhesion issue on this printer and design. Verify what changed before retrying.</li>")
        for risk in risks:
            base = (f'X {risk["x_mm"]} × Y {risk["y_mm"]} mm' if risk["x_mm"] is not None
                    else "base unverified")
            brim_note = "Brim paths detected, check contact" if risk["brim_paths"] else "No matching brim paths verified"
            turn = ("A quarter-turn would clear this screen." if risk["turn_90_clears"]
                    else "A quarter-turn would still require review.")
            ratio = f' · {risk["height_to_base"]}× the narrow span' if risk["height_to_base"] else ""
            rules = ". ".join(risk["rules"])
            lines.append(
                f'<li>{esc(risk["height_mm"])} mm tall · {esc(base)}{esc(ratio)}. {esc(rules)}. '
                f'{turn} {brim_note}. {esc(risk["brim_note"])}</li>'
            )
        note = card.get("self_review", {}).get("stability_review")
        stability = '<aside><b>Check stability</b><ul>' + "".join(lines) + '</ul>' + esc(note or "") + '</aside>'
    routes = []
    for r in card["routes"].values():
        shade = r.get("slice_colour") or ""
        fill = shade if re.fullmatch(r"#[0-9a-fA-F]{6}", shade) else "transparent"
        preset = next(
            (p["name"] for p in card["presets"] if p["slot"].strip().upper() == r["slot"].strip().upper()),
            r["material"],
        )
        routes.append(
            f'<div class="spool"><i style="background:{fill}"></i><b>{esc(r["slot"])}</b> {esc(r["colour"])} · {esc(preset)}</div>'
        )
    changes = "".join(
        f"<li>{esc(d['setting'].replace('_', ' ').capitalize())} "
        f"{esc(' / '.join(map(str, d['value'])))} — {esc(d['reason'])}</li>"
        for d in card["decisions"]
    )
    comparison = card.get("comparison") or {}
    rows = comparison.get("changes", [])
    def change(row):
        def value(values):
            raw = " / ".join(map(str, values))
            if row["setting"] == "enable_support":
                raw = {"1": "On", "0": "Off"}.get(raw, raw)
            return esc(raw.replace("_", " "))
        why = " — " + esc(row["reason"]) if row.get("reason") else ""
        return f'<li><b>{esc(row["label"])}</b> {value(row["before"])} → {value(row["after"])}{why}</li>'
    highlights = ""
    if rows:
        delta = comparison["estimate_delta"]
        costs = []
        if "seconds" in delta:
            costs.append(f'{delta["seconds"]/60:+.1f} min')
        if "grams" in delta:
            costs.append(f'{delta["grams"]:+.2f} g')
        caption = "Compared with previous Studio slice" + "".join(" · " + c for c in costs)
        highlights = ('<section><b>Changed for this print</b><ul>' + "".join(map(change, rows[:3]))
                      + '</ul><small>' + caption + ' · Settings only. Physical result untested.</small></section>')
        if len(rows) > 3:
            highlights += f'<small>+{len(rows)-3} more in Details</small>'
    extra = "".join(map(change, rows[3:]))
    tips = "".join(f"<li>{esc(t)}</li>" for t in card.get("trials", []))
    held = bool(reasons)
    state = "On hold" if held else "Awaiting approval"
    points = "".join(f"<li>{esc(reason)}</li>" for reason in reasons)
    if not points:
        points = (
            "<li>Confirm the live printer, bed and spools before giving the go.</li>"
        )
    figure = ""
    transform = "none"
    if png:
        focus = card["projection"].get("focus")
        toggle = ""
        if focus and focus["zoom"] > 1.1:
            transform = f'scale({focus["zoom"]}) translate({50-100*focus["cx"]:.2f}%, {50-100*focus["cy"]:.2f}%)'
            toggle = '<input id="fit" type="checkbox" checked><label for="fit">Fit to parts</label>'
        def panel(title, payload, caption, zoom=False):
            encoded = base64.b64encode(payload).decode("ascii")
            kind = "paths" if zoom else "model"
            return (f'<figure><b>{esc(title)}</b><div class="map {kind}">'
                    f'<img alt="{esc(title)}" src="data:image/png;base64,{encoded}">'
                    f'</div><figcaption>{caption}</figcaption></figure>')

        panels = panel("Studio model", model, "Embedded plate preview") if model else ""
        panels += panel(f"Plate {card['plate']} · All layers", png,
                        f"Top view of paths · {card['projection']['omitted']} omitted", True)
        detail = card.get("layer_view")
        if layer:
            panels += panel(f"Layer {detail['number']} · Z {detail['z_mm']:g} mm", layer,
                            '<b style="color:#1757aa">Paths</b> · <b style="color:#ad4700">Support</b> · '
                            f'<b style="color:#8541ad">Brim</b> · {detail["omitted"]} omitted', True)
        elif detail:
            panels += f'<small>Layer {detail["number"]} unavailable</small>'
        figure = (f'{toggle}<div class="views">{panels}</div>'
                  '<small>Centre lines only · Purge and tower excluded</small>')
    fixed = ""
    policy = ""
    if playback and len(playback[0]) > 1:
        digest = base64.b64encode(hashlib.sha256(_PLAYER.encode()).digest()).decode()
        policy = f"; script-src 'sha256-{digest}'"
        fixed = figure
        figure = player(playback, card["layer_view"]["number"], card.get("support_checks"))
    elif png:
        figure += "<small>Playback unavailable for this slice.</small>"
    checks = card.get("support_checks") or []
    if checks and checks[0]["check"].get("removal"):
        from support_review import removal_html
        review = card.get("self_review", {})
        note = esc(review.get("removal_review") or "")
        retry = "Earlier removal problem on this printer and design. " if review.get("previous_support_issue") else ""
        figure = removal_html(checks[0]["check"]) + f"<p>{retry}{note}</p>" + figure
    if checks and checks[0]["check"].get("finish_review"):
        review = card["self_review"].get("bridge_review")
        figure += "<aside><b>Underside finish</b> " + esc(review or "Inspect bridge sag and marginal wall contact before sending.") + "</aside>"
    options = card["options"]
    device = setting("printer_settings_id")
    cosmetic = card.get("cosmetic") or {}
    risks = list(cosmetic.get("risks", [])) + list(cosmetic.get("path_errors", []))
    scarf = setting("seam_slope_type")
    if "external" in (settings.get("seam_slope_type") or []) and not cosmetic:
        risks.append("External scarf requested. Check the seam paths in Studio before printing.")
    finish = (fact("Seam position", setting("seam_position")) +
              fact("Process scarf setting", scarf) +
              fact("Filament scarf setting", setting("filament_scarf_seam_type")) +
              fact("Outer wall speed (mm/s)", setting("outer_wall_speed")) +
              fact("Fuzzy skin", setting("fuzzy_skin")))
    evidence = cosmetic.get("scarf") or "Visible faces and scarf paths not assessed."
    advice = "".join(f"<li>{esc(line)}</li>" for line in cosmetic.get("advice", []))
    inventory_report = card.get("inventory", {})
    balances = inventory_report.get("rolls", [])
    stock = ""
    if balances:
        stock = " · ".join(
            f"{row['remaining_g']:g} g now → {row['slot']} ≈ {row['after_g']:g} g left"
            + (" (weighed " + row["last_weighed"][:10] + ")" if row.get("last_weighed") else "")
            for row in balances
        )
    if not inventory_report.get("tracked"):
        stock = "Stock untracked · Check roll weight and allow extra for startup"
    elif not balances or inventory_report.get("holds"):
        stock = "Check roll availability before printing"
    route_summary = " · ".join(f"{r['slot']} {r['colour']} {r['material']}" for r in card["routes"].values())
    warnings = alert_help.section(card.get("warning_help", []))
    risk_list = "".join(f"<li>{esc(r)}</li>" for r in risks)
    count = sum(card["items"].values())
    footer = (
        (
            f"Levelling {options['leveling']} · Flow calibration {options['flow_cal']} · "
            f"Watch {card['monitoring']} · Pause layers {card['pause_layers'] or 'none'}"
        )
        if not example
        else "From the supplied summary · Actual plate image and live printer state unavailable"
    )
    pending = [item for item in card.get("unverified", []) if item != "material cost"]
    if held and not example:
        pending.append("spools and printer status before sending")
    if card.get("pause_layers"):
        pending.append("Planned pauses at layers " + ", ".join(map(str, card["pause_layers"])))
    if pending:
        points += "<li>Verify " + esc(" · ".join(dict.fromkeys(pending))) + "</li>"
    import inventory
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'{policy}">
<title>{esc(items)} · Print review</title>
<style>
body{{margin:0;color:#183a3a;background:white;font:14px/1.45 system-ui;overflow-wrap:anywhere}}
article{{max-width:720px;margin:auto;padding:18px}}header,.metrics,.spool{{display:flex;align-items:center;gap:10px;flex-wrap:wrap}}
header{{justify-content:space-between}}small,figcaption,footer{{font-size:12px;color:#50686a}}
header small{{font-weight:700;letter-spacing:1.2px}}strong{{background:#ffebcb;color:#813c09;padding:5px 12px;border-radius:20px}}
h1{{font-size:26px;line-height:1.2;margin:6px 0}}.metrics{{padding:12px 0;margin:14px 0;border-block:1px solid #dce6e5}}
.metrics div{{flex:1;min-width:85px}}.metrics b{{display:block;font-size:22px;letter-spacing:-.5px}}
.views{{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin:8px 0}}
.views~small{{display:block;margin-bottom:14px}}
.map img{{aspect-ratio:1;object-fit:contain}}
figure{{margin:0}}.map{{overflow:hidden;border-radius:10px;margin:6px 0;background:#e1e9e9}}
#fit:checked~.views .paths img{{transform:{transform}}}#fit{{accent-color:#117267;vertical-align:middle}}label{{cursor:pointer;font-size:12px}}
img{{width:100%;display:block;background:#e1e9e9}}
.grid{{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin:12px 0}}.grid b{{display:block;font-size:16px}}
i{{width:16px;height:16px;border:1px solid #9cb1b2;border-radius:50%}}.spool{{gap:6px}}ul{{padding:0 0 0 18px;margin:4px 0}}
aside{{padding:12px 16px;background:#fff4df;color:#673610;border-radius:10px;margin:14px 0 10px}}
.pending strong,.pending aside{{background:#e6f2f5;color:#1d5262}}li+li{{margin-top:5px}}
@media(max-width:480px){{figure{{width:100%;max-width:320px;margin:auto}}article{{padding:12px}}}}
details{{border-top:1px solid #dce6e5;padding:10px 0}}summary{{cursor:pointer;font-weight:600}}
summary::marker{{color:#147970}}details[open]>summary{{margin-bottom:9px}}
header small{{font-size:11px}}h1{{margin:10px 0 4px}}.metrics{{margin:12px 0 8px}}
.stock{{font-size:13px;color:#415c5b}}.stock.caution{{color:#88440c;font-weight:600}}
section{{border-left:3px solid #138477;padding:4px 12px;margin:14px 0}}
aside summary{{font-size:13px}}aside details{{border:0;padding:6px 0 0}}
aside h2{{display:none}}.pending aside.risk{{background:#fff4df;color:#673610}}
#playback{{margin-top:14px}}footer{{border-top:1px solid #dce6e5;padding:14px 0}}.orbit button,.controls button{{min-height:34px}}
@media(max-width:480px){{.metrics b{{font-size:17px}}h1{{font-size:22px}}.metrics div{{min-width:74px}}}}
</style><article class="{"held" if held else "pending"}">
<header><small>3D PRINT MAX · {"EXAMPLE" if example else "PLATE " + esc(card["plate"])}</small><strong>{state}</strong></header>
<h1>{esc(card.get("job") or items)}</h1>
<aside><b>{"Resolve before printing" if held else "Before sending"}</b><ul>{points}</ul>
{"<details><summary>How to resolve these alerts</summary>" + warnings + "</details>" if warnings else ""}</aside>
<span>{esc(route_summary)} · {esc(setting("curr_bed_type"))}{" · " + esc(options["bed_temp"]) + " °C" if not example else ""}</span>
<div class="metrics">{metrics}</div>
<div class="stock{"" if balances and not inventory_report.get("holds") else " caution"}">{esc(stock)}</div>
{stability}
{"<aside class='risk'><b>Check the finish</b><ul>" + risk_list + "</ul></aside>" if risk_list else ""}
{highlights}
{"<details><summary>Optional trials · not applied</summary><ul>" + tips + "</ul><small>Test on a copy, re-slice and review before sending.</small></details>" if tips else ""}
{figure}
<details><summary>Details · {count} {"part" if count == 1 else "parts"} · settings and checks</summary>
{"<details><summary>Studio model and fixed views</summary>" + fixed + "</details>" if fixed else ""}
<details><summary>Plate contents · {count} {"part" if count == 1 else "parts"}</summary>{esc(items)}</details>
<details><summary>Filament and reserve</summary>{"".join(routes)}{inventory.card_html(card)}</details>
<details><summary>Surface finish and seams</summary><div class="grid">{finish}</div>{esc(evidence)}<ul>{advice}</ul></details>
<details><summary>Print settings and decisions</summary>{esc(device)} · {esc(studio.get("layers", "Unknown"))} layers
<div class="grid">{facts}</div>{"<b>Other changes</b><ul>" + extra + "</ul>" if extra else ""}{"<b>Why these settings</b><ul>" + changes + "</ul>" if changes else ""}</details>
</details><footer>{esc(footer)}. No print is sent from this card.</footer></article></html>"""


_PLAYER = """
(() => {
  const find = id => document.getElementById(id);
  const box = find('playback'), slider = find('seek'), button = find('play');
  const layers = JSON.parse(box.dataset.layers);
  const spots = JSON.parse(box.dataset.spots);
  const picker = find('risk');
  const raw = atob(box.dataset.moves);
  const data = new DataView(Uint8Array.from(raw, c => c.charCodeAt(0)).buffer);
  const xy = i => data.getInt16(i,true) / 20;
  let left=Infinity, right=-Infinity, bottom=Infinity, top=-Infinity;
  for(let i=0; i<data.byteLength; i+=9){
    for(const j of [i,i+4]){
      const x=xy(j), y=xy(j+2);
      left=Math.min(left,x); right=Math.max(right,x);
      bottom=Math.min(bottom,y); top=Math.max(top,y);
    }
  }
  const w=right-left, d=top-bottom, h=layers[layers.length-1][1];
  const canvas=find('iso'), iso=canvas.getContext('2d'), flat=find('flat').getContext('2d');
  const plan=480/Math.max(w,d,.01);
  const colours=['#147970','#da600b','#8541ad'];
  const palette=[[23,150,142],[245,116,23],[147,76,193]];
  const W=canvas.width,H=canvas.height;
  const pixels=iso.createImageData(W,H), depth=new Float32Array(W*H);
  let drawn=0, timer=null, yaw=.55, tilt=.52, zoom=1, pending=false;
  function visible(kind){return kind!==1 || find('supports').checked;}
  function section(n){
    const end=layers[n+1]?.[0] ?? data.byteLength;
    flat.clearRect(0,0,540,540);
    flat.lineWidth=Math.max(1,plan*.38);
    flat.lineCap='round';
    let last=-1;
    for(let i=layers[n][0];i<end;i+=9){
      const kind=data.getUint8(i+8);
      if(!visible(kind)) continue;
      if(kind!==last || i%9000===0){
        if(last!==-1) flat.stroke();
        flat.beginPath(); flat.strokeStyle=colours[kind]; last=kind;
      }
      flat.moveTo(270+plan*(xy(i)-(left+right)/2),270-plan*(xy(i+2)-(top+bottom)/2));
      flat.lineTo(270+plan*(xy(i+4)-(left+right)/2),270-plan*(xy(i+6)-(top+bottom)/2));
    }
    if(last!==-1) flat.stroke();
    const spot=spots[Number(picker.value)];
    if(spot && (spot.layer===n+1 || spot.layer===n+2)){
      const below=spot.layer===n+2;
      const map=([x,y])=>[270+plan*(x-(left+right)/2),270-plan*(y-(top+bottom)/2)];
      flat.save();
      flat.strokeStyle='#cf0035'; flat.lineWidth=6;
      if(below) flat.setLineDash([9,6]);
      flat.beginPath();flat.arc(...map(spot.xy_mm),14,0,2*Math.PI);flat.stroke();
      if(spot.segment_mm){
        flat.beginPath();flat.moveTo(...map(spot.segment_mm[0]));
        flat.lineTo(...map(spot.segment_mm[1]));flat.stroke();
      }
      flat.restore();
    }
  }

  // Orthographic projection with a per-pixel depth test for the rounded strands.
  // Cache earlier layers while advancing, invalidate on any camera change.
  function build(n,reset){
    if(reset || n<drawn){depth.fill(-Infinity);pixels.data.fill(0);drawn=0;}
    const c=Math.cos(yaw),s=Math.sin(yaw),ct=Math.cos(tilt),st=Math.sin(tilt);
    const scale=zoom*Math.min((W-60)/(Math.abs(w*c)+Math.abs(d*s)+.5),
      (H-48)/(Math.abs(w*s*st)+Math.abs(d*c*st)+h*ct+.5));
    const radius=Math.min(18,Math.max(.8,scale*.19)),r2=radius*radius;
    function point(j,z){
      const x=(xy(j)-(left+right)/2)*scale, y=(xy(j+2)-(top+bottom)/2)*scale;
      const away=y*c-x*s;
      return [W/2+x*c+y*s,H/2-away*st-z*ct,z*st-away*ct];
    }
    function stamp(x,y,z,rgb){
      const xmax=Math.min(W-1,Math.floor(x+radius)), ymax=Math.min(H-1,Math.floor(y+radius));
      for(let v=Math.max(0,Math.ceil(y-radius));v<=ymax;v++){
        const rr=r2-(v-y)**2;
        for(let u=Math.max(0,Math.ceil(x-radius));u<=xmax;u++){
          const q=rr-(u-x)**2, k=v*W+u;
          if(q<0) continue;
          const front=Math.sqrt(q);
          if(z+front<=depth[k]) continue;
          depth[k]=z+front;
          const light=.73+.27*front/radius-.14*(v-y)/radius;
          const j=k*4;
          pixels.data[j]=rgb[0]*light; pixels.data[j+1]=rgb[1]*light;
          pixels.data[j+2]=rgb[2]*light; pixels.data[j+3]=255;
        }
      }
    }
    const support=find('supports').checked;
    for(;drawn<n;drawn++){
      const end=layers[drawn+1]?.[0] ?? data.byteLength;
      const z=(layers[drawn][1]-h/2)*scale;
      for(let i=layers[drawn][0];i<end;i+=9){
        const kind=data.getUint8(i+8);
        if(!support && kind===1) continue;
        const [x,y,a]=point(i,z), [u,v,b]=point(i+4,z);
        const steps=Math.max(1,Math.ceil(Math.hypot(u-x,v-y)/(.65*radius)));
        for(let j=0;j<=steps;j++){
          const t=j/steps;
          stamp(x+t*(u-x),y+t*(v-y),a+t*(b-a),palette[kind]);
        }
      }
    }
    iso.putImageData(pixels,0,0);
  }
  function refresh(){
    if(pending) return;
    pending=true;
    requestAnimationFrame(()=>{pending=false;build(+slider.value,true);section(+slider.value-1);});
  }
  function orbit(dx,dy){
    yaw+=dx;tilt=Math.max(-Math.PI/2,Math.min(Math.PI/2,tilt+dy));refresh();
  }
  function magnify(factor){zoom=Math.max(.5,Math.min(4,zoom*factor));refresh();}
  let drag=null;
  canvas.onclick=()=>{find('controls').open=true;};
  find('controls').ontoggle=()=>{if(!find('controls').open) stop();};
  canvas.onpointerdown=e=>{
    if(!e.isPrimary) return;
    canvas.setPointerCapture(e.pointerId);drag=[e.clientX,e.clientY];
  };
  canvas.onpointermove=e=>{
    if(!drag || !e.isPrimary) return;
    orbit((e.clientX-drag[0])*.012,(e.clientY-drag[1])*.012);
    drag=[e.clientX,e.clientY];
  };
  canvas.onlostpointercapture=()=>{drag=null;};
  canvas.addEventListener('wheel',e=>{
    e.preventDefault();magnify(Math.exp(-.002*e.deltaY));
  },{passive:false});
  canvas.onkeydown=e=>{
    const delta=new Map([['ArrowLeft',[-.2,0]],['ArrowRight',[.2,0]],['ArrowUp',[0,.2]],['ArrowDown',[0,-.2]]]).get(e.key);
    if(delta){e.preventDefault();orbit(...delta);}
  };
  find('plus').onclick=()=>magnify(1.25);
  find('minus').onclick=()=>magnify(.8);
  find('home').onclick=()=>{yaw=.55;tilt=.52;zoom=1;refresh();};
  find('side').onclick=()=>{yaw=tilt=0;zoom=1;refresh();};
  find('supports').onchange=refresh;
  function show(n,compare=false){
    let spot=spots[Number(picker.value)];
    if(!spot || (spot.layer!==n && !compare)){
      picker.value=String(spots.findIndex(s=>s.layer===n));
      spot=spots[Number(picker.value)];
    }
    const below=spot && n===spot.layer-1;
    find('inspect').hidden=!spot;
    if(spot){
      find('controls').open=true;
      find('layer-detail').open=true;
      find('tip').textContent=(spot.span_mm ? spot.span_mm+' mm · ' : '')+spot.advice;
      find('backing').disabled=spot.layer<=1;
      find('backing').textContent=below?'Return to flagged layer':'Check layer below';
    }
    find('map-label').textContent=below?'Dashed guide · next layer above':spot?'Red guide · inspect here':'Current layer';
    build(n,false);section(n-1);
    slider.value=n;
    find('position').textContent='Layer '+n+' / '+layers.length+' · Z '+Number(layers[n-1][1].toFixed(3))+' mm';
    if(n===layers.length) stop();
  }
  function stop(){
    clearInterval(timer); timer=null;
    button.textContent=drawn===layers.length?'↻ Replay':'▶ Play';
  }
  function play(){
    if(drawn===layers.length) show(1);
    button.textContent='Ⅱ Pause';
    timer=setInterval(()=>{
      const next=drawn+1;
      const index=spots.findIndex(s=>s.layer===next);
      if(index>=0) picker.value=String(index);
      show(next);
      if(index>=0 && find('auto-stop').checked) stop();
    },1000/Number(find('rate').value));
  }
  button.onclick=()=>timer===null?play():stop();
  find('jump-risk').onclick=()=>{
    const next=spots.findIndex(s=>s.layer>drawn);
    picker.value=String(Math.max(0,next));
    picker.onchange();
  };
  find('backing').onclick=()=>{
    const spot=spots[Number(picker.value)];
    if(!spot) return;
    show(drawn===spot.layer ? spot.layer-1 : spot.layer,true);
    stop();
  };
  picker.onchange=()=>{
    const spot=spots[Number(picker.value)];
    show(spot ? spot.layer : Number(slider.value));
    stop();
  };
  slider.oninput=()=>{show(Number(slider.value));stop();};
  find('rate').onchange=()=>{if(timer!==null){stop();play();}};
  depth.fill(-Infinity);
  if(spots.length && slider.value==='1'){
    picker.value='0';
    show(spots[0].layer);
  }else show(Number(slider.value));
  stop();
  box.hidden=false;
})();
"""


def player(playback, selected, checks=None):
    from support_review import TITLES, REMOVAL
    check = checks[0]["check"] if checks else {}
    examples = {**check.get("removal", {}).get("examples", {}), **check.get("examples", {})}
    spots, options = [], []
    advice = {
        **REMOVAL,
        "anchored-span": "Both ends touch, but the middle can sag. For a visible lip, try printing on its side or test a short section.",
        "long-bridge": "This span may sag. Try turning the part on its side or adding removable support under the span.",
        "floating-support": "The support itself starts in air. Check its route down to the plate or model.",
        "edge-contact": "Only the edge of the bead has backing. Try a gentler slope or a different orientation.",
        "curved-span": "A curved path can pull inward over air. Reorient it or support the curve.",
    }
    for kind, items in examples.items():
        if kind == "on-support":
            continue
        for item in items:
            layer = item["layer"]
            if not 1 <= layer <= len(playback[0]):
                continue
            x, y = item["xy_mm"]
            options.append(f"L{layer} · {escape(TITLES.get(kind, kind.replace('-', ' ').capitalize()))} · X{x:g} Y{y:g}")
            spots.append(dict(layer=layer, xy_mm=[x,y], segment_mm=item.get("segment_mm"),
                              span_mm=item.get("span_mm"), advice=advice.get(kind,
                              "Check for backing below the red mark. Reorient the part or add local support. Keep moving gaps clear.")))
    order = sorted(range(len(spots)), key=lambda i: spots[i]["layer"])
    spots = [spots[i] for i in order]
    options = [f'<option value="{j}">{options[i]}</option>' for j,i in enumerate(order)]
    markers = escape(json.dumps(spots, allow_nan=False), quote=True)
    starts, paths = playback
    encoded = base64.b64encode(paths).decode("ascii")
    return f"""<div hidden id="playback" data-spots="{markers}" data-layers='{json.dumps(starts, allow_nan=False)}' data-moves="{encoded}">
<style>
#playback{{margin-bottom:14px}}
#risk{{display:block;width:100%;margin:5px 0;padding:8px;color:#183a3a;background:#fff;border:1px solid #afc6c6;border-radius:6px;font:inherit}}
#playback canvas{{width:100%;display:block;background:#edf3f4;border-radius:10px;margin:6px 0}}
.frames{{margin:8px 0}}#flat{{max-width:400px;margin:auto!important}}
.controls{{display:flex;align-items:center;gap:8px;margin:8px 0}}
.controls button,.controls select{{font:inherit;border:0;border-radius:8px;padding:9px;background:#e2edef;color:#183a3a}}
.controls button{{background:#10665f;color:white;min-width:90px;cursor:pointer}}
#iso{{touch-action:none;cursor:grab}}#iso:active{{cursor:grabbing}}.orbit{{display:flex;align-items:center;gap:6px;flex-wrap:wrap}}.orbit button{{border:1px solid #afc6c6;background:#f1f7f7;border-radius:6px;padding:6px 10px;color:#183a3a;cursor:pointer}}#supports{{accent-color:#c45008}}
#seek{{min-width:0;flex:1;accent-color:#117267;cursor:pointer}}

</style>
<header><b>Layer playback</b><output id="position" for="seek"></output></header>
<div {"" if spots else "hidden"}>
<div class="orbit"><button id="jump-risk">Next flagged layer</button>
<label><input type="checkbox" id="auto-stop" checked>Pause preview at marked layers</label></div>
<label>Inspect a marked example
<select id="risk" style="max-width:100%"><option value="-1">Choose a location</option>{"".join(options)}</select>
</label>
<div id="inspect" hidden style="background:#fff1da;color:#65330b;padding:10px;border-radius:8px;margin:6px 0">
<div id="tip" role="status"></div><div class="orbit" style="margin-top:6px"><button id="backing">Check layer below</button><small>Re-slice and verify before sending.</small></div></div>
<small>Examples only. Pausing the preview does not pause a printer.</small></div>
<div class="frames"><div><canvas id="iso" tabindex="0" aria-label="Build so far. Drag or use arrow keys to rotate" width="900" height="540"></canvas>Tap for layers · Drag to rotate · Scroll to zoom</div>
</div>
<details id="controls" {"open" if spots else ""}><summary>Play layers and inspect supports</summary>
<div class="orbit"><button id="minus" aria-label="Zoom out">−</button><button id="plus" aria-label="Zoom in">+</button>
<button id="side">Side</button><button id="home">Reset view</button>
<label><input type="checkbox" id="supports" checked>Show supports</label></div>
<div class="controls"><button id="play" type="button">▶ Play</button>
<input id="seek" type="range" min="1" max="{len(starts)}" value="{selected}" aria-label="Layer">
<select id="rate" aria-label="Layers per second"><option value="2">2/s</option><option value="6" selected>6/s</option><option value="24">24/s</option><option value="60">60/s</option></select></div>
<details id="layer-detail"><summary>Layer cross-section · <span id="map-label">Current layer</span></summary>
<canvas id="flat" width="540" height="540" aria-label="Current layer toolpaths"></canvas></details>
<small><b style="color:#147970">Paths</b> · <b style="color:#ad4700">Support</b> · <b style="color:#8541ad">Brim</b> · Approximate paths, uniform layer timing. Purge and tower excluded.</small></details>
</div><script>{_PLAYER}</script>"""
