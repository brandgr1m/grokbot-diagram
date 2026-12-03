# skill/: from caru-ini/stack-diagram

This folder comes from [caru-ini/stack-diagram](https://github.com/caru-ini/stack-diagram) by caru-ini, MIT licensed (see [LICENSE](LICENSE)). grokbot-diagram is more or less a fork of that project: the diagram look (logo tiles, grouped containers, right-angle arrows, graph-paper canvas), the build step that packs fonts and icons into one HTML file, the Chromium PNG renderer and the icon fetcher all come from it.

| File | From upstream `skills/stack-diagram/` |
|---|---|
| `scripts/build.py`, `scripts/render_png.py` | unchanged |
| `scripts/fetch_icons.py` | modified |
| `assets/fonts/*` (Geist, JetBrains Mono and their OFL licenses) | unchanged |
| `assets/generic/*.svg` | unchanged |
| `assets/template.original.html`, `assets/base.css` | adapted from `assets/template.html` (its styles and tokens) |
| `assets/activity.css` | new here: the bot-activity layout (cards, groups, waiting panel, avatars) |

The rest of the repo (`make_diagram.py`, `avatars.py`, `discover.py`, `AGENTS.md`) is grokbot-diagram's own code, built on top of these pieces.
