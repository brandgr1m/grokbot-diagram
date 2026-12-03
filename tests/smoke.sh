#!/usr/bin/env bash
# Smoke test: run after setup.sh. Exercises the example render, discover.py on a fake
# box, --public, and spec validation. Prints "SMOKE OK" when everything passes.
# Outputs land in out/smoke/ so you can look at them.
set -euo pipefail
cd "$(dirname "$0")/.."
VPY="${VPY:-.venv/bin/python}"   # override to test without the venv
OUT=out/smoke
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
"$VPY" - "$FAKE" <<'EOF'
import json, pathlib, sys
from PIL import Image, ImageDraw
root = pathlib.Path(sys.argv[1])
bots = [("f0000001-0000-4000-8000-000000000001", "Orchestrator", (0, 0, 0)),
        ("f0000002-0000-4000-8000-000000000002", "Flight Agent", (28, 195, 176)),
        ("f0000003-0000-4000-8000-000000000003", "Mystery Helper", (169, 126, 254))]
for aid, name, rgb in bots:
    d = root / "agents" / aid; d.mkdir(parents=True)
    (d / "profile.json").write_text(json.dumps({"name": name}))
    im = Image.new("RGBA", (512, 512), (0, 0, 0, 0)); dr = ImageDraw.Draw(im)
    dr.ellipse((60, 60, 452, 452), fill=rgb + (255,))
    dr.ellipse((170, 200, 230, 260), fill=(0, 0, 0, 0)); dr.ellipse((282, 200, 342, 260), fill=(0, 0, 0, 0))
    (root / "avatars").mkdir(exist_ok=True); im.save(root / "avatars" / f"{aid}.png")
EOF
export GROKBOT_AGENTS_DIR="$FAKE/agents"
"$VPY" discover.py --date 2026-03-02 --out "$OUT/disc.json" | tee "$OUT/disc.log"
grep -q "hub found, 2 bots" "$OUT/disc.log" || fail "discover did not find the hub and 2 bots"
grep -q "flight .*\[plane\]" "$OUT/disc.log" || fail "icon guess for Flight Agent was not 'plane'"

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
unset GROKBOT_AGENTS_DIR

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
