#!/usr/bin/env python3
"""Fixtures for the motion engine tests: a 4-second timeline with word timings and three specs.
  motion_fixture.py OUTDIR
"""
import json, os, sys
for _s in (sys.stdout, sys.stderr):  # Windows consoles default to cp1252: a "→" in a message would crash
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

out = sys.argv[1]
os.makedirs(out, exist_ok=True)
fps = 30
words = []
t = 6.0
for piece, text in (("A", "Tu tienda vende seis mil cafés."), ("B", "El equipo grande verifica todo el pedido.")):
    for w in text.split():
        words.append({"piece": piece, "w": w, "f0": t, "f1": t + 7})
        t += 9
    t += 6
total = 120
tl = {"fps": fps, "width": 540, "height": 960, "total_frames": total,
      "shots": [{"id": "SH01", "f0": 0, "f1": 60, "frames": 60}, {"id": "SH02", "f0": 60, "f1": total, "frames": 60}],
      "pieces": [], "words": words}
json.dump(tl, open(os.path.join(out, "timeline_m.json"), "w", encoding="utf-8"), ensure_ascii=False)

ok = {
    "captions": {"y": 0.72, "w": 0.72},
    "global_layers": [{"id": "label", "type": "text", "style": "label", "text": "Recreación", "size": 26, "x": 0.06, "y": 0.11, "anchor": "left"}],
    "scenes": [
        {"id": "S1", "shot": "SH01", "bg": {"type": "night_city", "grain": 0.05},
         "layers": [
             {"id": "k", "type": "text", "style": "kicker", "text": "Tu tienda", "y": 0.16},
             {"id": "n", "type": "number", "value": 6000, "format": {"suffix": " u"}, "y": 0.24, "size": 120, "at": {"say": "seis mil"}},
             {"id": "gauge", "type": "icon", "name": "speedometer", "w": 0.6, "y": 0.45, "at": 0.2, "in": "slide_left"}]},
        {"id": "S2", "shot": "SH02", "enter": "whip_left", "bg": {"type": "spot"},
         "layers": [
             {"id": "card", "type": "card", "w": 0.72, "y": 0.34, "header": {"title": "Pedido"}, "rows": [{"k": "Cafés", "v": "4"}], "box": {"h": 120}},
             {"id": "st", "type": "stamp", "text": "Verificado", "size": 40, "y": 0.42, "at": {"say": "verifica"}, "overlap_ok": True}]}]}
json.dump(ok, open(os.path.join(out, "motion_ok.json"), "w", encoding="utf-8"), ensure_ascii=False)

bad = json.loads(json.dumps(ok))
bad["scenes"][0]["layers"][1]["at"] = {"say": "siete mil"}
json.dump(bad, open(os.path.join(out, "motion_bad_anchor.json"), "w", encoding="utf-8"), ensure_ascii=False)

ov = json.loads(json.dumps(ok))
ov["scenes"][0]["layers"].append({"id": "clash", "type": "text", "style": "title", "text": "Encima", "y": 0.24, "at": 0.0})
json.dump(ov, open(os.path.join(out, "motion_overlap.json"), "w", encoding="utf-8"), ensure_ascii=False)

slow = json.loads(json.dumps(ok))
slow["scenes"][1]["enter"] = {"type": "whip_left", "dur": 1.5}
json.dump(slow, open(os.path.join(out, "motion_slow_whip.json"), "w", encoding="utf-8"), ensure_ascii=False)

# drawn art: an svg whose parts move on the voice, and a script layer
art = {"theme": {"preset": "neon"}, "captions": {"y": 0.78, "w": 0.72}, "scenes": [
    {"id": "S1", "shot": "SH01", "bg": {"type": "grid"}, "layers": [
        {"id": "tank", "type": "svg", "w": 0.5, "y": 0.4,
         "svg": '<svg viewBox="0 0 200 300"><rect x="10" y="10" width="180" height="280" rx="16" fill="{panel}" stroke="{muted}" stroke-width="4"/>'
                '<rect id="lvl" x="14" y="286" width="172" height="0" fill="{accent}"/><path id="mark" d="M0 90 H200" stroke="{danger}" stroke-width="3"/>'
                '<text id="pct" x="100" y="170" text-anchor="middle" font-size="60" fill="{text}">0</text></svg>',
         "tracks": [{"sel": "#lvl", "at": 0.1, "dur": 1.0, "to": {"y": 80, "height": 206}},
                    {"sel": "#pct", "at": 0.1, "dur": 1.0, "to": {"count": 75}, "format": {"suffix": "%"}},
                    {"sel": "#lvl", "at": {"say": "seis mil"}, "dur": 0.3, "to": {"fill": "danger"}},
                    {"sel": "#mark", "from": {"draw": 0}, "to": {"draw": 1}}]}]},
    {"id": "S2", "shot": "SH02", "bg": {"type": "spot"}, "layers": [
        {"id": "flow", "type": "script", "src": "flow.js", "w": 0.8, "h": 0.25, "y": 0.4, "marks": {"ok": {"say": "verifica"}}}]}]}
json.dump(art, open(os.path.join(out, "motion_art.json"), "w", encoding="utf-8"), ensure_ascii=False)
open(os.path.join(out, "flow.js"), "w", encoding="utf-8").write(
    "let c;\n"
    "function build(root, api) { c = document.createElement('canvas'); c.width = api.W; c.height = api.H; root.appendChild(c); }\n"
    "function frame(t, root, api) { const x = c.getContext('2d'); x.clearRect(0, 0, api.W, api.H);"
    " x.fillStyle = api.color(api.p(t, 'ok', 0.3) > 0.5 ? 'ok' : 'accent'); x.fillRect(api.W * api.p(t, 0, 2, 'linear'), api.H / 2 - 20, 60, 40); }\n")
for name, layer in (("motion_art_nomatch.json", {"sel": "#nothing", "to": {"opacity": 0}}),):
    bad_art = json.loads(json.dumps(art))
    bad_art["scenes"][0]["layers"][0]["tracks"].append(layer)
    json.dump(bad_art, open(os.path.join(out, name), "w", encoding="utf-8"), ensure_ascii=False)
rnd = json.loads(json.dumps(art))
rnd["scenes"][1]["layers"][0] = {"id": "rnd", "type": "script", "code": "function frame(t, root) { root.style.opacity = Math.random(); }"}
json.dump(rnd, open(os.path.join(out, "motion_art_random.json"), "w", encoding="utf-8"), ensure_ascii=False)

# a face whose chin reaches the default caption height for the whole video (face_tools.py boxes format)
json.dump({"fps": 5, "frames": [{"t": i / 5, "faces": [[0.25, 0.40, 0.75, 0.70]]} for i in range(21)]},
          open(os.path.join(out, "faces_m.json"), "w", encoding="utf-8"))

json.dump({"impact": {"file": "sfx.wav", "gain_db": -9}, "whoosh": {"file": "sfx.wav"}, "count": {"file": "sfx.wav"},
           "pop": {"file": "sfx.wav"}, "ding": {"file": "sfx.wav"}}, open(os.path.join(out, "sfx_map_m.json"), "w", encoding="utf-8"))
print("motion fixtures →", out)
