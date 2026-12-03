# grokbot-diagram

A daily picture of what your Grok Bots did: who worked on what, which bot handed work to which, and what's waiting on you. Your own bot installs and runs it. Send it the one line under [Use it](#use-it) and it follows [AGENTS.md](AGENTS.md). If you'd rather run the commands yourself, see [Run it yourself](#run-it-yourself).

Forked from [caru-ini/stack-diagram](https://github.com/caru-ini/stack-diagram) by caru-ini, and adapted for Grok Bots. The diagram style and rendering pipeline are theirs. See [Credits](#credits).

![A real day of Grok Bots](examples/real-day.png)

A real day (Dec 1, 2026) from 13 Grok Bots, with their own avatars. A smaller made-up example, which you can rebuild from this repo, is in [examples/example-avatars.png](examples/example-avatars.png).

## Use it

Send any of your Grok Bots something like:

> Clone https://github.com/tarmacjupiter/grokbot-diagram, read AGENTS.md, and make today's diagram for me.

The Orchestrator works best, because it can message your other bots when an avatar needs collecting.

The bot then:

1. sets up the repo (`setup.sh`)
2. finds your bots (`discover.py`)
3. reads their chat histories from today
4. fills in a JSON spec
5. collects the real avatar of any bot whose profile has no shape or colour (`collect_avatar.py`; required, one bot at a time)
6. renders the PNG (`make_diagram.py`)
7. checks the PNG and sends it to you

The full steps it follows are in [AGENTS.md](AGENTS.md).

Some other requests that work:

- "Make a public copy I can post." The bot rewords anything private first.
- "Add our real avatars." The bot collects each one, one bot at a time.

**Avatars come out right without collecting only for bots that have a shape and a colour in their profile.** Each such bot is drawn from its profile's avatar shape and colour, using the app's own outline for each shape (`avatar_shapes/`), which is identical to its real avatar. A bot whose profile has **no shape or colour** (the app picks its look without storing it anywhere a bot can read) can only be guessed, and a guess is often wrong. So collecting is **required** for those bots: `avatars.py --check` lists them, and your bot collects each real avatar once with `collect_avatar.py`, one bot at a time (AGENTS.md step 5). Collected avatars are kept in a per-box store, `/workspace/grokbot-diagram-data/avatars/`, so later diagrams, even from a fresh clone, already have them.

Until a bot is collected, its avatar is drawn as an obvious stand-in, with a dashed outline and a "?" badge (also in `--public` copies), and `make_diagram.py` prints a loud warning. `--strict-avatars` makes the render fail instead.

### A dedicated diagram bot

To give this its own bot, or to share one with other people, create a Grok Bot and paste this as its description:

> You make a daily diagram of what the owner's Grok Bots did, using https://github.com/tarmacjupiter/grokbot-diagram. When asked, clone it into /workspace/grokbot-diagram (or `git pull` if it's already there), read its AGENTS.md, and follow every step in order. Send the owner the PNG it makes, and nothing else leaves the box: never push, post or upload anything, and only make a public copy when the owner asks for one. If you can't message other bots, still make the diagram, and tell the owner which avatars are guesses so they can ask the Orchestrator to collect them.

Then ask it "make today's diagram". Nothing in the description is tied to one person's bots.

## Privacy

Nothing in this repo uploads or publishes anything. Your spec, avatars and PNGs stay in `out/`, `avatars/` and the per-box avatar store on your bot's computer. Both folders are git-ignored. A public copy (`--public`) replaces lines you list in the spec's `redact` map. The bot is told to check every line for health, money, addresses and other people's names before you post.

## Run it yourself

```bash
bash setup.sh                                  # venv + playwright + pillow + chromium
.venv/bin/python discover.py                   # writes out/<today>.json and prints the path
D=out/$(date +%F)                              # today's file, e.g. out/2026-12-02
# ...fill in $D.json first: lines, waiting, groups, handoffs (AGENTS.md steps 3-4)
.venv/bin/python make_diagram.py $D.json $D.png                     # light + dark
.venv/bin/python make_diagram.py $D.json $D-public.png --public --no-dark

# the made-up example:
.venv/bin/python make_diagram.py examples/example.json out/example.png --avatars examples/avatars --no-dark
```

`discover.py` only lists your bots. Each one starts idle in a single group, so render after you've filled in the day.

Options:

- `--no-dark`: light version only.
- `--avatars DIR`: folder of avatar PNGs named `<agent-id>.png` (default `./avatars`). Verified avatars in the per-box store are used first.
- `--strict-avatars`: fail (exit 3, nothing rendered) if any avatar would be a guess.
- `--keep-html`: keep the work files.
- `GROKBOT_AGENTS_DIR`: where `discover.py` looks for bot profiles (default `/home/box/agent-data/agents`).
- `GROKBOT_AVATAR_STORE`: the verified avatar store (default `/workspace/grokbot-diagram-data/avatars`, or `./avatars` where there is no `/workspace`; `""` turns the box store off).

### Collecting an avatar

```bash
.venv/bin/python avatars.py --check                       # which bots need it
.venv/bin/python collect_avatar.py --begin <agent-id>     # 1. before the bot exports
# 2. that bot runs UpdateAvatar with action "copy" (writes /workspace/profile-picture.png)
.venv/bin/python collect_avatar.py <agent-id>             # 3. check and collect
```

`/workspace/profile-picture.png` is shared by every bot on the box and never cleared, so step 3 accepts it only if it was written after step 1 (newer modification time, unchanged during the copy), is a real image, and isn't identical to another bot's avatar. It copies the picture into the store and records the time, md5, source and method in the store's `manifest.json`. Only avatars the manifest vouches for are drawn from the store; a stray file there is ignored. `--since TIME` is a one-step form, `--status` and `--cancel` do what they say, and `--help` has the rest.

## Tests

```bash
bash setup.sh && bash tests/smoke.sh     # ends with SMOKE OK
```

The smoke test checks these things:

- the example renders with all 8 avatars
- `discover.py` finds the bots and the hub on a fake box
- `--public` swaps in the redact wording
- a broken spec is rejected
- guessed avatars are marked, and `--strict-avatars` fails on them
- `collect_avatar.py` accepts a fresh export, and rejects a leftover, a duplicate and a missing `--begin`

GitHub Actions runs it on every push, on a fresh Ubuntu machine. Each run's renders can be downloaded as the `renders` artifact.

## Spec format

```jsonc
{
  "date_label": "Monday, Mar 2, 2026",          // shown at the top
  "title": "What the bots did",                 // optional
  "lede": "one short sentence",                 // optional
  "foot": "Monday, Mar 2, 2026",                // optional
  "user": {"name": "Me", "role": "owner"},
  "hub":  {"name": "Orchestrator", "role": "hub", "agent": "<agent id>"},  // agent: optional, found by name
  "icons": {"heart": "lucide/heart"},           // optional: fetch missing icons by name
  "groups": [{"id": "life", "label": "Home & life", "palette": "warm|green|violet|blue",
              "icon": "home", "bots": ["errands"]}],
  "bots": [
    {"id": "errands", "name": "Errand Agent", "role": "to-dos", "icon": "check",
     "agent": "<agent id>",                     // optional: links the bot's avatar
     "services": ["gmail"],                     // optional: up to ~3 logos, top-right of the card
     "lines": ["what it did"],                  // 1-3 short lines
     "waiting": ["what you need to do"]},       // optional
    {"id": "phone", "name": "Phone Agent", "icon": "phone", "idle": true}  // faded "no activity"
  ],
  "handoffs": [
    {"from": "hub", "to": "errands", "label": "inbox sweep"},   // Orchestrator -> bot (label <= ~14 chars)
    {"from": "coder", "to": "artist", "label": "icon request"}  // bot -> bot
  ],
  "redact": {                                   // used only with --public
    "text": {"exact line": "public wording"},
    "services": {"errands": ["home"]},          // swap a bot's logos
    "drop_services": false                      // true = no logos at all
  }
}
```

Rules:

- Every bot is in exactly one group.
- A bot is active if it has `lines` or `waiting` and isn't marked `idle`.
- `hub` is a reserved id.
- Groups are drawn in the order listed.

Icons ship in `icons/`. To add more, run `python skill/scripts/fetch_icons.py icons name:svgl-slug "name2:lucide/icon-name"` (needs network).

## How it works

The repo is not an installable skill, and there's no `SKILL.md`. The `skill/` folder only holds the renderer pieces that came from stack-diagram, which kept them in a skill folder; [skill/README.md](skill/README.md) lists them. A bot uses this repo by reading [AGENTS.md](AGENTS.md).

`make_diagram.py` lays the cards out in normal HTML flow and opens the page in headless Chromium to measure every box. It then draws right-angle arrows from those measurements. `skill/scripts/build.py` packs the fonts and icons into one self-contained HTML file, and `skill/scripts/render_png.py` takes the screenshot.

`avatars.py` turns each avatar export into a mark for the diagram. It fills the silhouette with the export's own color and fills the eye holes dark. A black avatar is drawn off-white, which matches how the app shows it.

Known limits:

- Bot-to-bot arrows between cards that aren't next to each other use a lane on the right and have no label.
- With many active bots, the default theme gets tall. Width is capped at 1600px.

## Credits

This project is more or less a fork of **[caru-ini/stack-diagram](https://github.com/caru-ini/stack-diagram)** by caru-ini (MIT). From it come the diagram style, the HTML build step, the Chromium PNG renderer, the icon fetcher and the bundled fonts. [skill/README.md](skill/README.md) lists which files came from it and what changed, and its license is kept in [skill/LICENSE](skill/LICENSE). Thank you, caru-ini.

The avatar outlines in `avatar_shapes/` and the example avatars in `examples/avatars/` are Grok Bot app avatar art, taken from the author's own bots' exports. Logos come from svgl, devicon, Lucide and official sources. The fonts (Geist, JetBrains Mono) are under the OFL; their licenses are in `skill/assets/fonts/`. This repo is MIT ([LICENSE](LICENSE)).
