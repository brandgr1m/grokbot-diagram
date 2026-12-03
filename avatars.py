"""Resolve a Grok Bot agent id -> rendered avatar for the diagram.

Exports in avatars/<agent-id>.png are treated as stencils when they are a
single-hue silhouette with a transparent background and transparent cutouts
(the eyes). They are composited onto a near-black rounded tile, filled with
the export's BAKED colour (the dominant opaque RGB), not a profile colour-name
map. A pure-black stencil is a special case: the app shows it as off-white
with dark eye cutouts, so we invert it to #F3F0E8.

A true full-color export (multiple hues in the opaque pixels) is composited
onto the same dark tile with its pixels unchanged.

If no PNG exists, we fall back to the stand-in SVGs in avatar_marks.json, then
to the spec's Lucide icon.

Profile data comes from $GROKBOT_AGENTS_DIR/<id>/profile.json (default
/home/box/agent-data/agents, where a Grok Bot box keeps them), else the
snapshot avatars/profiles.json.

Where exports come from, best first:
  1. the per-box avatar store ($GROKBOT_AVATAR_STORE, default
     /workspace/grokbot-diagram-data/avatars/): only collect_avatar.py writes there, and a
     file counts only if the store's manifest.json has its md5. A stray file is ignored.
  2. AVATARS_DIR (default ./avatars, or --avatars DIR): files put there by hand. Used as
     real avatars, but never copied to the store.
A bot with neither, and no avatarShape or avatarColor in its profile, gets a guessed look,
and its avatar is marked as a stand-in (dashed outline and a "?" badge).
"""
from __future__ import annotations

import hashlib, json, os, pathlib, sys
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parent
AGENTS_DIR = pathlib.Path(os.environ.get("GROKBOT_AGENTS_DIR", "/home/box/agent-data/agents"))
AVATARS_DIR = ROOT / "avatars"
SHAPES_DIR = ROOT / "avatar_shapes"   # the app's outline for each avatarShape, for stand-ins
MARKS = json.loads((ROOT / "avatar_marks.json").read_text(encoding="utf-8"))


STORE_ENV = "GROKBOT_AVATAR_STORE"
DEFAULT_STORE = "/workspace/grokbot-diagram-data/avatars"   # not a dot folder: box replacement wipes those
MANIFEST_NAME = "manifest.json"
UUID_RE = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"


def _avatar_store():
    """The per-box store of verified avatars, shared by every bot and every clone on the box.
    On by default only on a Grok Bot box (where /workspace exists); set GROKBOT_AVATAR_STORE
    to choose a folder, or to "" for none."""
    env = os.environ.get(STORE_ENV)
    if env is not None:
        return pathlib.Path(env) if env else None
    return pathlib.Path(DEFAULT_STORE) if pathlib.Path("/workspace").is_dir() else None


AVATAR_STORE = _avatar_store()


def collector_dir():
    """Where collect_avatar.py writes and the renderer looks for verified avatars: the box
    store, or this clone's avatars/ folder when there is no store (a PC, say)."""
    return AVATAR_STORE or (ROOT / "avatars")


def md5_file(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def read_manifest(folder=None):
    """{agent_id: entry} from <folder>/manifest.json; {} when there isn't one."""
    p = (folder or collector_dir()) / MANIFEST_NAME
    try:
        return json.loads(p.read_text(encoding="utf-8")).get("avatars", {})
    except (OSError, ValueError):
        return {}


def verified_avatar(agent_id, folder=None):
    """Path of this bot's avatar in the store if collect_avatar.py put it there: the file must
    exist and match the md5 the manifest recorded. Anything else in the folder is ignored."""
    folder = folder or collector_dir()
    f = folder / f"{agent_id}.png"
    entry = read_manifest(folder).get(agent_id)
    try:
        if entry and f.is_file() and md5_file(f) == entry.get("md5"):
            return f
    except OSError:
        pass
    return None


def find_export(agent_id):
    """(path, source) of the avatar to draw for this bot, or (None, None).
    source is "store" (verified) or "folder" (a file in AVATARS_DIR, not verified)."""
    v = verified_avatar(agent_id)
    if v:
        return v, "store"
    for ext in ("png", "webp", "svg"):
        f = AVATARS_DIR / f"{agent_id}.{ext}"
        if f.exists():
            return f, "folder"
    return None, None


TILE_RGB = (18, 19, 22)          # near-black tile, used only on the contact sheet
EYE_RGB = (20, 21, 24)           # #141518, eye cutouts on the diagram (no tile behind)
TILE_SIZE = 512
TILE_RADIUS = int(TILE_SIZE * 0.22)
DEFAULT_COLOR = "#D2D4D8"        # used when avatarColor is empty
SAT_THRESHOLD = 18               # mean (max-min) channel; below this is monochrome


def load_profile(agent_id):
    p = AGENTS_DIR / agent_id / "profile.json"
    d = None
    if p.exists():
        try:
            d = _read_profile(p)
        except (ValueError, OSError):
            d = None
    if d is not None:
        return {
            "name": d.get("name", ""),
            "shape": d.get("avatarShape", "") or "",
            "color": d.get("avatarColor", "") or "",
        }
    snap = AVATARS_DIR / "profiles.json"
    if snap.exists():
        return json.loads(snap.read_text(encoding="utf-8")).get(agent_id)
    return None


PROBLEMS = []   # (agent_id, reason) for bots whose profile couldn't be read; filled by list_agents()


def _read_profile(p):
    """profile.json as a dict. Retries once: the app rewrites these files, and a read can
    land mid-write."""
    import time
    for attempt in (1, 2):
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            if attempt == 2:
                raise
            time.sleep(0.3)


def list_agents():
    """[(agent_id, name)] for every bot on this box, else from the profiles.json snapshot.
    A bot folder whose profile can't be read is still listed (named by its id) and noted in
    PROBLEMS, so it shows up instead of silently disappearing."""
    out = []
    PROBLEMS.clear()
    if AGENTS_DIR.is_dir():
        for d in sorted(AGENTS_DIR.iterdir()):
            if not d.is_dir():
                continue
            p = d / "profile.json"
            if not p.exists():
                PROBLEMS.append((d.name, "no profile.json"))
                out.append((d.name, d.name[:8]))
                continue
            try:
                out.append((d.name, _read_profile(p).get("name", "") or d.name[:8]))
            except (ValueError, OSError) as e:
                PROBLEMS.append((d.name, f"profile.json unreadable: {type(e).__name__}: {e}"))
                out.append((d.name, d.name[:8]))
    if not out:
        snap = AVATARS_DIR / "profiles.json"
        if snap.exists():
            out = [(k, v.get("name", k)) for k, v in json.loads(snap.read_text(encoding="utf-8")).items()]
    return out


def find_hub():
    """Agent id of the Orchestrator (the hub), found by name; None if there isn't one."""
    for aid, name in list_agents():
        if "orchestrator" in (name or "").lower():
            return aid
    return None


def color_hex(color_name):
    if color_name and color_name in MARKS["colors"]:
        return MARKS["colors"][color_name], color_name
    return DEFAULT_COLOR, (color_name or "") or "(none)"


BLACK_FILL = "#F3F0E8"  # app renders a black stencil as a light mark with dark eyes
BLACK_LUMA = 24         # mean luma at or below this is treated as a black stencil


def accent_hex(tint):
    """Card border/bullets: light fills (off-white, gray) need a darker ink on a white card."""
    r, g, b = _hex_to_rgb(tint)
    luma = 0.2126 * r + 0.7152 * g + 0.0722 * b
    return "#3A3C42" if luma > 175 else tint


def baked_fill(info):
    """Display fill from a stencil export: baked RGB, or off-white if the export is black."""
    rgb = info.get("baked_rgb") or info.get("mean") or (0, 0, 0)
    luma = 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]
    sat = info.get("sat") or 0
    if luma <= BLACK_LUMA and sat < SAT_THRESHOLD:
        return BLACK_FILL, info.get("baked") or "#000000", True
    baked = info.get("baked") or "#{:02X}{:02X}{:02X}".format(*tuple(int(x) for x in rgb))
    return baked, baked, False


def _hex_to_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i : i + 2], 16) for i in (0, 2, 4))


def inspect_png(path):
    """Return stencil vs color, mean RGB, saturation, alpha-mask hash."""
    from PIL import Image

    im = Image.open(path).convert("RGBA")
    raw = im.tobytes(); px = [tuple(raw[i:i+4]) for i in range(0, len(raw), 4)]
    opaque = [(r, g, b) for r, g, b, a in px if a >= 240]
    if not opaque:
        return {"kind": "empty", "mean": (0, 0, 0), "sat": 0, "mask": "0", "size": im.size, "mode": "RGBA"}
    n = len(opaque)
    sat = sum(max(r, g, b) - min(r, g, b) for r, g, b in opaque) / n
    mean = tuple(int(round(sum(c[i] for c in opaque) / n)) for i in range(3))
    mask_bits = bytes(1 if a >= 128 else 0 for *_, a in px)
    mask = hashlib.md5(mask_bits).hexdigest()[:12]
    kind = "stencil" if sat < SAT_THRESHOLD else "color"
    # A single saturated hue with no second color is still a stencil (pre-tinted export).
    if kind == "color":
        q = [((r // 16) * 16, (g // 16) * 16, (b // 16) * 16) for r, g, b in opaque[::8]]
        top = Counter(q).most_common(3)
        if top and top[0][1] / max(len(q), 1) > 0.95:
            kind = "stencil"
    top_rgb, _ = Counter(opaque).most_common(1)[0]
    baked = "#{:02X}{:02X}{:02X}".format(*top_rgb)
    return {
        "kind": kind,
        "mean": mean,
        "sat": sat,
        "mask": mask,
        "baked": baked,
        "baked_rgb": top_rgb,
        "size": im.size,
        "mode": "RGBA",
        "opaque": n,
        "transparent": sum(1 for *_, a in px if a == 0),
    }


def _rounded_mask(size, radius):
    from PIL import Image, ImageDraw

    m = Image.new("L", (size, size), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, size - 1, size - 1), radius=radius, fill=255)
    return m


def _holes_and_outside(alpha, empty_t=16, dilate=7):
    """Return (dilated_hole_mask, raw_hole_mask, outside_mask) as L images."""
    from PIL import Image, ImageChops, ImageDraw, ImageFilter

    w, h = alpha.size
    empty = alpha.point(lambda a: 255 if a < empty_t else 0)
    rgb = Image.new("RGB", (w, h), (0, 0, 0))
    rgb.paste((255, 255, 255), mask=empty)
    ImageDraw.floodfill(rgb, (0, 0), (0, 0, 255))
    r, g, b = rgb.split()
    # after floodfill: outside=(0,0,255), holes=(255,255,255), solid=(0,0,0)
    holes = r.point(lambda v: 255 if v == 255 else 0)
    outside = ImageChops.multiply(
        r.point(lambda v: 255 if v == 0 else 0),
        b.point(lambda v: 255 if v == 255 else 0),
    )
    odd = dilate if dilate % 2 else dilate + 1
    dilated = holes.filter(ImageFilter.MaxFilter(odd)) if dilate else holes
    return dilated, holes, outside


def _is_light_fill(tint_hex):
    r, g, b = _hex_to_rgb(tint_hex)
    return (0.2126 * r + 0.7152 * g + 0.0722 * b) > 175


def render_avatar(src_path, tint_hex, dest_path, force_kind=None, framed=False):
    """Write a TILE_SIZE PNG of the bot mark.

    framed=False (diagram): transparent background, no rounded tile. Eye cutouts
    are filled with EYE_RGB, clipped to the silhouette. Light fills get a
    subtle soft shadow + thin outline so they read on a white card.

    framed=True (contact sheet): the older dark rounded tile, with eyes
    showing the tile through the cutouts.
    """
    from PIL import Image, ImageChops, ImageFilter

    src = Image.open(src_path).convert("RGBA")
    if src.size != (TILE_SIZE, TILE_SIZE):
        src = src.resize((TILE_SIZE, TILE_SIZE), Image.Resampling.LANCZOS)
    info = inspect_png(src_path)
    kind = force_kind or info["kind"]
    dest_path = pathlib.Path(dest_path)
    dest_path.parent.mkdir(parents=True, exist_ok=True)

    if framed:
        tile = Image.new("RGBA", (TILE_SIZE, TILE_SIZE), TILE_RGB + (255,))
        if kind == "stencil":
            tinted = Image.new("RGBA", src.size, _hex_to_rgb(tint_hex) + (255,))
            tinted.putalpha(src.split()[3])
            tile = Image.alpha_composite(tile, tinted)
        else:
            tile = Image.alpha_composite(tile, src)
        mask = _rounded_mask(TILE_SIZE, TILE_RADIUS)
        tile.putalpha(ImageChops.multiply(tile.split()[3], mask))
        tile.save(dest_path, "PNG")
        return info | {"kind": kind, "tint": tint_hex}

    # --- diagram: bare silhouette on a transparent ground ---
    out = Image.new("RGBA", src.size, (0, 0, 0, 0))
    if kind == "stencil":
        alpha = src.split()[3]
        dilated_holes, raw_holes, _outside = _holes_and_outside(alpha)
        # eyes: only inside the silhouette (dilated holes catch anti-aliased rims)
        eyes_a = ImageChops.multiply(dilated_holes, ImageChops.invert(alpha))
        # full blob (body + eyes) for the light-fill shadow
        sil = ImageChops.lighter(alpha, raw_holes)

        if _is_light_fill(tint_hex):
            # soft shadow
            sh_a = sil.filter(ImageFilter.GaussianBlur(radius=12)).point(lambda v: int(v * 0.32))
            shadow = Image.new("RGBA", src.size, EYE_RGB + (255,))
            shadow.putalpha(sh_a)
            shifted = Image.new("RGBA", src.size, (0, 0, 0, 0))
            shifted.paste(shadow, (0, 3), shadow)
            out = Image.alpha_composite(out, shifted)
            # thin silhouette outline (no box)
            ring = ImageChops.subtract(sil.filter(ImageFilter.MaxFilter(9)), sil)
            ring = ring.point(lambda v: int(v * 0.45))
            outline = Image.new("RGBA", src.size, (40, 42, 48, 255))
            outline.putalpha(ring)
            out = Image.alpha_composite(out, outline)

        eyes = Image.new("RGBA", src.size, EYE_RGB + (255,))
        eyes.putalpha(eyes_a)
        out = Image.alpha_composite(out, eyes)
        body = Image.new("RGBA", src.size, _hex_to_rgb(tint_hex) + (255,))
        body.putalpha(alpha)
        out = Image.alpha_composite(out, body)
    else:
        out = Image.alpha_composite(out, src)
    out.save(dest_path, "PNG")
    return info | {"kind": kind, "tint": tint_hex}


# Two slanted eyes, like the app's marks. Shapes whose body sits low get their eyes moved down.
EYES = ("<rect x='38' y='37' width='7.5' height='17' rx='3.75' transform='rotate(-28 41.75 45.5)'/>"
        "<rect x='53' y='34' width='7.5' height='17' rx='3.75' transform='rotate(-28 56.75 42.5)'/>")
EYE_DY = {"teardrop": 14, "house": 12, "cloud": 6}
DEFAULT_SHAPE = "blob"           # stand-in for a bot whose profile has no avatarShape


def mark_svg(shape, color_hex_value, guessed=False):
    """Stand-in avatar: the profile's shape in its colour, with dark eyes. Light fills
    (off-white, gray) get a thin dark outline so they don't vanish on a white card."""
    body = MARKS["shapes"][shape]
    eyes = f"<g fill='#141518' stroke='none' transform='translate(0 {EYE_DY.get(shape, 0)})'>{EYES}</g>"
    mark = f"<g fill='{color_hex_value}' stroke='{color_hex_value}'>{body}</g>{eyes}"
    if _is_light_fill(color_hex_value):
        outline = ("<defs><filter id='o' x='-20%' y='-20%' width='140%' height='140%'>"
                   "<feMorphology operator='dilate' radius='2.4' in='SourceAlpha' result='d'/>"
                   "<feFlood flood-color='#28292E' flood-opacity='0.55'/>"
                   "<feComposite in2='d' operator='in'/>"
                   "<feMerge><feMergeNode/><feMergeNode in='SourceGraphic'/></feMerge></filter></defs>")
        mark = f"{outline}<g filter='url(#o)'>{mark}</g>"
    if guessed:   # same stand-in look as mark_standin(): dashed outline and a "?" badge
        mark += ("<rect x='-2' y='-2' width='104' height='104' rx='14' fill='none' stroke='#6B6F78' "
                 "stroke-width='3' stroke-dasharray='9 7'/>"
                 "<circle cx='84' cy='84' r='15' fill='#2B2D33' stroke='#fff' stroke-width='2.5'/>"
                 "<text x='84' y='91' font-family='sans-serif' font-weight='700' font-size='21' "
                 "text-anchor='middle' fill='#fff'>?</text>")
    return f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='-4 -4 108 108'>{mark}</svg>"


def svgs_to_png(pairs, size=TILE_SIZE):
    """Rasterize [(svg_path, png_path)] with headless Chromium (transparent background)."""
    import base64
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        pg = b.new_page(viewport={"width": size, "height": size})
        for svg, png in pairs:
            data = base64.b64encode(pathlib.Path(svg).read_bytes()).decode()
            pg.set_content(f"<html><body style='margin:0;background:transparent'>"
                           f"<img src='data:image/svg+xml;base64,{data}' "
                           f"style='display:block;width:{size}px;height:{size}px'></body></html>")
            pg.wait_for_timeout(50)
            pg.screenshot(path=str(png), omit_background=True)
        b.close()


STANDIN_INK = (107, 111, 120)    # dashed outline: mid-grey, reads on a white card and on a dark tile
BADGE_FILL = (43, 45, 51)


def mark_standin(png_path, framed=False):
    """Mark an avatar PNG as a stand-in, in place: a dashed outline around the silhouette and
    a small "?" badge, so a guessed avatar can't be mistaken for the bot's real one. The
    silhouette is shrunk a little to leave room for the outline. framed=True (contact sheet,
    a full dark tile) gets the badge only."""
    from PIL import Image, ImageChops, ImageDraw, ImageFilter

    im = Image.open(png_path).convert("RGBA")
    n = im.size[0]
    if not framed:
        small = im.resize((int(n * 0.82), int(n * 0.82)), Image.Resampling.LANCZOS)
        im = Image.new("RGBA", im.size, (0, 0, 0, 0))
        im.paste(small, ((n - small.size[0]) // 2, (n - small.size[1]) // 2), small)
        sil = im.split()[3].point(lambda a: 255 if a > 40 else 0)
        gap, stroke = int(n * 0.012), int(n * 0.028)
        k = lambda r: (2 * r) | 1
        outer = sil.filter(ImageFilter.MaxFilter(k(gap + stroke)))
        inner = sil.filter(ImageFilter.MaxFilter(k(gap)))
        ring = ImageChops.subtract(outer, inner)
        dashes = Image.new("L", im.size, 0)       # evenly spaced wedges around the centre
        dd = ImageDraw.Draw(dashes)
        count = 24
        for i in range(count):
            start = i * 360 / count
            dd.pieslice((-n, -n, 2 * n, 2 * n), start, start + 360 / count * 0.56, fill=255)
        ring = ImageChops.multiply(ring, dashes)
        ink = Image.new("RGBA", im.size, STANDIN_INK + (255,))
        ink.putalpha(ring)
        im = Image.alpha_composite(im, ink)

    # "?" badge, bottom right, drawn at 4x and shrunk for smooth edges
    S, R = 4, n * 0.17
    cx, cy = n - R * 1.05, n - R * 1.05
    big = Image.new("RGBA", (int(2 * R * S) + 8, int(2 * R * S) + 8), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    c = R * S + 4
    d.ellipse((c - R * S, c - R * S, c + R * S, c + R * S), fill=(255, 255, 255, 255))
    r = R * S * 0.90
    d.ellipse((c - r, c - r, c + r, c + r), fill=BADGE_FILL + (255,))
    w = R * S * 0.17                                 # stroke width of the "?"
    ar, acy = R * S * 0.30, c - R * S * 0.22
    d.arc((c - ar, acy - ar, c + ar, acy + ar), 180, 70, fill=(255, 255, 255, 255), width=int(w))
    import math
    px, py = c + ar * math.cos(math.radians(70)), acy + ar * math.sin(math.radians(70))
    sy = c + R * S * 0.16
    d.line((px, py, c, sy), fill=(255, 255, 255, 255), width=int(w))
    for x, y in ((px, py), (c, sy), (c - ar, acy)):  # round the line ends
        d.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=(255, 255, 255, 255))
    dr = R * S * 0.095
    dy = c + R * S * 0.50
    d.ellipse((c - dr, dy - dr, c + dr, dy + dr), fill=(255, 255, 255, 255))
    badge = big.resize((big.size[0] // S, big.size[1] // S), Image.Resampling.LANCZOS)
    im.alpha_composite(badge, (int(cx - badge.size[0] / 2), int(cy - badge.size[1] / 2)))
    im.save(png_path, "PNG")


def profile_look(agent_id):
    """(shape, colour) from the bot's profile; either is "" when the profile doesn't set it."""
    prof = load_profile(agent_id) or {}
    shape, color = prof.get("shape") or "", prof.get("color") or ""
    return (shape if shape in MARKS["shapes"] else "", color if color in MARKS["colors"] else "")


def guess_look(agent_id, shape="", color="", avoid=()):
    """Fill in a missing shape and/or colour. The app picks a default look for a bot whose
    profile sets neither, but never stores it on the box, so we can't know it: the guess is
    stable per agent id and skips any (shape, colour) already in `avoid`."""
    shapes = [shape] if shape else (sorted(p.stem for p in SHAPES_DIR.glob("*.png")) or [DEFAULT_SHAPE])
    colors = [color] if color else [c for c in MARKS["colors"] if c not in ("black", "gray")]
    combos = [(s, c) for s in shapes for c in colors]
    start = int(hashlib.md5(agent_id.encode()).hexdigest(), 16) % len(combos)
    for i in range(len(combos)):
        s, c = combos[(start + i) % len(combos)]
        if (s, c) not in avoid:
            return s, c
    return combos[start]


def resolve(agent_id, icons_dir, framed=False, avoid=()):
    """-> dict(kind, icon, color, color_name, shape, mask, note, guessed).

    `avoid`: (shape, colour) pairs already used by other bots, so a guessed look
    doesn't duplicate one."""
    if not agent_id:
        return {"kind": "none", "icon": None, "color": None}
    icons_dir = pathlib.Path(icons_dir)
    key = agent_id[:8]
    prof = load_profile(agent_id) or {"name": "", "shape": "", "color": ""}
    pshape, pcolor = profile_look(agent_id)
    guessed = not (pshape and pcolor)
    shape, cname = guess_look(agent_id, pshape, pcolor, avoid) if guessed else (pshape, pcolor)
    tint = MARKS["colors"][cname]
    note = ""
    if guessed:
        missing = " and ".join(n for n, v in (("avatarShape", pshape), ("avatarColor", pcolor)) if not v)
        note = f"no {missing} in profile, picked {shape} {cname} from the agent id"

    src, source = find_export(agent_id)

    if src and src.suffix.lower() in {".png", ".webp"}:
        dest = icons_dir / f"av-{key}.png"
        info = inspect_png(src)
        if info["kind"] == "stencil":
            tint, baked_raw, inverted = baked_fill(info)
            cname = "black (inverted)" if inverted else (baked_raw or "")
            if inverted:
                note = "black stencil → off-white fill"
            else:
                note = ""
        else:
            # full-colour export: keep pixels, sample a fill for the card accent
            tint, baked_raw, inverted = baked_fill(info)
            cname = baked_raw or ""
            note = "full-colour export used as-is"
        info = render_avatar(src, tint, dest, force_kind=info["kind"], framed=framed)
        kind = "stencil" if info["kind"] == "stencil" else "color"
        return {
            "kind": kind,
            "icon": f"av-{key}",
            "color": tint,
            "accent": accent_hex(tint),
            "color_name": cname,
            "baked": baked_raw,
            "inverted": inverted,
            "shape": prof.get("shape") or "",
            "mask": info.get("mask"),
            "export_rgb": info.get("mean"),
            "export_sat": info.get("sat"),
            "export_source": source,
            "note": note,
        }

    if src and src.suffix.lower() == ".svg":
        import shutil

        shutil.copy(src, icons_dir / f"av-{key}.svg")
        return {
            "kind": "image",
            "icon": f"av-{key}",
            "color": tint,
            "color_name": cname,
            "shape": prof.get("shape") or "",
            "export_source": source,
            "note": note or "svg used as-is",
        }

    # No export: a stand-in from the profile's shape and colour. With the app's own outline for
    # that shape (avatar_shapes/<shape>.png) it looks exactly like the export would.
    outline = SHAPES_DIR / f"{shape}.png"
    if outline.exists():
        info = render_avatar(outline, tint, icons_dir / f"av-{key}.png", force_kind="stencil", framed=framed)
        if guessed:
            mark_standin(icons_dir / f"av-{key}.png", framed=framed)
        return {
            "kind": "standin",
            "icon": f"av-{key}",
            "color": tint,
            "accent": accent_hex(tint),
            "color_name": cname,
            "shape": shape,
            "mask": info.get("mask"),
            "guessed": guessed,
            "note": (note + "; " if note else "") + "stand-in from the app's outline (no export)"
                    + ("; MARKED as a guess (dashed outline, ?)" if guessed else ""),
        }
    (icons_dir / f"av-{key}.svg").write_text(mark_svg(shape, tint, guessed=guessed), encoding="utf-8")
    return {
        "kind": "mark",
        "icon": f"av-{key}",
        "color": tint,
        "accent": accent_hex(tint),
        "color_name": cname,
        "shape": shape,
        "guessed": guessed,
        "note": (note + "; " if note else "") + "stand-in SVG (no PNG export)"
                + ("; MARKED as a guess (dashed outline, ?)" if guessed else ""),
    }


def contact_sheet(dest, names=None):
    """Render all known avatars onto a light sheet with names."""
    from PIL import Image, ImageDraw, ImageFont

    dest = pathlib.Path(dest)
    tmp = dest.parent / ".avatar-sheet-icons"
    tmp.mkdir(exist_ok=True)
    items = names or list_agents()
    hub = find_hub()
    items = sorted(items, key=lambda t: t[0] != hub)   # hub first
    rendered, to_raster = [], []
    for aid, name in items:
        r = resolve(aid, tmp, framed=True)
        src = tmp / f"{r['icon']}.png" if r.get("icon") else None
        if src is None or not src.exists():
            svg = tmp / f"{r.get('icon')}.svg" if r.get("icon") else None
            if svg and svg.exists():          # stand-in mark: rasterize it so the sheet can show it
                src = svg.with_name(svg.stem + ".mark.png")
                to_raster.append((svg, src))
            else:
                src = None
        rendered.append((name, r, src))
    if to_raster:
        svgs_to_png(to_raster)

    cols = 4
    rows = max(1, -(-len(items) // cols))
    cell, gap, label_h, top = 200, 28, 72, 92
    W = cols * cell + (cols + 1) * gap
    H = top + rows * (cell + label_h) + (rows + 1) * gap
    page = Image.new("RGB", (W, H), (247, 246, 242))
    dr = ImageDraw.Draw(page)
    try:
        fontb = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 16)
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 13)
        fontt = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 22)
        fontk = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 13)
    except OSError:
        fontb = font = fontt = fontk = ImageFont.load_default()

    def fit(text, font, max_w):
        if dr.textlength(text, font=font) <= max_w:
            return text
        t = text
        while t and dr.textlength(t + "…", font=font) > max_w:
            t = t[:-1]
        return t + "…"

    dr.text((gap, 22), "Grok Bot avatars", fill=(22, 23, 26), font=fontt)
    dr.text(
        (gap, 54),
        "Dark rounded tile, filled with each export’s baked colour. A black stencil becomes off-white with dark eyes.",
        fill=(90, 92, 98),
        font=fontk,
    )

    for i, (name, r, src) in enumerate(rendered):
        row, col = divmod(i, cols)
        x = gap + col * (cell + gap)
        y = top + gap + row * (cell + label_h + gap)
        if src and src.exists() and src.name.endswith(".mark.png"):
            # stand-in: dark tile like the exports, mark inset
            dr.rounded_rectangle((x, y, x + cell, y + cell), 36, fill=TILE_RGB)
            inset = int(cell * 0.12)
            av = Image.open(src).convert("RGBA").resize((cell - 2 * inset,) * 2, Image.Resampling.LANCZOS)
            page.paste(av, (x + inset, y + inset), av)
        elif src and src.exists() and src.suffix.lower() == ".png":
            av = Image.open(src).convert("RGBA").resize((cell, cell), Image.Resampling.LANCZOS)
            page.paste(av, (x, y), av)
        else:
            dr.rounded_rectangle((x, y, x + cell, y + cell), 36, fill=(18, 19, 22))
        hexv = r.get("color") or ""
        dr.text((x, y + cell + 8), fit(name, fontb, cell), fill=(22, 23, 26), font=fontb)
        if r.get("inverted"):
            sub = f"{hexv}  from black"
        else:
            sub = hexv
        dr.text((x, y + cell + 30), fit(sub, font, cell - 28), fill=(110, 112, 118), font=font)
        if hexv:
            sw = _hex_to_rgb(hexv)
            dr.rounded_rectangle((x + cell - 20, y + cell + 30, x + cell - 2, y + cell + 48), 3, fill=sw, outline=(0, 0, 0, 40))

    dest.parent.mkdir(parents=True, exist_ok=True)
    page.save(dest, "PNG")
    print(f"sheet: {dest}")
    return rendered


def has_export(agent_id):
    """Is an avatar on hand for this bot: verified in the store, or a file in AVATARS_DIR?"""
    return find_export(agent_id)[0] is not None


def needs_collecting():
    """[(agent_id, name)] of bots whose avatar the diagram would have to guess: no shape or
    colour in their profile, and no avatar collected (or placed in AVATARS_DIR) yet."""
    return [(aid, name) for aid, name in list_agents()
            if not all(profile_look(aid)) and not has_export(aid)]


if __name__ == "__main__":
    import argparse

    for stream in (sys.stdout, sys.stderr):   # non-UTF-8 consoles (Windows) choke on arrows
        stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--sheet", help="write a contact sheet PNG of every bot's avatar")
    ap.add_argument("--check", action="store_true",
                    help="list the bots whose avatar would be guessed, so you can collect them (AGENTS.md step 5)")
    a = ap.parse_args()
    if a.check:
        todo = needs_collecting()
        if not todo:
            print("all avatars covered: every bot has a profile shape and colour, or a collected avatar")
        else:
            print(f"{len(todo)} bot(s) need their avatar collected. This is REQUIRED (AGENTS.md step 5):")
            print("their avatars would be guesses, drawn with a dashed outline and a '?'.")
            for aid, name in todo:
                print(f"  {aid}  {name}")
            print("Collect one bot at a time: collect_avatar.py --begin <id>, the bot runs UpdateAvatar copy,")
            print("then collect_avatar.py <id>.")
        print(f"(verified avatar store: {collector_dir()}{'' if AVATAR_STORE else ' (no box store; using this clone)'})")
    elif a.sheet:
        contact_sheet(a.sheet)
    else:
        ap.print_help()
        sys.exit(1)
