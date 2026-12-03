#!/usr/bin/env python3
"""Make a fake Grok Bot box for tests: DIR/agents/<id>/profile.json (+ DIR/avatars/<id>.png).

  python tests/make_fake_box.py DIR            # profiles only, so stand-in marks are used
  python tests/make_fake_box.py DIR --exports  # also write single-colour stencil exports
"""
import json, pathlib, sys

# (id, name, avatarShape, avatarColor, export rgb)
BOTS = [
    ("f0000001-0000-4000-8000-000000000001", "Orchestrator", "blob", "black", (0, 0, 0)),
    ("f0000002-0000-4000-8000-000000000002", "Flight Agent", "cloud", "cyan", (28, 195, 176)),
    ("f0000003-0000-4000-8000-000000000003", "Wedding Agent", "star", "black", (0, 0, 0)),
    ("f0000004-0000-4000-8000-000000000004", "Desktop Agent", "square", "gray", (149, 149, 149)),
    ("f0000005-0000-4000-8000-000000000005", "Phone Agent", "teardrop", "brown", (162, 121, 82)),
    ("f0000006-0000-4000-8000-000000000006", "Request Desk", "house", "yellow", (255, 175, 56)),
    ("f0000007-0000-4000-8000-000000000007", "X Growth", "", "", (255, 62, 81)),
]


def main():
    root = pathlib.Path(sys.argv[1])
    exports = "--exports" in sys.argv
    for aid, name, shape, color, rgb in BOTS:
        d = root / "agents" / aid
        d.mkdir(parents=True, exist_ok=True)
        (d / "profile.json").write_text(json.dumps({"name": name, "avatarShape": shape, "avatarColor": color}))
        if exports:
            from PIL import Image, ImageDraw
            im = Image.new("RGBA", (512, 512), (0, 0, 0, 0))
            dr = ImageDraw.Draw(im)
            dr.ellipse((60, 60, 452, 452), fill=rgb + (255,))
            dr.ellipse((170, 200, 230, 260), fill=(0, 0, 0, 0))
            dr.ellipse((282, 200, 342, 260), fill=(0, 0, 0, 0))
            (root / "avatars").mkdir(exist_ok=True)
            im.save(root / "avatars" / f"{aid}.png")
    print(f"fake box: {len(BOTS)} bots in {root / 'agents'}{' + exports' if exports else ''}")


if __name__ == "__main__":
    main()
