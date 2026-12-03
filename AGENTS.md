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

This writes `out/YYYY-MM-DD.json` with every bot on the box, named for today's date. Use the exact path it prints in every later step. Check its bot count against the bots your owner has. If it warns that a bot folder had a problem, that bot is still listed by its id: fill in its name from its history, and tell your owner about the warning. Use the owner's first name instead of `Me` only if they asked for it. If it says no bots were found, copy `examples/example.json` to `out/YYYY-MM-DD.json` and write the bot list by hand.

**This file is only a starting point.** The Orchestrator is the hub, and every other bot starts as `"idle": true` in a single "Bots" group with no lines. If you rendered it now, you'd get a page of "no activity" chips; `make_diagram.py` warns you when that happens. Steps 3 and 4 fill it in.

## 3. Find out what each bot did today

Read each bot's chat history from today, in the owner's time zone. Don't message the bots to ask what they did; their histories are enough. (The one exception is step 5, which you must do yourself for any bot with no avatar look in its profile.)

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

## 5. Avatars: REQUIRED for any bot with no avatar look in its profile

Most bots need nothing here. Each bot is drawn from its profile's `avatarShape` and `avatarColor` using the app's own outline for that shape (`avatar_shapes/`), which looks the same as its real avatar. A bot whose profile has **no shape or colour** is different: the app picks a look for it but never stores it on the box, so the diagram can only guess, and a guess is usually wrong. Find those bots:

```bash
.venv/bin/python avatars.py --check
```

If it says all avatars are covered, go to step 6. **Otherwise this step is required, not optional**: collect a real avatar for every bot it lists. A bot you skip is drawn as a stand-in with a dashed outline and a "?" badge, `make_diagram.py` prints a loud warning, and the diagram isn't final.

**This is an explicit exception to "don't message the bots" in step 3.** You, the parent bot, do it yourself with your own tools. Never hand it to an executor subagent: it can't message other bots, and a stray `UpdateAvatar` from the wrong bot corrupts the result. Do **one bot at a time**: `UpdateAvatar` with `action: "copy"` always writes the same `/workspace/profile-picture.png`, which is shared by every bot on the box and never cleared, so two bots copying at once overwrite each other, and an old picture could be mistaken for a new one.

Collected avatars live in a per-box store, `/workspace/grokbot-diagram-data/avatars/` (not a dot folder, so it survives a box replacement; a fresh clone finds it). Only `collect_avatar.py` writes there, so each bot only ever needs collecting once. Nothing in a clone's `avatars/` is copied into the store.

For each bot on the list, in turn:

1. **Begin.** Run `.venv/bin/python collect_avatar.py --begin <agent-id>`. It notes the time and the picture's current modification time, and refuses if another bot's collection is still pending.
2. **Export.**
   - **Your own avatar** (you're on the list): run `UpdateAvatar` with `action: "copy"` yourself.
   - **Another bot**: send it exactly this message (with `SendToAgent`, priority true, since you're waiting on its reply), and wait for its reply:

     > Please export your avatar once, right now: run UpdateAvatar with action "copy". That writes your avatar to /workspace/profile-picture.png. Don't change your avatar, and don't do anything else with that file. Reply "done" when the copy has finished. This is a one-off request from the bot that makes the owner's daily bot diagram.

3. **Collect.** Run `.venv/bin/python collect_avatar.py <agent-id>`. It accepts the picture only if its modification time is newer than step 1 and differs from before, the file didn't change during the copy, it is a real image, and its md5 isn't another bot's avatar. It then saves it to the store and records the time, md5, source and method in `manifest.json`. If it says `REJECTED`, read why; don't work around it. Ask the bot to copy again and retry, or `collect_avatar.py --cancel` and skip that bot.
4. Only then go to the next bot.

If a bot doesn't answer within about 10 minutes, or `UpdateAvatar` isn't available to it, run `collect_avatar.py --cancel`, skip it, and tell your owner which bots are still stand-ins. If you can't message other bots at all, do your own avatar if you're listed, and tell your owner the rest are stand-ins and that the Orchestrator can do this step. Never save `/workspace/profile-picture.png` as anyone's avatar by hand, and never put a file in the store yourself: a file the manifest doesn't vouch for is ignored.

Run `avatars.py --check` again at the end. `collect_avatar.py --status` shows what's collected. You can see every avatar with `.venv/bin/python avatars.py --sheet out/avatars-sheet.png`.

## 6. Render

```bash
.venv/bin/python make_diagram.py out/YYYY-MM-DD.json out/YYYY-MM-DD.png --no-dark
```

If any avatar is still a guess, it prints a large `WARNING` banner listing the bots and draws them with a dashed outline and a "?" badge (in `--public` copies too). Don't send that picture as final: finish step 5, or tell your owner which avatars are stand-ins. `--strict-avatars` makes it fail instead (exit 3, nothing rendered).

Options:

- Leave out `--no-dark` to also get `out/YYYY-MM-DD-dark.png`.
- `--strict-avatars` fails if any avatar would be a guess.
- `--public` applies the spec's `redact` map; see step 8.

Each render works in its own folder (`out/<name>.work/`), so you can run more than one at once.

## 7. Look at it before sending

Open the PNG and check:

- no text is cut off or overlapping
- every arrow goes between the right bots
- the "waiting" list matches what you found

Fix the spec and render again if anything is wrong. Then send the PNG to your owner.

## 8. Public copies (only when the owner asks for one to post)

Before running `--public`, read every line as a stranger would. Health, money amounts, addresses, people's names (including your owner's own name, as in "Sam's PC"), and the names of private sites or vendors must not appear. Put a safer wording for each such line in `redact.text`, as `{"exact line": "public wording"}`. Use `redact.services` to swap a bot's logos, as `{"<bot id>": ["home"]}`. Render with `--public`, open the PNG, and check again.

## Rules

- Your owner's spec, avatars and PNGs stay in `out/` and `avatars/` (both git-ignored) and the per-box avatar store. Never commit or push them.
- Don't edit files outside `out/` and `avatars/` unless the owner asks you to change how the diagram looks. Only `collect_avatar.py` writes to the avatar store.
- Next time, reuse your clone: `git pull`, then `bash setup.sh`. A fresh clone works too; collected avatars come back from the shared store.
