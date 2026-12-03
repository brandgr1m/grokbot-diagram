#!/usr/bin/env python3
"""Daily bot-activity diagram: JSON -> HTML -> PNG. Forked from caru-ini/stack-diagram
(https://github.com/caru-ini/stack-diagram, MIT): built on its CSS tokens,
build.py (inline fonts/icons) and render_png.py (headless Chromium).

  .venv/bin/python make_diagram.py out/today.json out/today.png [--no-dark] [--keep-html]
  .venv/bin/python make_diagram.py out/today.json out/today-public.png --public

Pipeline: spec -> flow-layout HTML (cards/groups) -> Chromium measures boxes -> orthogonal edge
paths computed from the measured boxes -> final self-contained HTML (skill/scripts/build.py inlines
fonts+icons) -> PNG(s) via skill/scripts/render_png.py. Nothing is published or uploaded.
"""
import argparse, base64, copy, html, json, pathlib, subprocess, sys, tempfile
import avatars as AVM
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parent
SKILL = ROOT / "skill"
ICONS = ROOT / "icons"
CANVAS_W = 920          # css px; PNG scale is chosen so the PNG is <= 1600px wide
PAGE_PAD = 24
MAX_PNG_W = 1600
LABEL_CHAR_W = 8.7      # css px per character of an edge label (13.5px mono + 0.04em tracking)
esc = html.escape

def generalize_public(spec):
    """--public: apply the spec's own "redact" map before drawing.

    "redact": {
      "text":     {"exact line as written": "safer public wording", ...},
      "services": {"<bot id>": ["home"], ...}      # replace a bot's logos
      "drop_services": true                       # optional: no logos at all
    }
    Lines are matched exactly; anything not listed is kept as written.
    """
    spec = copy.deepcopy(spec)
    red = spec.get("redact") or {}
    text, svcs = red.get("text") or {}, red.get("services") or {}
    for b in spec["bots"]:
        if red.get("drop_services"):
            b["services"] = []
        if b["id"] in svcs:
            b["services"] = list(svcs[b["id"]])
        for key in ("lines", "waiting"):
            if b.get(key):
                b[key] = [text.get(x, x) for x in b[key]]
    for k in ("lede", "title", "foot"):
        if isinstance(spec.get(k), str):
            spec[k] = text.get(spec[k], spec[k])
    return spec

def short_name(name):
    return name.replace(" Agent", "").replace("Agent", "").strip() or name

# ---------------------------------------------------------------- icons
def ensure_icons(spec):
    """Every icon name used must exist in icons/. Missing ones are fetched via spec['icons'] (name -> fetch spec)."""
    used = {"user", "orch", "bot", "hourglass", "check"}
    for b in spec["bots"]:
        used.add(b.get("icon", "bot")); used.update(b.get("services", []))
    for g in spec["groups"]:
        used.add(g.get("icon", "bot"))
    used.add(spec.get("hub", {}).get("icon", "orch"))
    have = {p.stem for p in ICONS.glob("*") if p.suffix in (".svg", ".png", ".webp")}
    wanted = {n: s for n, s in spec.get("icons", {}).items() if n in used and n not in have}
    if wanted:
        # spec value is a fetch_icons slug tail, e.g. "google-sheets" or "lucide/heart"
        args = [f"{n}:{s}" for n, s in wanted.items()]
        subprocess.run([sys.executable, str(SKILL / "scripts/fetch_icons.py"), str(ICONS), *args])
        have = {p.stem for p in ICONS.glob("*") if p.suffix in (".svg", ".png", ".webp")}
    for n in used - have:
        print(f"warning: icon '{n}' missing, using generic 'bot'", file=sys.stderr)
    return {n: (n if n in have else "bot") for n in used}

# ---------------------------------------------------------------- html
def build_html(spec, icon, edges_svg="", height=None):
    bots = {b["id"]: b for b in spec["bots"]}
    hub = spec.get("hub", {})
    groups = spec["groups"]
    ic = lambda n: f"%%ICON_{icon.get(n, 'bot')}%%"
    # which adjacent card pairs get a bot->bot arrow (they need extra gap)
    bot_edges = [h for h in spec.get("handoffs", []) if h["from"] != "hub" and h["to"] != "hub"]
    pairs = set()
    for g in groups:
        act = [i for i in g["bots"] if is_active(bots[i])]
        for a, b in zip(act, act[1:]):
            if any({h["from"], h["to"]} == {a, b} for h in bot_edges): pairs.add(b)

    waiting = [(b, w) for g in groups for i in g["bots"] for b in [bots[i]] for w in b.get("waiting", [])]
    if waiting:
        items = "".join(f'<div class="witem"><img src="{ic("hourglass")}" alt=""><span><b>{esc(b["name"])}</b> · {esc(w)}</span></div>' for b, w in waiting)
        wp = (f'<div class="grp waiting" id="waitpanel"><div class="g-label"><img src="{ic("hourglass")}" alt="">'
              f'Waiting on {esc(spec.get("user", {}).get("name", "you"))}<span class="g-count">{len(waiting)}</span></div>{items}</div>')
    else:
        who = spec.get("user", {}).get("name", "you")
        who = "you" if who.lower() in {"me", "you"} else who
        wp = (f'<div class="grp waiting empty" id="waitpanel"><div class="g-label">'
              f'<img src="{ic("check")}" alt="">Nothing waiting on {esc(who)}</div></div>')

    gh = ""
    for gi, g in enumerate(groups, 1):
        cards, chips = "", ""
        for i in g["bots"]:
            b = bots[i]
            if is_active(b):
                lines = "".join(f"<li>{esc(l)}</li>" for l in b.get("lines", []))
                svc = "".join(f'<img src="{ic(s)}" alt="">' for s in b.get("services", []))
                pill = ""
                if b.get("waiting"):
                    n = len(b["waiting"])
                    pill = f'<div class="pill"><img src="{ic("hourglass")}" alt="">waiting on you{" ×%d" % n if n > 1 else ""}</div>'
                cls = "card gapbig" if i in pairs else "card"
                av = AV.get(i)
                tile = (f'<div class="tile avatar"><img src="%%ICON_{av["icon"]}%%" alt=""></div>' if av and av["icon"]
                        else f'<div class="tile"><img src="{ic(b.get("icon", "bot"))}" alt=""></div>')
                acc = f' style="--av:{av.get("accent") or av["color"]}"' if av and (av.get("accent") or av.get("color")) else ""
                if acc: cls += " avc"
                cards += (f'<div class="{cls}" id="bot-{i}"{acc}>{tile}'
                          f'<div class="body"><div class="ctop"><span class="cname">{esc(b["name"])}</span>'
                          f'<span class="crole">{esc(b.get("role", ""))}</span><span class="svc">{svc}</span></div>'
                          f'<ul>{lines}</ul>{pill}</div></div>')
            else:
                av = AV.get(i)
                chipimg = f"%%ICON_{av['icon']}%%" if av and av["icon"] else ic(b.get("icon", "bot"))
                avcls = ' class="av"' if av and av.get("icon") else ""
                svc = "".join(f'<img src="{ic(s)}" alt="">' for s in b.get("services", []))
                chips += (f'<div class="chip" id="bot-{i}"><img src="{chipimg}" alt=""{avcls}>'
                          f'<span class="cname">{esc(b["name"])}</span><span class="crole">no activity</span>'
                          f'<span class="svc">{svc}</span></div>')
        glabel = f'<img src="{ic(g.get("icon", "bot"))}" alt="">{esc(g["label"])}'
        gh += (f'<div class="grp {g.get("palette", "blue")}" id="grp-{g["id"]}"><div class="g-label">'
               f'{glabel}</div>'
               f'{f"<div class=cards style=gap:14px>{cards}</div>" if cards else ""}'
               f'{f"<div class=chips>{chips}</div>" if chips else ""}</div>')

    hav = AV.get("hub")
    hubtile = (f'<div class="tile hub avatar"><img src="%%ICON_{hav["icon"]}%%" alt=""></div>' if hav and hav["icon"]
               else f'<div class="tile hub"><img src="{ic(hub.get("icon", "orch"))}" alt=""></div>')
    user = spec.get("user", {"name": "you"})
    left = (f'<div class="node" id="user"><div class="tile"><img src="{ic("user")}" alt=""></div>'
            f'<div class="name"><span>{esc(user["name"])}</span></div><div class="role"><span>{esc(user.get("role", "owner"))}</span></div></div>'
            f'<div class="node" id="hub">{hubtile}'
            f'<div class="name"><span>{esc(hub.get("name", "Orchestrator"))}</span></div><div class="role"><span>{esc(hub.get("role", "hub"))}</span></div></div>')

    base_css = (SKILL / "assets/base.css").read_text(encoding="utf-8")
    act_css = (SKILL / "assets/activity.css").read_text(encoding="utf-8")
    theme_attr = ' data-theme="dark"' if spec.get("_dark") else ""
    style_h = f' style="height:{height}px"' if height else ""
    marker = 6.5
    svg = (f'<svg class="edges" style="width:{CANVAS_W}px;height:{height}px" width="{CANVAS_W}" height="{height}" viewBox="0 0 {CANVAS_W} {height}" aria-hidden="true">'
           f'<defs><marker id="ar" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="{marker}" markerHeight="{marker}" orient="auto-start-reverse">'
           '<path d="M0 0.8 L10 5 L0 9.2 z" fill="context-stroke"/></marker></defs>' + edges_svg + '</svg>') if height else ""
    title = spec.get("title", "What the bots did")
    kicker = esc(spec.get("kicker", f'daily bot activity · {spec["date_label"]}'))
    title_html = esc(title)
    lede = spec.get("lede", "")
    lede_html = f'<p class="lede">{esc(lede)}</p>' if lede else ""
    legend = ('<div class="legend"><span><span class="sw"></span>Orchestrator handoff</span>'
              '<span><span class="sw n"></span>bot ↔ bot handoff</span>'
              '<span><span class="sw n w"></span>waiting on you</span>'
              '<span>faded = no activity</span></div>')
    foot = (f'<div class="foot"><span>{esc(spec.get("foot", spec.get("date_label", "")))}</span>'
            '<span>avatars: Grok Bot · logos: svgl / devicon / Lucide · forked from github.com/caru-ini/stack-diagram (MIT)</span></div>')
    doc = f'''<!DOCTYPE html>
<html lang="en"{theme_attr}><head><meta charset="UTF-8"><title>{esc(title)}</title>
<style>
{base_css}
{act_css}
</style></head><body><div class="page" id="page" style="width:{CANVAS_W + 2 * PAGE_PAD}px">
<header class="head"><div class="kicker">{kicker}</div><h1>{title_html}</h1>{lede_html}</header>
<div class="scroller"><div class="canvas" id="canvas" style="width:{CANVAS_W}px;{('height:%dpx' % height) if height else ''}">
<div class="lcol">{left}</div><div class="rcol">{wp}{gh}</div>{svg}
</div></div>{legend}{foot}</div></body></html>'''
    return doc

AV = {}

def is_active(b):
    return not b.get("idle", False) and bool(b.get("lines") or b.get("waiting"))

# ---------------------------------------------------------------- measure + edges
def measure(path):
    from playwright.sync_api import sync_playwright
    js = """() => { const c=document.getElementById('canvas').getBoundingClientRect(); const o={};
      document.querySelectorAll('[id]').forEach(e=>{const r=e.getBoundingClientRect(); o[e.id]=[r.left-c.left,r.top-c.top,r.width,r.height];});
      o.__tile_user=(r=>[r.left-c.left,r.top-c.top,r.width,r.height])(document.querySelector('#user .tile').getBoundingClientRect());
      o.__tile_hub=(r=>[r.left-c.left,r.top-c.top,r.width,r.height])(document.querySelector('#hub .tile').getBoundingClientRect());
      o.__name_user=(r=>[r.left-c.left,r.top-c.top,r.width,r.height])(document.querySelector('#user .name').getBoundingClientRect());
      o.__H=c.height; return o; }"""
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox", "--font-render-hinting=none"])
        pg = b.new_page(viewport={"width": CANVAS_W + 100, "height": 1000})
        pg.goto(path.as_uri()); pg.wait_for_timeout(800)
        m = pg.evaluate(js); b.close()
    return m

def rect(m, k):
    x, y, w, h = m[k]; return dict(l=x, t=y, r=x + w, b=y + h, cx=x + w / 2, cy=y + h / 2)

def edges(spec, m):
    out = []
    path = lambda cls, d, extra="": out.append(f'<path class="{cls}" d="{d}" {extra} marker-end="url(#ar)"/>')
    text = lambda cls, x, y, s, anchor="start": out.append(f'<text class="el {cls}" x="{x:.0f}" y="{y:.0f}" text-anchor="{anchor}">{esc(s)}</text>')
    u, hub = rect(m, "user"), rect(m, "hub")
    tu, th = rect(m, "__tile_user"), rect(m, "__tile_hub")
    # user -> hub (box bottom -> tile top)
    path("e", f"M{u['cx']:.0f} {u['b'] + 4:.0f} V{th['t'] - 4:.0f}")
    text("a", u['cx'] + 10, (u['b'] + th['t']) / 2 + 4, spec.get("user_edge_label", "asks"))
    # waiting panel -> user (dashed amber / rust)
    wp = rect(m, "waitpanel")
    if spec.get("waiting_arrow", True) and any(b.get("waiting") for b in spec["bots"]):
        # Sit the waiting arrow at the user name, ending at the name's right
        # edge so a long name  isn't crossed by the label.
        nu = rect(m, "__name_user") if "__name_user" in m else dict(l=tu['l'], r=tu['r'] + 8, t=tu['b'], b=u['b'], cx=u['cx'], cy=tu['b'] + 16)
        y = nu['cy']
        x1, x0 = wp['l'] - 6, nu['r'] + 6
        path("n w", f"M{x1:.0f} {y:.0f} H{x0:.0f}")
        who = (spec.get("user") or {}).get("name", "you")
        need = "needs me" if who.lower() == "me" else "needs you"
        # Prefer the label in the gap; if the gap is tight, park it just left of the panel.
        gap = x1 - x0
        if gap >= 86:
            text("w", x0 + 8, y - 8, need)
        else:
            text("w", x1 - 8, y - 8, need, anchor="end")
    # hub handoffs: one spine at hub cx, branches into card left edge at tile-mid height
    spine_x = hub['cx']
    hubs = [h for h in spec.get("handoffs", []) if h["from"] == "hub"]
    targets = []
    for h in hubs:
        r = rect(m, f"bot-{h['to']}")
        y = max(r['t'] + 38, hub['b'] + 26)          # keep the branch clear of the hub's name/role text
        targets.append((min(y, r['b'] - 14), r, h))
    targets.sort(key=lambda t: t[0])
    # A card level with the hub's name/role (short cards, or the first card) can't be reached
    # from the spine without crossing that text: run those from the side of the hub tile instead.
    side = [t for t in targets if t[0] < hub['b'] + 26]
    targets = [t for t in targets if t[0] >= hub['b'] + 26]
    def fit_label(x, y, s, room):
        """Label starting at x; squeezed (not wrapped) if it would run past `room` px."""
        if not s: return
        need = len(s) * LABEL_CHAR_W
        squeeze = f' textLength="{room:.0f}" lengthAdjust="spacingAndGlyphs"' if need > room else ""
        out.append(f'<text class="el a" x="{x:.0f}" y="{y:.0f}"{squeeze}>{esc(s)}</text>')
    if side:
        # One small trunk off the right of the hub tile, like the main spine: out from the
        # tile, a short vertical lane, and a branch into each card. A card level with the
        # tile is reached in one straight line.
        x0, cy = th['r'] + 6, th['cy']
        lane = x0 + 16
        rows = []
        for y, r, h in side:
            if r['t'] + 6 <= cy <= r['b'] - 6:
                y = cy
            rows.append((y, r, h))
        ys = [y for y, _, _ in rows]
        lo, hi = min(ys + [cy]), max(ys + [cy])
        out.append(f'<path class="e" d="M{x0:.0f} {cy:.0f} H{lane:.0f}"/>')
        if hi - lo > 1:
            out.append(f'<path class="e" d="M{lane:.0f} {lo:.0f} V{hi:.0f}"/>')
        for y, r, h in rows:
            end = r['l'] - 4
            out.append(f'<path class="e" d="M{lane:.0f} {y:.0f} H{end:.0f}" marker-end="url(#ar)"/>')
            if lo < y < hi:
                out.append(f'<circle cx="{lane:.0f}" cy="{y:.0f}" r="3" fill="var(--color-accent)"/>')
            fit_label(lane + 8, y - 8, h.get("label"), end - lane - 16)
    if targets:
        last = targets[-1][0]
        out.append(f'<path class="e" d="M{spine_x:.0f} {hub["b"] + 4:.0f} V{last:.0f}"/>')
        for k, (y, r, h) in enumerate(targets):
            path("e", f"M{spine_x:.0f} {y:.0f} H{r['l'] - 4:.0f}")
            if k < len(targets) - 1:
                fill = "var(--color-accent)"
                out.append(f'<circle cx="{spine_x:.0f}" cy="{y:.0f}" r="3" fill="{fill}"/>')
            if h.get("label"): text("a", spine_x + 14, y - 8, h["label"])
    # bot <-> bot handoffs
    seen = {}
    corridor = CANVAS_W - 8
    for h in spec.get("handoffs", []):
        if h["from"] == "hub" or h["to"] == "hub": continue
        a, b = rect(m, f"bot-{h['from']}"), rect(m, f"bot-{h['to']}")
        key = frozenset((h["from"], h["to"])); idx = seen.get(key, 0); seen[key] = idx + 1
        adjacent = abs((a['b'] - b['t'])) < 60 or abs((b['b'] - a['t'])) < 60
        if adjacent:
            x = a['l'] + 70 + 270 * idx
            if a['b'] < b['t']: path("n", f"M{x:.0f} {a['b'] + 3:.0f} V{b['t'] - 4:.0f}"); ymid = (a['b'] + b['t']) / 2
            else: path("n", f"M{x:.0f} {a['t'] - 3:.0f} V{b['b'] + 4:.0f}"); ymid = (a['t'] + b['b']) / 2
            if h.get("label"): text("", x + 10, ymid + 5, h["label"])
        else:  # right-hand corridor
            x = corridor - 8 * idx; ya, yb = a['t'] + 20 + 14 * idx, b['t'] + 20 + 14 * idx
            path("n", f"M{a['r'] + 3:.0f} {ya:.0f} H{x:.0f} V{yb:.0f} H{b['r'] + 4:.0f}")
    return "".join(out)

# ---------------------------------------------------------------- main
def guess_banner(guessed):
    """Loud stderr warning for bots whose avatar is a guess."""
    bar = "!" * 78
    lines = [bar, f"!! WARNING: {len(guessed)} avatar(s) in this diagram are GUESSES, not the bots' real avatars",
             bar,
             "These bots have no avatarShape or avatarColor in their profile and no collected avatar,",
             "so a look was picked from the agent id. They are drawn with a dashed outline and a '?'",
             "badge so nobody mistakes them for real. This diagram is NOT final. Fix it:"]
    lines += [f"    {name}  {agent}" for name, agent in guessed]
    lines += ["Collect each one (AGENTS.md step 5, REQUIRED, one bot at a time):",
              "    1. .venv/bin/python collect_avatar.py --begin <agent-id>",
              "    2. ask that bot to run UpdateAvatar action=copy (message text is in AGENTS.md)",
              "    3. .venv/bin/python collect_avatar.py <agent-id>",
              "Then render again. (--strict-avatars makes this a failure instead of a warning.)", bar]
    return "\n" + "\n".join(lines) + "\n"


def main():
    for stream in (sys.stdout, sys.stderr):   # non-UTF-8 consoles (Windows) choke on arrows
        stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("spec"); ap.add_argument("out")
    ap.add_argument("--no-dark", action="store_true", help="light PNG only")
    ap.add_argument("--keep-html", action="store_true")
    ap.add_argument("--public", "--generalize", dest="public", action="store_true",
                    help="apply the spec's \"redact\" map (public wording, swapped logos) before drawing")
    ap.add_argument("--avatars", default=None,
                    help="folder of avatar exports named <agent-id>.png (default: ./avatars). Verified avatars "
                         "from collect_avatar.py (the per-box store) are used first.")
    ap.add_argument("--strict-avatars", action="store_true",
                    help="fail (exit 3, nothing rendered) if any bot's avatar would be a guess: no shape or "
                         "colour in its profile and no collected avatar")
    a = ap.parse_args()
    spec = json.loads(pathlib.Path(a.spec).read_text(encoding="utf-8"))
    if a.public:
        spec = generalize_public(spec)
    if a.avatars:
        AVM.AVATARS_DIR = pathlib.Path(a.avatars).resolve()
    ids = {b["id"] for b in spec["bots"]}
    placed = [i for g in spec["groups"] for i in g["bots"]]
    for h in spec.get("handoffs", []):
        for e in (h["from"], h["to"]):
            if e != "hub" and e not in ids: sys.exit(f"handoff references unknown bot '{e}'")
    missing = ids - set(placed)
    if missing: sys.exit(f"bots not in any group: {sorted(missing)}")
    if not any(is_active(b) for b in spec["bots"]):
        print("warning: every bot is idle, so the diagram will only show 'no activity' chips.\n"
              "  A spec straight from discover.py is a starting point: fill in each bot's lines,\n"
              "  waiting items, groups and handoffs first (AGENTS.md steps 3-4).", file=sys.stderr)
    icon = ensure_icons(spec)
    out = pathlib.Path(a.out).resolve(); out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".work"); tmp.mkdir(exist_ok=True)
    # Each render gets its own icon folder, so avatars written for one render
    # can't be deleted by another render running at the same time.
    import shutil
    wicons = tmp / "icons"
    shutil.rmtree(wicons, ignore_errors=True)
    shutil.copytree(ICONS, wicons, ignore=shutil.ignore_patterns("av-*", "manifest.json"))
    AV.clear()
    hub_agent = spec.get("hub", {}).get("agent") or AVM.find_hub()
    who = [("hub", hub_agent, spec.get("hub", {}).get("name", "Orchestrator"))] + \
          [(b["id"], b.get("agent"), b["name"]) for b in spec["bots"]]
    # Looks set in profiles first, so a guessed look never copies a real one; then each guess
    # is added as it's made, so two guessed bots don't match each other either.
    taken = {AVM.profile_look(a) for _, a, _ in who if a}
    taken = {t for t in taken if all(t)}
    guessed = []
    for bid, agent, name in who:
        r = AVM.resolve(agent, wicons, avoid=taken); AV[bid] = r
        if r.get("guessed"):
            taken.add((r["shape"], r["color_name"]))
            if r["kind"] in ("standin", "mark"):
                guessed.append((name, agent))
        print(f'avatar {bid:10s} {r["kind"]:8s} shape={r.get("shape") or "-":8s} color={r.get("color_name") or "-":8s} {r.get("color") or ""}  mask={r.get("mask") or "-"}  {r.get("note") or ""}')
    sources = Counter(r.get("export_source") for r in AV.values() if r.get("export_source"))
    if sources:
        print(f"avatars: {sources.get('store', 0)} verified (store: {AVM.collector_dir()}), "
              f"{sources.get('folder', 0)} from the avatars folder ({AVM.AVATARS_DIR}), not verified", file=sys.stderr)
    if guessed:
        sys.stdout.flush()
        print(guess_banner(guessed), file=sys.stderr)
        if a.strict_avatars:
            shutil.rmtree(tmp, ignore_errors=True)
            print(f"--strict-avatars: {len(guessed)} bot(s) would get a guessed avatar, so nothing was "
                  "rendered. Collect them (AGENTS.md step 5) and render again.", file=sys.stderr)
            sys.exit(3)
    py = sys.executable
    def build(doc, name):
        draft = tmp / f"{name}.draft.html"; draft.write_text(doc, encoding="utf-8")
        fin = tmp / f"{name}.html"
        subprocess.run([py, str(SKILL / "scripts/build.py"), str(draft), str(wicons), str(fin), "--fonts", str(SKILL / "assets/fonts")], check=True)
        return fin
    # pass 1: measure
    first = build(build_html(spec, icon), "measure")
    m = measure(first)
    H = int(round(m["__H"]))
    final = build(build_html(spec, icon, edges(spec, m), H), "diagram")
    page_w = CANVAS_W + 2 * PAGE_PAD
    scale = min(2.0, MAX_PNG_W / page_w)
    cmd = [py, str(SKILL / "scripts/render_png.py"), str(final), str(out), "--selector", "#page", "--scale", f"{scale:.3f}"]
    if a.no_dark: cmd.append("--single")
    subprocess.run(cmd, check=True)
    final_copy = out.with_suffix(".html")
    final_copy.write_text(final.read_text(encoding="utf-8"), encoding="utf-8")
    if not a.keep_html:
        import shutil; shutil.rmtree(tmp, ignore_errors=True)
    print(f"PNG: {out}  (css {page_w}x{H + 200}px approx, scale {scale:.2f})")

if __name__ == "__main__":
    main()
