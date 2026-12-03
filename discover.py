#!/usr/bin/env python3
"""Write a starter spec listing every Grok Bot on this box.

  .venv/bin/python discover.py                      # -> out/YYYY-MM-DD.json (today)
  .venv/bin/python discover.py --date 2026-03-02 --user "Sam"
  .venv/bin/python discover.py --list               # just print id / name

Reads $GROKBOT_AGENTS_DIR/<agent-id>/profile.json (default /home/box/agent-data/agents).
The Orchestrator becomes the hub; every other bot starts idle in one "Bots" group with a
guessed icon. The bot running this then fills in lines / waiting / handoffs, regroups, and
renders with make_diagram.py. Nothing here reads chat history or sends anything anywhere.
"""
import argparse, datetime, json, pathlib, re, sys
import avatars as AVM

ROOT = pathlib.Path(__file__).resolve().parent

# first keyword hit in the bot's name picks its icon (names in icons/)
ICON_HINTS = [
    ("wedding", "heart"), ("care", "heartpulse"), ("health", "heartpulse"), ("doctor", "heartpulse"),
    ("apartment", "home"), ("house", "home"), ("home", "home"), ("phone", "phone"), ("call", "phone"),
    ("game", "game"), ("claude", "claude"), ("gemini", "gemini"), ("desktop", "monitor"), ("pc", "monitor"),
    ("x growth", "x"), ("twitter", "x"), ("deal", "tag"), ("shop", "tag"), ("flight", "plane"),
    ("travel", "plane"), ("trip", "plane"), ("request", "inbox"), ("mail", "inbox"), ("inbox", "inbox"),
    ("print", "printer"), ("web", "globe"), ("research", "globe"), ("calendar", "clock"), ("task", "check"),
]


def slug(name, taken):
    base = re.sub(r"[^a-z0-9]+", "", name.lower().replace(" agent", "")) or "bot"
    s, n = base, 2
    while s in taken or s == "hub":
        s, n = f"{base}{n}", n + 1
    taken.add(s)
    return s


def guess_icon(name):
    low = name.lower()
    for key, icon in ICON_HINTS:
        if key in low:
            return icon
    return "bot"


def main():
    for stream in (sys.stdout, sys.stderr):   # non-UTF-8 consoles (Windows) choke on arrows
        stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--date", help="YYYY-MM-DD (default: today)")
    ap.add_argument("--user", default="Me", help="name shown on the user node (default: Me)")
    ap.add_argument("--out", help="output path (default: out/<date>.json)")
    ap.add_argument("--list", action="store_true", help="print agent id and name, write nothing")
    a = ap.parse_args()

    agents = AVM.list_agents()
    if not agents:
        sys.exit(f"no bots found: {AVM.AGENTS_DIR} has no <agent-id>/profile.json files.\n"
                 "Set GROKBOT_AGENTS_DIR to the folder that holds them, or write the spec by hand "
                 "from examples/example.json.")
    def report_problems():
        if AVM.PROBLEMS:
            print(f"\nwarning: {len(AVM.PROBLEMS)} bot folder(s) had a problem; they're listed by id, so fill in their names:",
                  file=sys.stderr)
            for aid, why in AVM.PROBLEMS:
                print(f"    {aid}  {why}", file=sys.stderr)
    if a.list:
        for aid, name in agents:
            print(f"{aid}  {name}")
        print(f"({len(agents)} bots in {AVM.AGENTS_DIR})", file=sys.stderr)
        report_problems()
        return

    day = datetime.date.fromisoformat(a.date) if a.date else datetime.date.today()
    label = f"{day:%A}, {day:%b} {day.day}, {day.year}"
    hub_id = AVM.find_hub()
    taken, bots = set(), []
    for aid, name in agents:
        if aid == hub_id:
            continue
        bots.append({"id": slug(name, taken), "name": name, "role": "", "icon": guess_icon(name),
                     "agent": aid, "services": [], "lines": [], "waiting": [], "idle": True})
    hub = {"name": "Orchestrator", "role": "hub"}
    if hub_id:
        hub["agent"] = hub_id
    spec = {
        "date": day.isoformat(),
        "date_label": label,
        "title": "What the bots did",
        "lede": "Amber = waiting on me. Faded = no activity.",
        "foot": label,
        "user": {"name": a.user, "role": "owner"},
        "hub": hub,
        "groups": [{"id": "bots", "label": "Bots", "palette": "blue", "icon": "bot",
                    "bots": [b["id"] for b in bots]}],
        "bots": bots,
        "handoffs": [],
        "redact": {"text": {}, "services": {}},
    }
    out = pathlib.Path(a.out) if a.out else ROOT / "out" / f"{day.isoformat()}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(spec, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {out}: hub {'found' if hub_id else 'NOT found (no bot named Orchestrator)'}, {len(bots)} bots")
    for b in bots:
        print(f"  {b['id']:16s} {b['name']}  [{b['icon']}]")
    report_problems()


if __name__ == "__main__":
    main()
