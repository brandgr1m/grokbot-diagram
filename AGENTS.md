# Instructions for the Grok Bot making the diagram

You were asked to use this repo to make a picture of what your owner's bots did today. Follow these steps in order. Run every command from the repo folder. Nothing in this repo uploads or publishes anything, and you must not either: the PNG goes to your owner in chat and nowhere else.

## 1. Set up (first time, and again if `.venv` is missing)

```bash
bash setup.sh
```

The last line must say `SETUP OK`. If it says `SETUP FAILED`, tell your owner what the line before it says and stop.

## 2. Make the starter spec

```bash
.venv/bin/python discover.py --user "Me"
```

This writes `out/YYYY-MM-DD.json` with every bot on the box, named for today's date. Use the exact path it prints in every later step. Use the owner's first name instead of `Me` only if they asked for it. If it says no bots were found, copy `examples/example.json` to `out/YYYY-MM-DD.json` and write the bot list by hand.

**This file is only a starting point.** The Orchestrator is the hub, and every other bot starts as `"idle": true` in a single "Bots" group with no lines. If you rendered it now, you'd get a page of "no activity" chips; `make_diagram.py` warns you when that happens. Steps 3 and 4 fill it in.

## 3. Find out what each bot did today

Read each bot's chat history from today, in the owner's time zone. Don't message the bots to ask; their histories are enough.

- **Tools.** Call `ReadTranscript` with each bot's `agent` id (`.venv/bin/python discover.py --list` prints every id with its name). `SearchTranscripts` helps find earlier parts of a busy day. If you have neither tool, nor any other way to read other bots' histories, stop and tell your owner; don't guess at what the bots did.
- **Page back to midnight.** One read returns only about the last 50–70 messages. Keep paging back through each history until the timestamps go past midnight, so you don't miss the morning.
- **Timestamps.** Only the owner's messages carry timestamps. A bot's reply belongs to the day of the owner message just before it.
- **Skip housekeeping.** A bot whose only activity today was copying its avatar for this diagram counts as idle. Anything the owner asked a bot to do counts as real work, even if it's about this diagram (a redesign, a test run, copying the tool to a PC).

For each bot, note:

- **What it did or produced.** Outcomes, not process. Example: "Booked the dentist for Mar 9", not "Checked the calendar and then searched for times".
- **Anything waiting on the owner.** Only a decision or action that only the owner can take, such as approving, paying, picking, or replying.
- **Handoffs.** These are times the Orchestrator started or assigned work for a bot, or one bot asked another for something. Include only ones that happened today.
- **Services it used.** These are real connections or sites, such as Gmail or Google Sheets, that appear in the history.

A bot with nothing today stays idle.

## 4. Fill in the spec

Edit `out/YYYY-MM-DD.json`:

- **Active bots.** Remove `"idle": true` and set `lines` to 1–3 short lines, about 60 characters or less each, in plain words. Set `waiting` if something is waiting on the owner. Add a 1–2 word `role`, such as `"trips"`.
- **`services`.** Up to 3 names of files in `icons/` (`ls icons`). Only list services the bot really used. To add one that's missing, run `.venv/bin/python skill/scripts/fetch_icons.py icons name:svgl-slug` or `"name:lucide/icon-name"`.
- **`groups`.** Split the bots into 2–5 groups that make sense to the owner, such as "Home & life", "Making things" and "Online". Each bot goes in exactly one group. Put active bots first in each group. `palette` is one of `warm`, `green`, `violet` or `blue`. `icon` is any name in `icons/`.
- **`handoffs`.** Use `{"from": "hub", "to": "<bot id>", "label": "<= 14 chars"}` for the Orchestrator, and `{"from": "<bot id>", "to": "<bot id>", "label": "..."}` for bot to bot.
- Keep the `agent` ids that discover.py wrote; they connect each bot to its avatar.

`examples/example.json` shows a finished spec, and the README has the full field list.

## 5. Avatars (optional, makes it look like the app)

You usually don't need this step. Without exports, each bot is drawn from its profile's `avatarShape` and `avatarColor` using the app's own outline for that shape (`avatar_shapes/`), which looks the same as its real avatar. A bot whose profile has no shape or colour is different: the app picks a look for it but never stores it on the box, so the diagram can only guess. `make_diagram.py` lists those bots by name and id at the end of its output. Collect real avatars for exactly those bots (and any others only if the owner asks). Put each export in `avatars/<agent-id>.png`. Do it **one bot at a time**: `UpdateAvatar` with `action: "copy"` always writes the same `/workspace/profile-picture.png`, so two bots copying at once overwrite each other's pictures.

0. Run `mkdir -p avatars` in the repo folder; it's git-ignored, so a fresh clone may not have it (`setup.sh` makes it too). If `/workspace/profile-picture.png` already exists, it belongs to whichever bot copied last. Never save it as anyone's avatar.
1. Before asking bot N, note the picture's modification time: `stat -c %Y /workspace/profile-picture.png` (skip if the file doesn't exist).
2. Ask only bot N to run `UpdateAvatar` `copy`, then right away run `cp /workspace/profile-picture.png <repo>/avatars/<its agent id>.png`, and reply with the `md5sum` of both files. It must not change its avatar.
3. Check that the two hashes match, that the picture's modification time is newer than the one you noted in step 1 (so bot N really wrote it, even if it's identical to an older copy of the same bot's avatar), and that no other bot's file in `avatars/` has the same hash. Only then move on to bot N+1.

If `UpdateAvatar` isn't available to you or to a bot, skip that bot; it keeps its stand-in. Don't use a picture you can't trace to that bot's own copy.

Once they're in `avatars/`, the next render uses them. You can check them all with `.venv/bin/python avatars.py --sheet out/avatars-sheet.png`.

## 6. Render

```bash
.venv/bin/python make_diagram.py out/YYYY-MM-DD.json out/YYYY-MM-DD.png --no-dark
```

Options:

- Leave out `--no-dark` to also get `out/YYYY-MM-DD-dark.png`.
- `--public` applies the spec's `redact` map; see step 8.

Each render works in its own folder (`out/<name>.work/`), so you can run more than one at once.

## 7. Look at it before sending

Open the PNG and check:

- no text is cut off or overlapping
- every arrow goes between the right bots
- the "waiting" list matches what you found

Fix the spec and render again if anything is wrong. Then send the PNG to your owner.

## 8. Public copies (only when the owner asks for one to post)

Before running `--public`, read every line as a stranger would. Health, money amounts, addresses, other people's names, and the names of private sites or vendors must not appear. Put a safer wording for each such line in `redact.text`, as `{"exact line": "public wording"}`. Use `redact.services` to swap a bot's logos, as `{"<bot id>": ["home"]}`. Render with `--public`, open the PNG, and check again.

## Rules

- Your owner's spec, avatars and PNGs stay in `out/` and `avatars/`. Both are git-ignored. Never commit or push them.
- Don't edit files outside `out/` and `avatars/` unless the owner asks you to change how the diagram looks.
- To update the repo later, run `git pull` and then `bash setup.sh` again.
