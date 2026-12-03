#!/usr/bin/env bash
# Smoke test: run after setup.sh. Exercises the example render, discover.py on a fake
# box, --public, and spec validation. Prints "SMOKE OK" when everything passes.
# Outputs land in out/smoke/ so you can look at them.
set -euo pipefail
cd "$(dirname "$0")/.."
VPY="${VPY:-.venv/bin/python}"   # override to test without the venv
OUT=out/smoke
export GROKBOT_AVATAR_CACHE=""   # keep test bots out of a real box's shared avatar store
rm -rf "$OUT"; mkdir -p "$OUT"
fail() { echo "SMOKE FAILED: $*"; exit 1; }
step() { echo; echo "== $*"; }

step "example render with avatars (light + dark)"
"$VPY" make_diagram.py examples/example.json "$OUT/example.png" --avatars examples/avatars | tee "$OUT/example.log"
[ -s "$OUT/example.png" ] || fail "example.png missing"
[ -s "$OUT/example-dark.png" ] || fail "example-dark.png missing"
[ -s "$OUT/example.html" ] || fail "example.html missing"
n=$(grep -c "^avatar .* stencil " "$OUT/example.log" || true)
[ "$n" -eq 8 ] || fail "expected 8 stencil avatars (7 bots + hub), got $n"
grep -q "^avatar hub .*black (inverted)" "$OUT/example.log" || fail "hub avatar was not inverted to off-white"

step "PNG size"
"$VPY" - "$OUT/example.png" <<'EOF'
import sys
from PIL import Image
w, h = Image.open(sys.argv[1]).size
print(f"{w}x{h}")
assert w == 1600, f"expected 1600px wide, got {w}"
assert 1500 < h < 3500, f"unexpected height {h}"
EOF

step "discover.py on a fake box"
FAKE="$OUT/box"
"$VPY" tests/make_fake_box.py "$FAKE" --exports
export GROKBOT_AGENTS_DIR="$FAKE/agents"
"$VPY" discover.py --date 2026-03-02 --out "$OUT/disc.json" | tee "$OUT/disc.log"
grep -q "hub found, 6 bots" "$OUT/disc.log" || fail "discover did not find the hub and 6 bots"
grep -q "flight .*\[plane\]" "$OUT/disc.log" || fail "icon guess for Flight Agent was not 'plane'"

step "an all-idle spec straight from discover.py renders, with a warning"
"$VPY" make_diagram.py "$OUT/disc.json" "$OUT/idle.png" --no-dark --avatars "$FAKE/avatars" >"$OUT/idle.log" 2>&1 \
  || { tail -5 "$OUT/idle.log"; fail "all-idle render failed"; }
grep -q "every bot is idle" "$OUT/idle.log" || fail "no warning for an all-idle spec"

step "fill the discovered spec and render with --public"
"$VPY" - "$OUT/disc.json" <<'EOF'
import json, sys
p = sys.argv[1]; s = json.load(open(p, encoding="utf-8"))
b = s["bots"][0]
b.update(idle=False, lines=["Watched fares to Lisbon: no drop"], services=["google"], role="trips")
s["handoffs"] = [{"from": "hub", "to": b["id"], "label": "fare watch"}]
s["redact"]["text"] = {"Watched fares to Lisbon: no drop": "Watched fares: no drop"}
json.dump(s, open(p, "w", encoding="utf-8"), indent=1)
EOF
"$VPY" make_diagram.py "$OUT/disc.json" "$OUT/disc-public.png" --public --no-dark --avatars "$FAKE/avatars"
[ -s "$OUT/disc-public.png" ] || fail "public render missing"
grep -q "Watched fares: no drop" "$OUT/disc-public.html" || fail "--public did not apply the redact text"
if grep -q "Lisbon" "$OUT/disc-public.html"; then fail "--public left the private wording in"; fi

step "stand-ins when there are no avatar exports"
"$VPY" - <<'EOF'
import json, pathlib
shapes = json.load(open("avatar_marks.json", encoding="utf-8"))["shapes"]
missing = [s for s in shapes if not pathlib.Path(f"avatar_shapes/{s}.png").exists()]
assert not missing, f"no app outline for shapes: {missing}"
print("outlines for", len(shapes), "shapes")
EOF
"$VPY" make_diagram.py "$OUT/disc.json" "$OUT/standin.png" --no-dark --keep-html --avatars "$OUT/no-exports" 2>&1 | tee "$OUT/standin.log"
n=$(grep -c "^avatar .* standin " "$OUT/standin.log" || true)
[ "$n" -eq 7 ] || fail "expected 7 stand-ins built from the app's outlines (6 bots + hub), got $n"
grep -q "^avatar xgrowth .*no avatarShape and avatarColor in profile, picked" "$OUT/standin.log" || fail "a bot with no avatarShape did not get a look picked from its id"
grep -q "^    X Growth  f0000007" "$OUT/standin.log" || fail "the renderer did not list the bot whose avatar is a guess"
grep -q "^avatar xgrowth .*picked" "$OUT/standin.log" || fail "a bot with no avatarColor did not get a colour picked from its id"
grep -q "Nothing waiting on" "$OUT/standin.html" || fail "the empty waiting panel is not the compact one"
if ls "$OUT/standin.work/icons/"av-*.svg >/dev/null 2>&1; then fail "a stand-in fell back to a drawn SVG instead of the app's outline"; fi

step "contact sheet shows stand-ins, not black tiles"
"$VPY" - "$OUT" <<'EOF'
import pathlib, sys
import avatars as A
out = pathlib.Path(sys.argv[1])
A.AVATARS_DIR = out / "no-exports"
A.contact_sheet(out / "sheet.png")
from PIL import Image
im = Image.open(out / "sheet.png").convert("RGB")
cell, gap, label_h, top, cols = 200, 28, 72, 92, 4
dark = []
for i, (aid, name) in enumerate(A.list_agents()):
    row, col = divmod(i, cols)
    x = gap + col * (cell + gap) + cell // 2
    y = top + gap + row * (cell + label_h + gap) + int(cell * 0.68)
    if sum(im.getpixel((x, y))) < 120:
        dark.append(name)
assert not dark, f"black tiles on the contact sheet: {dark}"
print("sheet ok")
EOF
unset GROKBOT_AGENTS_DIR

step "collected avatars survive a fresh clone (shared avatar store)"
export GROKBOT_AGENTS_DIR="$FAKE/agents" GROKBOT_AVATAR_CACHE="$OUT/cache"
"$VPY" avatars.py --check | tee "$OUT/check-before.log"
grep -q "f0000007-0000-4000-8000-000000000007  X Growth" "$OUT/check-before.log" || fail "avatars.py --check did not list the bot that needs collecting"
"$VPY" make_diagram.py "$OUT/disc.json" "$OUT/cache-a.png" --no-dark --avatars "$FAKE/avatars" >"$OUT/cache-a.log" 2>&1   || { tail -3 "$OUT/cache-a.log"; fail "render that fills the avatar store failed"; }
n=$(ls "$OUT/cache/"*.png 2>/dev/null | wc -l)
[ "$n" -eq 7 ] || fail "expected 7 avatars saved to the shared store, got $n"
mkdir -p "$OUT/fresh-clone-avatars"
"$VPY" make_diagram.py "$OUT/disc.json" "$OUT/cache-b.png" --no-dark --avatars "$OUT/fresh-clone-avatars" >"$OUT/cache-b.log" 2>&1   || { tail -3 "$OUT/cache-b.log"; fail "render from the avatar store failed"; }
"$VPY" avatars.py --check | grep -q "all avatars covered" || fail "avatars.py --check still lists bots after their avatars were collected"
n=$(grep -c "^avatar .* stencil " "$OUT/cache-b.log" || true)
[ "$n" -eq 7 ] || fail "a fresh clone didn't use the shared avatar store (got $n real avatars, want 7)"
"$VPY" make_diagram.py examples/example.json "$OUT/cache-c.png" --no-dark --avatars examples/avatars >/dev/null 2>&1
n=$(ls "$OUT/cache/"*.png 2>/dev/null | wc -l)
[ "$n" -eq 7 ] || fail "the made-up example's avatars leaked into the shared store ($n files)"
unset GROKBOT_AGENTS_DIR
export GROKBOT_AVATAR_CACHE=""

step "two renders at the same time don't clobber each other's avatars"
"$VPY" make_diagram.py examples/example.json "$OUT/par-a.png" --no-dark --avatars examples/avatars >"$OUT/par-a.log" 2>&1 &
pa=$!
"$VPY" make_diagram.py examples/example.json "$OUT/par-b.png" --no-dark --avatars examples/avatars >"$OUT/par-b.log" 2>&1 &
pb=$!
wait $pa || { tail -3 "$OUT/par-a.log"; fail "parallel render A failed"; }
wait $pb || { tail -3 "$OUT/par-b.log"; fail "parallel render B failed"; }
[ -s "$OUT/par-a.png" ] && [ -s "$OUT/par-b.png" ] || fail "a parallel render left no PNG"

step "spec validation rejects a bot that is in no group"
"$VPY" - "$OUT/bad.json" <<'EOF'
import json, sys
s = json.load(open("examples/example.json", encoding="utf-8"))
s["groups"][0]["bots"].remove("errands")
json.dump(s, open(sys.argv[1], "w", encoding="utf-8"))
EOF
if "$VPY" make_diagram.py "$OUT/bad.json" "$OUT/bad.png" --no-dark >"$OUT/bad.log" 2>&1; then
  fail "a bot outside every group was accepted"
fi
grep -q "bots not in any group" "$OUT/bad.log" || fail "wrong error for an ungrouped bot: $(tail -1 "$OUT/bad.log")"

echo
echo "SMOKE OK"
