#!/usr/bin/env bash
# Regression test of the production scripts on synthetic media: no credits, no network, about 1 minute.
#   bash tests/run_tests.sh            (from the skill folder or anywhere)
set -uo pipefail
# Windows (Git Bash): Python may be "python", native tools print \r\n, and Python needs C:/… paths.
if ! command python3 -c "" >/dev/null 2>&1; then python3() { python "$@" | tr -d '\r'; }
elif [ "${OS:-}" = Windows_NT ]; then python3() { command python3 "$@" | tr -d '\r'; }; fi
[ "${OS:-}" = Windows_NT ] && ffprobe() { command ffprobe "$@" | tr -d '\r'; }
[ "${OS:-}" = Windows_NT ] && export PYTHONUTF8=1
winpath() { if command -v cygpath >/dev/null 2>&1; then cygpath -m "$1"; else printf '%s' "$1"; fi; }
HERE="$(winpath "$(cd "$(dirname "$0")" && pwd)")"; S="$HERE/../scripts"
T="$(winpath "$(mktemp -d)")"; trap 'rm -rf "$T"' EXIT
PASS=0; FAIL=0
ok()   { echo "  ok   $1"; PASS=$((PASS+1)); }
bad()  { echo "  FAIL $1"; FAIL=$((FAIL+1)); }
check(){ if eval "$2" >/dev/null 2>&1; then ok "$1"; else bad "$1"; fi; }

echo "== fixture"; python3 "$HERE/make_fixture.py" "$T" >/dev/null || { echo "fixture failed"; exit 1; }
cd "$T"

echo "== ledger (spend gate)"
L="python3 $S/ledger.py --project $T"
$L init --total 20 --phase clips:10 --phase frames:5 >/dev/null
$L check --phase clips --item SH01 --model m --settings s --est 4 >/dev/null 2>&1; check "unapproved phase is BLOCKED (exit 2)" "[ $? = 2 ]"
$L approve clips >/dev/null
check "approved phase passes" "$L check --phase clips --item SH01 --model m --settings s --est 4"
$L record --id 1 --status ok --cost 4 >/dev/null
$L check --phase clips --item SH02 --model m --settings s --est 4.5 >/dev/null 2>&1; check "warn threshold asks the user (exit 3)" "[ $? = 3 ]"
$L check --phase clips --item SH02 --model m --settings s --est 7 --ok-over-warn >/dev/null 2>&1; check "phase cap blocks (exit 2)" "[ $? = 2 ]"
$L record --id 2 --status refunded --cost 0 >/dev/null 2>&1
check "reconcile matches the balance delta" "$L reconcile --balance-start 100 --balance-now 96"

mkdir -p lp && python3 -c "import json; json.dump({'total_cap': 40, 'warn': 0.8, 'max_attempts': 2, 'phases': {'clips': {'cap': 30, 'planned': 20, 'approved': True}}}, open('lp/budget.json','w'))"
LP="python3 $S/ledger.py --project $T/lp"
check "the planned spend passes without asking (no 80 % nag)" "$LP check --phase clips --item A --model m --settings s --est 20"
$LP record --id 1 --status ok --cost 20 >/dev/null
$LP check --phase clips --item B --model m --settings s --est 6 >/dev/null 2>&1; check "past the planned spend asks the user (exit 3)" "[ $? = 3 ]"
check "init keeps the planner's budget and adds a missing phase" "$LP init --phase fix:5 && python3 -c \"import json; b=json.load(open('lp/budget.json')); assert b['total_cap']==45 and b['phases']['clips']['cap']==30 and not b['phases']['fix']['approved']\""

echo "== timeline (cuts between words, pieces whole)"
python3 $S/timeline.py plan.json voice/words.json --out timeline.json >/dev/null; check "timeline solves" "[ $? = 0 ]"
check "no cut inside a word" "python3 -c \"
import json; t=json.load(open('timeline.json'))
assert not any(w['f0']+.5<s['f0']<w['f1']-.5 for s in t['shots'][1:] for w in t['words'])\""
check "shots tile the timeline exactly" "python3 -c \"
import json; t=json.load(open('timeline.json')); s=t['shots']
assert s[0]['f0']==0 and s[-1]['f1']==t['total_frames'] and all(a['f1']==b['f0'] for a,b in zip(s,s[1:]))\""

echo "== assemble (frame-exact, on twos, still with zoom)"
check "assemble" "python3 $S/assemble.py timeline.json edl.json base.mp4"
check "frame count = timeline" "[ \$(ffprobe -v error -count_frames -select_streams v:0 -show_entries stream=nb_read_frames -of csv=p=0 base.mp4) = \$(python3 -c \"import json;print(json.load(open('timeline.json'))['total_frames'])\") ]"

echo "== captions (safe zone, faces)"
python3 -c "
import json
fr=[{'t':round(i*0.2,2),'faces':([[0.30,0.62,0.70,0.80]] if 3.6<=i*0.2<=7.0 else [])} for i in range(60)]
json.dump({'fps':5,'frames':fr},open('faces.json','w'))"
check "captions inside the safe zone and off faces" "python3 $S/captions.py timeline.json --out captions.ass --plan plan.json --faces faces.json"
check "groups under a face moved up" "python3 -c \"
import json; b=json.load(open('captions.boxes.json'))['events']; assert any(e.get('moved_for_face') for e in b)\""
check "recreation label present" "grep -q 'Recreación con IA' captions.ass"
python3 -c "
import json
fr=[{'t':round(i*0.2,2),'faces':[[0.0,0.0,1.0,1.0]]} for i in range(60)]
json.dump({'fps':5,'frames':fr},open('faces_full.json','w'))"
python3 $S/captions.py timeline.json --out c2.ass --plan plan.json --faces faces_full.json >/dev/null 2>&1; check "a face everywhere is reported (exit 1)" "[ $? = 1 ]"

echo "== overlay, mix, master, final QC"
check "overlay (captions + logo)" "python3 $S/overlay.py base.mp4 picture.mp4 --ass captions.ass --plan plan.json"
check "mix with ducking and sfx" "python3 $S/mix.py timeline.json --out-dir audio --plan plan.json --music assets/music.wav"
check "music is ducked under the voice" "python3 -c \"
import subprocess, numpy as np, json
ld=lambda p: np.frombuffer(subprocess.run(['ffmpeg','-v','error','-i',p,'-ac','1','-ar','48000','-f','f32le','-'],capture_output=True).stdout,np.float32)
m=ld('audio/music.wav'); t=json.load(open('timeline.json'))
p=t['pieces'][1]; a=int((p['speech_f0']/30+0.3)*48000); r=lambda x: np.sqrt(np.mean(x**2))
loud=max(r(m[i:i+4800]) for i in range(0, len(m)-int(1.6*48000), 2400))
assert r(m[a:a+4800]) < 0.6*loud\""
check "master hits -14 LUFS on the AAC" "python3 $S/master.py picture.mp4 audio/mix.wav final.mp4"
check "final QC passes" "python3 $S/final_qc.py final.mp4 --timeline timeline.json --captions captions.boxes.json --faces faces.json --layers picture.layers.json --out-dir qc_final --md REPORT.md"

echo "== clip QC (pop vs cut)"
check "glitch frame = pop, bars = cut" "python3 -c \"
import json,subprocess,sys
d=json.loads(subprocess.run([sys.executable,'$S/clip_qc.py','clips/glitch.mp4','--out','qc'],capture_output=True,text=True).stdout)
assert d['pops_s']==[1.0] and len(d['cuts_s'])==1 and abs(d['cuts_s'][0]-2.06)<0.06, d\""

ffmpeg -v error -f lavfi -i "color=c=0x406080:s=270x480:r=30:d=3" -vf "drawbox=x=60+t*8:y=200:w=60:h=80:color=white@0.9:t=fill" -pix_fmt yuv420p clips/slowcam.mp4
ffmpeg -v error -f lavfi -i "testsrc2=s=270x480:r=30:d=3" -vf "fps=15,fps=30" -pix_fmt yuv420p clips/twos.mp4
check "slow motion from a static camera is not 'stuttering'" "! python3 $S/clip_qc.py clips/slowcam.mp4 --out qc | grep -q 'held frames'"
check "a clip on twos is reported as held frames" "python3 $S/clip_qc.py clips/twos.mp4 --out qc | grep -q 'held frames'"
echo "== speech normalisation"
check "digits equal spelled numbers" "python3 -c \"
import sys; sys.path.insert(0,'$S'); import speech_check as s
assert s.wer(s.norm('Son las siete y media'), s.norm('son las 7 y media'))[0]==0\""

echo "== speech benign differences"
check "spelling, liaison and merged letters are not errors" "python3 -c \"
import sys; sys.path.insert(0,'$S'); import speech_check as s
for a,b in [('Mismo kilometraje.','mismo quilometraje'),('los próximos videos','los próximos vídeos'),('Tienes 6 millones','tiene 6 millones'),('del auto B no','del autobén no')]:
    assert s.wer(s.norm(a), s.norm(b))[0]==0, (a,b)
assert s.wer(s.norm('Tienes 6 millones'), s.norm('tienen 6 millones'))[0]>0\""

echo "== one take of the whole script, split into pieces"
mkdir -p vs && python3 - <<'PY2'
import json
json.dump({"voice": {"pieces": [{"id": "P1", "text": "Usa USB hoy.", "tts_text": "Usa u-ese-be hoy."},
                                {"id": "P2", "text": "Sobre treinta y cinco grados."}]}}, open("vs/plan.json", "w"))
json.dump([{"w": "Usa", "start": 0.30, "end": 0.55}, {"w": "USB", "start": 0.60, "end": 1.20}, {"w": "hoy.", "start": 1.25, "end": 1.60},
           {"w": "Sobre", "start": 2.40, "end": 2.75}, {"w": "35", "start": 2.80, "end": 3.60}, {"w": "grados.", "start": 3.65, "end": 4.20}],
          open("vs/heard.json", "w"))
PY2
ffmpeg -v error -f lavfi -i "sine=f=220:d=5" vs/full.wav
check "the text to record uses tts_text" "python3 $S/voice.py text vs/plan.json | grep -q 'Usa u-ese-be hoy. Sobre treinta'"
check "split: one file per piece, cut in the silence, written spelling" "python3 $S/voice.py split vs/full.wav vs/plan.json vs/out --heard vs/heard.json && python3 -c \"
import json; w={p['id']: p['words'] for p in json.load(open('vs/out/words.json'))}
assert [x['w'] for x in w['P1']]==['Usa','USB','hoy.'] and abs(w['P1'][0]['start']-0.25)<0.01 and abs(w['P2'][0]['start']-0.40)<0.01
assert len(w['P2'])==5, w\""
printf '[{"w":"Usa","start":0.3,"end":0.5},{"w":"nada","start":0.6,"end":1.0}]' > vs/wrong.json
check "a take that does not say the script is refused" "! python3 $S/voice.py split vs/full.wav vs/plan.json vs/out2 --heard vs/wrong.json"
check "sfx kit: 8 sounds and a map cues_to_sfx reads" "python3 $S/sfx_kit.py kit && [ \$(ls kit/*.wav | wc -l) = 8 ] && python3 -c \"import json; m=json.load(open('kit/sfx_map.json')); assert set(m)>={'whoosh','impact','pop','count'}\""

echo "== motion graphics (web layer)"
if node -e "require('playwright')" >/dev/null 2>&1; then
  python3 "$HERE/motion_fixture.py" "$T/m" >/dev/null
  MR="node $S/motion/motion_render.js"
  check "check passes on a good spec" "$MR m/motion_ok.json --timeline m/timeline_m.json --check --report m/ok"
  check "an anchor the voice never says is an ERROR" "! $MR m/motion_bad_anchor.json --timeline m/timeline_m.json --check --report m/bad && grep -q 'is not spoken' m/bad.qc.json"
  check "overlapping texts are an ERROR" "! $MR m/motion_overlap.json --timeline m/timeline_m.json --check --report m/ov && grep -q 'texts overlap' m/ov.qc.json"
  check "a whip entrance never leaves the screen empty" "! grep -q 'partly empty' m/ok.qc.json"
  check "a transition that pushes the picture out of frame is an ERROR" "! $MR m/motion_slow_whip.json --timeline m/timeline_m.json --check --report m/sw && grep -q 'partly empty' m/sw.qc.json"
  check "captions move off a face (--faces)" "$MR m/motion_ok.json --timeline m/timeline_m.json --check --faces m/faces_m.json --report m/fc && python3 -c \"
import json; s=json.load(open('m/fc.boxes.json'))['samples']
c=[b for x in s for b in x['boxes'] if b['kind']=='caption']
assert c and all(b['y1']<=0.40 or b['y0']>=0.70 for b in c), c[:2]\""
  check "the stamp's slam becomes an impact cue on its word" "python3 -c \"
import json; c=json.load(open('m/ok.cues.json'))['cues']; w=json.load(open('m/timeline_m.json'))['words']
f=[x['f0'] for x in w if x['w']=='verifica'][0]/30
assert any(x['kind']=='impact' and f<=x['t']<=f+0.4 for x in c), c\""
  check "transparent render has exact frames and alpha" "$MR m/motion_ok.json --timeline m/timeline_m.json --out m/ov.mov --frames 0-29 --workers 2 && [ \$(ffprobe -v error -count_frames -select_streams v:0 -show_entries stream=nb_read_frames,pix_fmt -of csv=p=0 m/ov.mov | tr -d '\n') = 'rgba,30' -o \$(ffprobe -v error -count_frames -select_streams v:0 -show_entries stream=nb_read_frames -of csv=p=0 m/ov.mov) = 30 ]"
  check "same frame, same pixels in any order (±3 levels of GPU blur rounding)" "$MR m/motion_ok.json --timeline m/timeline_m.json --stills 75 --stills-dir m/a --report m/r1 && $MR m/motion_ok.json --timeline m/timeline_m.json --stills 40,75 --stills-dir m/b --report m/r2 && python3 -c \"
import numpy as np; from PIL import Image
a,b=[np.asarray(Image.open(f'm/{d}/f00075.png')).astype(int) for d in 'ab']
assert np.abs(a-b).max()<=3\""
  check "composite over a colour plate" "$MR m/motion_ok.json --timeline m/timeline_m.json --composite m/pic.mp4 --workers 2 && [ \$(ffprobe -v error -count_frames -select_streams v:0 -show_entries stream=nb_read_frames -of csv=p=0 m/pic.mp4) = 120 ]"
  check "svg tracks and a script layer pass the check" "$MR m/motion_art.json --timeline m/timeline_m.json --check --report m/art"
  check "svg colour follows the voice and the palette" "$MR m/motion_art.json --timeline m/timeline_m.json --stills 50 --stills-dir m/art --report m/art2 && python3 -c \"
from PIL import Image; r,g,b=Image.open('m/art/f00050.png').convert('RGB').getpixel((200,520)); assert r>200 and g<120, (r,g,b)\""
  check "an svg track that matches nothing is an ERROR" "! $MR m/motion_art_nomatch.json --timeline m/timeline_m.json --check --report m/an && grep -q 'matches nothing' m/an.qc.json"
  check "Math.random in a script is an ERROR (frames must be exact)" "! $MR m/motion_art_random.json --timeline m/timeline_m.json --check --report m/ar && grep -q 'not frame-exact' m/ar.qc.json"
  check "a render stopped by an ERROR leaves no older file behind" "! $MR m/motion_overlap.json --timeline m/timeline_m.json --composite m/pic.mp4 --report m/ov2 && [ ! -e m/pic.mp4 ]"
  ffmpeg -v error -f lavfi -i "sine=f=800:d=0.4" m/sfx.wav
  check "cues become mix.py sfx" "python3 $S/cues_to_sfx.py m/ok.cues.json --map m/sfx_map_m.json --out m/sfx.json && python3 -c \"import json; assert len(json.load(open('m/sfx.json')))>=2\""
else
  echo "  skip motion tests (node + playwright not installed)"
fi

echo; echo "passed $PASS, failed $FAIL"; [ $FAIL = 0 ]
