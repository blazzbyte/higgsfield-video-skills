#!/usr/bin/env bash
# Regression test of the planning scripts. No credits, no network, a few seconds.   bash tests/run_tests.sh
set -uo pipefail
# Windows (Git Bash): Python may be "python", native tools print \r\n, and Python needs C:/… paths.
if ! command python3 -c "" >/dev/null 2>&1; then python3() { python "$@" | tr -d '\r'; }
elif [ "${OS:-}" = Windows_NT ]; then python3() { command python3 "$@" | tr -d '\r'; }; fi
[ "${OS:-}" = Windows_NT ] && ffprobe() { command ffprobe "$@" | tr -d '\r'; }
[ "${OS:-}" = Windows_NT ] && export PYTHONUTF8=1
winpath() { if command -v cygpath >/dev/null 2>&1; then cygpath -m "$1"; else printf '%s' "$1"; fi; }
HERE="$(winpath "$(cd "$(dirname "$0")" && pwd)")"; S="$HERE/../scripts"; F="$HERE/fixtures"; X="$HERE/../examples"
T="$(winpath "$(mktemp -d)")"; trap 'rm -rf "$T"' EXIT
PASS=0; FAIL=0
ok()   { echo "  ok   $1"; PASS=$((PASS+1)); }
bad()  { echo "  FAIL $1"; FAIL=$((FAIL+1)); }
check(){ if eval "$2" >/dev/null 2>&1; then ok "$1"; else bad "$1"; fi; }

echo "== catalog"
check "build from raw provider listings" "python3 $S/catalog.py build $F/models_dump_video.json $F/models_dump_image.json --out $T/catalog.json"
check "filter: models that take audio references" "python3 $S/catalog.py table --catalog $T/catalog.json --need audio_references | grep -q wan3_0"
check "kling has no audio references" "! python3 $S/catalog.py table --catalog $T/catalog.json --need audio_references | grep -q '^kling3_0'"
check "price book table" "python3 $S/catalog.py price-table --book $F/prices.json | grep -q minimax_h3"

echo "== plan check"
cp $X/ethan_plan.json $T/plan.json
check "example plan passes and derives jobs" "python3 $S/plan_check.py $T/plan.json --catalog $T/catalog.json --write-jobs"
check "jobs written" "python3 -c \"import json; assert len(json.load(open('$T/plan.json'))['jobs'])>=8\""
python3 $S/plan_check.py $F/coherence_plan.json --catalog $T/catalog.json > $T/coh.txt 2>&1
check "coherence: state outside the declared states is an ERROR" "grep -q 'ERROR SH01: ethan in state' $T/coh.txt"
check "coherence: asleep vs 'vigila' line is flagged" "grep -q \"dog is shown \['asleep'\] while the line says\" $T/coh.txt"
check "coherence: asleep vs role 24/7 is flagged" "grep -q \"dog's role says\" $T/coh.txt"
check "coherence: poster/logo request flagged" "grep -q \"asks for \['logo', 'poster'\]\" $T/coh.txt"
python3 - "$T" <<'PY'
import json, sys
T = sys.argv[1]
p = json.load(open(f"{T}/plan.json"))
p["shots"][0]["model"]["clip"] = "kling3_0"; p["shots"][0]["audio"] = "native"; p["shots"][0]["technique"] = "talking_native"
p["shots"][1]["model"]["clip"] = "kling3_0"; p["shots"][1]["technique"] = "talking_audio_ref"
p["shots"][2]["seconds"] = 40
p["factual"] = {"is_factual": True, "sources": []}
p["voice"]["pieces"].append({"id": "E", "text": "Una frase que ningún plano usa."})
json.dump(p, open(f"{T}/bad.json", "w"))
PY
python3 $S/plan_check.py $T/bad.json --catalog $T/catalog.json > $T/bad.txt 2>&1
check "kling speaking Spanish warned" "grep -q 'Kling speaking es' $T/bad.txt"
check "audio_ref on a model without audio inputs is an ERROR" "grep -q 'talking_audio_ref needs one of' $T/bad.txt"
check "seconds outside the model range" "grep -q 'outside minimax_h3 range' $T/bad.txt"
check "factual without sources" "grep -q 'factual plan without' $T/bad.txt"
check "orphan voice piece" "grep -q 'piece E is not played' $T/bad.txt"

echo "== estimate"
check "estimate the example" "python3 $S/estimate.py $T/plan.json --prices $F/prices.json --catalog $T/catalog.json"
check "swap for an option table" "python3 $S/estimate.py $T/plan.json --prices $F/prices.json --catalog $T/catalog.json --md --swap minimax_h3=wan3_0 | grep -q total"
check "budget caps written, phases NOT approved" "python3 $S/estimate.py $T/plan.json --prices $F/prices.json --catalog $T/catalog.json --write-budget $T/budget.json && python3 -c \"import json; b=json.load(open('$T/budget.json')); assert b['total_cap']>0 and not any(p['approved'] for p in b['phases'].values())\""
check "voice and music are priced in phase audio" "python3 $S/estimate.py $T/plan.json --prices $F/prices.json --catalog $T/catalog.json --md | grep -q '^| audio | 5 |'"
check "each phase shows the retries that fit in its cap" "python3 $S/estimate.py $T/plan.json --prices $F/prices.json --catalog $T/catalog.json --md | grep -q '1 × 10 (SH05-clip)'"
check "the budget keeps the planned spend per phase (the producer asks past it)" "python3 -c \"import json; b=json.load(open('$T/budget.json')); assert all(p['planned']<=p['cap'] for p in b['phases'].values()) and 'audio' in b['phases']\""
python3 $S/estimate.py $T/plan.json --prices $F/prices.json --swap minimax_h3=unknown_model >/dev/null 2>&1; check "a model without a quote exits 2" "[ $? = 2 ]"
check "billed seconds respect the model minimum" "python3 -c \"
import json,subprocess,sys
p={'jobs':[{'id':'x','phase':'clips','model':'minimax_h3','settings':'2K','seconds':2,'count':1}]}
json.dump(p,open('$T/min.json','w'))
o=subprocess.run([sys.executable,'$S/estimate.py','$T/min.json','--prices','$F/prices.json','--catalog','$T/catalog.json','--retry','clips=1'],capture_output=True,text=True).stdout
assert 'x 4s' in o and 'TOTAL base 8.00' in o, o\""

echo "== hybrid (web motion layer)"
check "hybrid example + motion spec pass" "python3 $S/plan_check.py $X/hybrid_plan.json --motion $X/hybrid_motion.json"
check "spec found from style.motion.spec" "python3 $S/plan_check.py $X/hybrid_plan.json"
check "web shots listed at 0 credits" "python3 $S/estimate.py $X/hybrid_plan.json --prices $F/prices.json --md | grep -q 'code-made shots at 0 credits.*SH02 (motion)'"
python3 - "$T" "$X" <<'PY'
import json, sys
T, X = sys.argv[1], sys.argv[2]
p = json.load(open(f"{X}/hybrid_plan.json")); m = json.load(open(f"{X}/hybrid_motion.json"))
p["style"]["motion"]["spec"] = "m_bad.json"
p["shots"][2]["motion_scenes"] = ["S4", "S99"]
p["shots"][4].pop("motion_scenes")
p["shots"][1]["fallback"] = "slideshow"
m["scenes"][1]["bg"] = {"type": "none"}
lay = m["scenes"][0]["layers"][0]
lay["in"] = {"type": "pop", "at": {"say": "garantía extendida"}}
m["scenes"][0]["layers"].append({"id": "x", "type": "hologram", "at": 1})
m["scenes"][0]["layers"].append({"id": "long", "type": "text", "text": "Este es un titular demasiado largo para una pantalla de reel", "at": 1})
m["theme"] = {"preset": "pastel"}
for sc in m["scenes"]:
    if sc["id"] == "S5":
        sc["layers"] = [{"id": "p5", "type": "pill", "title": "Peor si se calienta", "at": {"say": "sobre todo"}}]
    if sc["id"] in ("S3", "S7"):
        sc["layers"].append({"id": "p" + sc["id"], "type": "pill", "title": "Otra lista", "at": 1})
json.dump(p, open(f"{T}/hp.json", "w"), ensure_ascii=False); json.dump(m, open(f"{T}/m_bad.json", "w"), ensure_ascii=False)
PY
python3 $S/plan_check.py $T/hp.json > $T/hp.txt 2>&1; check "broken hybrid plan exits 1" "[ $? = 1 ]"
check "scene missing from motion.json" "grep -q 'motion scene S99 is not in motion.json' $T/hp.txt"
check "motion shot without scenes" "grep -q 'technique motion needs' $T/hp.txt"
check "unknown fallback technique" "grep -q 'fallback «slideshow»' $T/hp.txt"
check "anchor not spoken in the script" "grep -q 'anchor «garantía extendida» is not in the script' $T/hp.txt"
check "web scene without background warned (black)" "grep -q 'the picture would be black' $T/hp.txt"
check "unknown layer type" "grep -q 'unknown layer type «hologram»' $T/hp.txt"
check "long headline warned" "grep -q 'headline of 11 words' $T/hp.txt"
check "unknown palette preset" "grep -q 'unknown preset «pastel»' $T/hp.txt"
check "no drawn scene is warned" "grep -q 'draws its idea' $T/hp.txt"
check "pills on most screens are warned" "grep -q 'pills in 5 scenes' $T/hp.txt"

echo "== script check"
check "example script passes" "python3 $S/script_check.py $X/ethan_plan.json"
printf 'Ethan llevaba tres noches sin\n\nnadie le creía.\n' > $T/frag.txt
python3 $S/script_check.py $T/frag.txt --lang es > $T/frag.out 2>&1; check "a fragment is an ERROR" "[ $? = 1 ] && grep -q 'not a complete sentence' $T/frag.out"
printf 'Sumérgete en el mundo actual de la tecnología.\n' > $T/tell.txt
check "AI tells flagged" "python3 $S/script_check.py $T/tell.txt --lang es | grep -q 'sounds AI-written'"
python3 - "$T" <<'PY'
import sys; T=sys.argv[1]
open(f"{T}/long.txt","w").write(" ".join(["Esta es una frase bastante larga para el video."]*12))
PY
python3 $S/script_check.py $T/long.txt --lang es --duration 15 >/dev/null 2>&1; check "script longer than the video is an ERROR" "[ $? = 1 ]"

echo "== cast"
check "example cast passes" "python3 $S/cast_prompt.py $X/ethan_cast.json"
check "casting prompt keeps the lab wording" "python3 $S/cast_prompt.py $X/ethan_cast.json | grep -q 'Medium close-up of the patient, Ethan, a man in his early thirties, ordinary and tired'"
python3 - "$T" <<'PY'
import json, sys; T=sys.argv[1]
a={"id":"a","name":"A","person":"a man","age":"early thirties","anchors":{"hair":"short dark brown hair","facial_hair":"light stubble","build":"slim"}}
b=dict(a, id="b", name="B")
json.dump({"characters":[a,b],"scenes":[["a","b"]]},open(f"{T}/clones.json","w"))
PY
python3 $S/cast_prompt.py $T/clones.json >/dev/null 2>&1; check "two look-alikes in one scene are refused" "[ $? = 1 ]"
check "carry prompt never re-describes the face" "! python3 $S/cast_prompt.py $X/ethan_cast.json --json | python3 -c \"import json,sys; d=json.load(sys.stdin); print(d['prompts']['ethan']['carry_street'])\" | grep -q 'dark circles'"

echo; echo "passed $PASS, failed $FAIL"; [ $FAIL = 0 ]
