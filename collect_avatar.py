#!/usr/bin/env python3
"""Collect one bot's real avatar into the per-box avatar store, after checking it is really
that bot's fresh export. Only this script writes to the store.

How a bot's avatar reaches /workspace/profile-picture.png: the Grok Bot app's UpdateAvatar tool
with action "copy" writes the bot's avatar there. The file is shared by every bot on the box
and is never cleared, so it may hold anyone's avatar, or a leftover. Hence two steps, run by
the bot that is making the diagram, one bot at a time:

    collect_avatar.py --begin <agent-id>   # 1. note the picture's mtime and the time; locks out other bots
    ...the bot runs UpdateAvatar action=copy (AGENTS.md step 5 has the message to send it)...
    collect_avatar.py <agent-id>           # 2. check and collect

Step 2 accepts the picture only if its mtime is newer than the moment step 1 ran (so it was
written after you started, by the bot you asked) and differs from the mtime step 1 noted,
if the picture wasn't changed while being copied, if it's a real PNG, and if its md5 isn't the
md5 of another bot's avatar. It then copies it to <store>/<agent-id>.png and records the time,
md5, source and method in <store>/manifest.json. make_diagram.py draws only avatars whose md5
matches the manifest.

One-step form, when you know when the export happened (e.g. you asked and noted the time):
    collect_avatar.py <agent-id> --since 2026-12-02T21:30:00   # or epoch seconds
The picture must be newer than that time.

Other commands: --status (what's pending, what's collected), --cancel (drop a pending begin).
Options: --picture PATH (default $GROKBOT_PROFILE_PICTURE or /workspace/profile-picture.png),
--store DIR (default $GROKBOT_AVATAR_STORE or /workspace/grokbot-diagram-data/avatars, or ./avatars
when /workspace doesn't exist), --force (replace another bot's pending begin), --allow-duplicate
(accept an md5 another bot already has; only if the owner confirms two bots really share an avatar).
Exit status: 0 collected, 1 rejected or error.
"""
from __future__ import annotations

import argparse, datetime, json, os, pathlib, re, shutil, sys, tempfile, time

import avatars as AVM

DEFAULT_PICTURE = "/workspace/profile-picture.png"
PENDING_NAME = "pending.json"
PENDING_MAX_AGE = 30 * 60      # seconds; an older pending begin may be replaced without --force
METHOD = "UpdateAvatar copy -> collect_avatar.py"


def die(msg):
    print(f"REJECTED: {msg}", file=sys.stderr)
    sys.exit(1)


def iso(ns_or_s, ns=True):
    t = ns_or_s / 1e9 if ns else ns_or_s
    return datetime.datetime.fromtimestamp(t).astimezone().isoformat(timespec="seconds")


def stat_ns(path):
    """(mtime_ns, size) of the picture, or None if it isn't there."""
    try:
        st = os.stat(path)
        return st.st_mtime_ns, st.st_size
    except OSError:
        return None


def write_json_atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, sort_keys=True)
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)


def load_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def bot_name(agent_id):
    return dict(AVM.list_agents()).get(agent_id) or agent_id[:8]


def parse_since(text):
    try:
        return float(text)
    except ValueError:
        pass
    try:
        d = datetime.datetime.fromisoformat(text)
    except ValueError:
        die(f"--since {text!r} isn't epoch seconds or an ISO time like 2026-12-02T21:30:00")
    return d.astimezone().timestamp()   # a time without a zone is read as this box's local time


def other_md5s(store, agent_id):
    """{md5: where} for every other bot's avatar we know of: the manifest, store files, and
    this clone's avatars/ folder."""
    seen = {}
    for aid, e in AVM.read_manifest(store).items():
        if aid != agent_id and e.get("md5"):
            seen[e["md5"]] = f"manifest entry for {aid}"
    folders = {store, AVM.ROOT / "avatars", AVM.AVATARS_DIR}
    for folder in folders:
        if not folder.is_dir():
            continue
        for f in folder.glob("*.png"):
            if f.stem != agent_id and re.fullmatch(AVM.UUID_RE, f.stem):
                try:
                    seen.setdefault(AVM.md5_file(f), str(f))
                except OSError:
                    pass
    return seen


def cmd_begin(args, store):
    pending_path = store / PENDING_NAME
    old = load_json(pending_path)
    if old and old.get("id") != args.agent_id and not args.force:
        age = time.time() - old.get("began", 0)
        if age < PENDING_MAX_AGE:
            die(f"a collection for {old['id']} ({bot_name(old['id'])}) began {int(age)}s ago and isn't finished. "
                "One bot at a time: finish it, or run --cancel (or --force if it's abandoned).")
    pic = pathlib.Path(args.picture)
    before = stat_ns(pic)
    began_ns = time.time_ns()
    write_json_atomic(pending_path, {
        "id": args.agent_id, "began": began_ns / 1e9, "began_ns": began_ns, "picture": str(pic),
        "picture_before": {"mtime_ns": before[0], "size": before[1]} if before else None,
    })
    print(f"begin ok for {args.agent_id} ({bot_name(args.agent_id)}) at {iso(began_ns)}")
    print(f"  {pic}: " + (f"exists, last written {iso(before[0])} (a leftover; it won't be accepted)" if before
                          else "doesn't exist yet"))
    print("Now ask that bot to run UpdateAvatar with action \"copy\" (message text: AGENTS.md step 5),")
    print(f"wait for it to say it's done, then run: collect_avatar.py {args.agent_id}")


def cmd_cancel(store):
    p = store / PENDING_NAME
    old = load_json(p)
    if p.exists():
        p.unlink()
    print(f"cancelled the pending collection for {old.get('id')}" if old else "nothing was pending")


def cmd_status(store, args):
    print(f"store: {store}")
    old = load_json(store / PENDING_NAME)
    if old:
        print(f"pending: {old['id']} ({bot_name(old['id'])}), began {iso(old['began_ns'])}")
    else:
        print("pending: none")
    man = AVM.read_manifest(store)
    print(f"collected: {len(man)}")
    for aid, e in sorted(man.items(), key=lambda kv: kv[1].get("collected_at", "")):
        ok = AVM.verified_avatar(aid, store) is not None
        print(f"  {aid}  {e.get('name') or ''}  {e.get('collected_at')}  md5 {e.get('md5', '')[:12]}  "
              f"{'ok' if ok else 'FILE MISSING OR CHANGED, will not be drawn'}")
    pic = pathlib.Path(args.picture)
    st = stat_ns(pic)
    print(f"picture {pic}: " + (f"last written {iso(st[0])}, md5 {AVM.md5_file(pic)[:12]}" if st else "doesn't exist"))


def cmd_finish(args, store):
    aid, pic = args.agent_id, pathlib.Path(args.picture)
    pending_path = store / PENDING_NAME
    pending = load_json(pending_path)

    if args.since is not None:
        since_ns = int(parse_since(args.since) * 1e9)
        prior_ns = None
        how = f"newer than --since {args.since}"
    else:
        if not pending:
            die(f"no collection is pending. Run `collect_avatar.py --begin {aid}` BEFORE asking the bot to "
                "export (or pass --since TIME), so the picture's age can be checked.")
        if pending.get("id") != aid:
            die(f"the pending collection is for {pending.get('id')} ({bot_name(pending['id'])}), not {aid}. "
                "One bot at a time: finish that one, or run --cancel.")
        if pending.get("picture") != str(pic):
            die(f"--begin watched {pending.get('picture')}, but you pointed at {pic}")
        since_ns = pending["began_ns"]
        prior = pending.get("picture_before")
        prior_ns = prior["mtime_ns"] if prior else None
        how = f"newer than the --begin at {iso(since_ns)}"

    st = stat_ns(pic)
    if not st:
        die(f"{pic} doesn't exist: the bot hasn't exported yet (or UpdateAvatar copy failed).")
    mtime_ns, size = st
    if mtime_ns <= since_ns:
        die(f"{pic} was last written {iso(mtime_ns)}, which is not {how}. It's a leftover from an earlier copy, "
            "not this bot's export. Ask the bot to run UpdateAvatar copy again, then retry.")
    if prior_ns is not None and mtime_ns == prior_ns:
        die(f"{pic} has the same modification time as before --begin; it wasn't re-written.")
    if size < 64:
        die(f"{pic} is only {size} bytes.")

    try:
        from PIL import Image
        with Image.open(pic) as im:
            im.verify()
        with Image.open(pic) as im:
            w, h = im.size
    except Exception as e:
        die(f"{pic} isn't a readable image ({type(e).__name__}: {e}).")
    if w < 64 or h < 64:
        die(f"{pic} is only {w}x{h}.")

    store.mkdir(parents=True, exist_ok=True)
    fd, tmpname = tempfile.mkstemp(dir=store, prefix=f".{aid}.", suffix=".tmp")
    os.close(fd)
    tmp = pathlib.Path(tmpname)
    try:
        shutil.copyfile(pic, tmp)
        src_md5, copy_md5 = AVM.md5_file(pic), AVM.md5_file(tmp)
        if stat_ns(pic) != (mtime_ns, size) or src_md5 != copy_md5:
            die(f"{pic} changed while it was being copied (another bot ran UpdateAvatar?). "
                "Nothing was collected. Make sure only one bot copies at a time, then --begin again.")
        dupes = other_md5s(store, aid)
        if src_md5 in dupes and not args.allow_duplicate:
            die(f"this picture (md5 {src_md5[:12]}) is identical to another bot's avatar ({dupes[src_md5]}). "
                f"It's most likely that bot's export, not {aid}'s. Nothing was collected.")
        dest = store / f"{aid}.png"
        os.chmod(tmp, 0o644)
        os.replace(tmp, dest)
    finally:
        tmp.unlink(missing_ok=True)

    manifest = load_json(store / AVM.MANIFEST_NAME) or {}
    manifest.setdefault("version", 1)
    manifest.setdefault("avatars", {})[aid] = {
        "file": dest.name,
        "md5": src_md5,
        "name": bot_name(aid),
        "collected_at": iso(time.time(), ns=False),
        "source": str(pic),
        "source_mtime": iso(mtime_ns),
        "checked": how,
        "method": METHOD,
    }
    write_json_atomic(store / AVM.MANIFEST_NAME, manifest)
    if pending and pending.get("id") == aid:
        pending_path.unlink(missing_ok=True)
    print(f"collected {aid} ({bot_name(aid)}): {dest}")
    print(f"  md5 {src_md5}, picture written {iso(mtime_ns)} ({how}), {w}x{h}")


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Collect a bot's real avatar into the per-box store, with checks.",
                                 epilog=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("agent_id", nargs="?", help="the bot's agent id (avatars.py --check lists them)")
    ap.add_argument("--begin", action="store_true", help="step 1: run BEFORE the bot exports")
    ap.add_argument("--since", help="one-step form: the picture must be newer than this time (ISO or epoch seconds)")
    ap.add_argument("--cancel", action="store_true", help="drop the pending begin")
    ap.add_argument("--status", action="store_true", help="show what's pending and collected")
    ap.add_argument("--picture", default=os.environ.get("GROKBOT_PROFILE_PICTURE", DEFAULT_PICTURE))
    ap.add_argument("--store", help="avatar store folder (default: the box store, or ./avatars)")
    ap.add_argument("--force", action="store_true", help="replace another bot's pending begin")
    ap.add_argument("--allow-duplicate", action="store_true", help="accept an md5 another bot already has")
    args = ap.parse_args()

    store = pathlib.Path(args.store) if args.store else AVM.collector_dir()
    if args.cancel:
        return cmd_cancel(store)
    if args.status:
        return cmd_status(store, args)
    if not args.agent_id:
        ap.error("an agent id is required")
    if not re.fullmatch(AVM.UUID_RE, args.agent_id):
        die(f"{args.agent_id!r} isn't an agent id (looks like 00000000-0000-4000-8000-000000000000; see avatars.py --check)")
    if args.agent_id not in dict(AVM.list_agents()):
        print(f"warning: {args.agent_id} isn't a bot on this box ({AVM.AGENTS_DIR})", file=sys.stderr)
    if args.begin:
        return cmd_begin(args, store)
    return cmd_finish(args, store)


if __name__ == "__main__":
    main()
