"""BlackBox • local, explicit checkpoints for Grok Build. MIT © 2026 RAMZISS."""
import argparse
import datetime
import fnmatch
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys


def git(*args):
    p = subprocess.run(["git", "-c", "core.fsmonitor=false", *args],
                       capture_output=True, timeout=45)
    if p.returncode:
        raise ValueError("Git operation failed. Use a trusted Git worktree with a first commit.")
    return p.stdout


# Apply exclusions before Git compares working files and before opening any path.
PRIVATE = (".env*", "*.env", "*.env.*", ".ssh", ".aws", ".gnupg", ".kube",
           ".npmrc", ".netrc", ".pypirc", ".git-credentials", ".docker",
           "id_rsa*", "id_ed25519*", "id_ecdsa*", "*.key", "*.pem", "*.p12",
           "*.pfx", "*.jks", "credentials*", "secrets*", ".secrets*", "*.kdbx",
           "service-account*.json", "service_account*.json", "token", "token.*")
EXCLUDE = tuple(":(exclude,glob,icase)**/" + pattern for pattern in PRIVATE)


def private_path(path):
    return any(fnmatch.fnmatchcase(part.lower(), pattern)
               for part in path.parts for pattern in PRIVATE)


def snapshot():
    # Limit scans to changed and untracked files. HEAD represents clean tracked content.
    head = git("rev-parse", "--verify", "HEAD").strip().decode()
    branch = git("rev-parse", "--abbrev-ref", "HEAD").strip().decode()
    changed = git("diff", "--no-ext-diff", "--no-textconv", "--no-renames",
                  "--name-only", "-z", "HEAD", "--", *EXCLUDE)
    extra = git("ls-files", "--others", "--exclude-standard", "-z", "--", *EXCLUDE)
    files = {}
    for raw in sorted(set((changed + extra).split(b"\0")) - {b""}):
        path = Path(os.fsdecode(raw))
        if private_path(path):
            continue
        key = path.as_posix()
        if any(ord(c) < 32 or ord(c) == 127 for c in key):
            raise ValueError("Unsupported control character in filename.")
        if path.is_symlink():
            value = "link:" + hashlib.sha256(os.fsencode(os.readlink(path))).hexdigest()
        elif not path.exists():
            value = "deleted"
        elif not path.is_file() or not path.resolve().is_relative_to(Path.cwd()):
            raise ValueError("Unsupported changed path or submodule. Inspect manually.")
        else:
            h = hashlib.sha256()
            with path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(262144), b""):
                    h.update(chunk)
            value = str(path.stat().st_mode) + ":" + h.hexdigest()
        files[key] = value
    return dict(head=head, branch=branch, files=files)


def fingerprint(state):
    return hashlib.sha256(json.dumps(state, sort_keys=True).encode()).hexdigest()


def clean(value):
    value = " ".join(value.split())
    if not value or len(value) > 500:
        raise ValueError("Provide 1–500 characters per field.")
    if re.search(r"(?i)(bearer\s+|(?:token|api[_-]?key|password|secret)\s*[:=]|gh[pousr]_|github_pat_|AKIA[A-Z0-9]{16}|xox[baprs]-|sk-[\w-]{15,}|-----BEGIN .*PRIVATE KEY)", value):
        raise ValueError("Possible credential. Remove it before recording.")
    return value


def report(events, state):
    base = events[0]
    current = fingerprint(state)
    initial = base["state"]
    before, after = initial["files"], state["files"]
    paths = {p for p in set(before) | set(after) if before.get(p) != after.get(p)}
    if state["head"] != initial["head"]:
        names = git("diff", "--no-ext-diff", "--no-textconv", "--no-renames",
                    "--name-only", "-z", initial["head"], state["head"], "--", *EXCLUDE)
        paths.update(os.fsdecode(n) for n in names.split(b"\0") if n and not private_path(Path(os.fsdecode(n))))
    drift = sorted(p for p in paths if not any(fnmatch.fnmatchcase(p, pat) for pat in base["scope"]))
    checks = {}
    failures, points = [], []
    for e in events:
        if e["kind"] == "proof":
            checks[e["item"]] = e
            if e["result"] == "fail":
                failures.append(e)
        elif e["kind"] == "checkpoint":
            points.append(e)
    results = []
    for item in base["items"]:
        e = checks.get(item)
        status = "unchecked" if not e else e["result"] if e["fingerprint"] == current else "stale"
        results.append(dict(item=item, status=status, evidence=e["note"] if e else "",
                            recorded=e["time"] if e else None))
    passed = sum(r["status"] == "pass" for r in results)
    ready = passed == len(results) and not drift
    next_step = "Review unexpected paths first." if drift else next(
        ("Recheck " + r["item"] for r in results if r["status"] != "pass"),
        "Review receipts before shipping.")
    best = next((p for p in reversed(points) if p["ready"] and p["fingerprint"] == current), None)
    historical = next((p for p in reversed(points) if p["ready"]), None)
    return dict(task=base["task"], goal=base["goal"], scope=base["scope"], exclusions=list(PRIVATE),
                branch=state["branch"], head=state["head"], fingerprint=current,
                status="recorded checks passed" if ready else "review required",
                passed=passed, total=len(results), checks=results, drift=drift,
                changed=sorted(paths), failures=failures, checkpoints=points,
                matching_checkpoint=best, last_passing_checkpoint=historical, next_step=next_step)


def render(r, action):
    lines = ["# BlackBox | " + r["task"], r["goal"]]
    if action in ("status", "receipt", "handoff", "recover", "checkpoint", "proof", "start"):
        lines += [f'{r["passed"]}/{r["total"]} recorded checks passed · {r["status"]}',
                  r["branch"] + " @ " + r["head"][:12], "Scope: " + ", ".join(r["scope"])]
        for c in r["checks"]:
            lines.append(f'- [{c["status"]}] {c["item"]}  {c["evidence"]}')
    if action in ("why", "deadends", "handoff", "recover", "receipt"):
        lines.append("## Failure history")
        for f in r["failures"][-1 if action == "why" else 0:]:
            lines.append(f'- {f["time"]} · {f["item"]} · {f["note"]}')
        if not r["failures"]:
            lines.append("No failures recorded.")
    if action in ("receipt", "drift", "handoff", "recover", "status"):
        lines += ["Changed: " + (", ".join(r["changed"]) or "none")]
    lines.append("Outside scope: " + (", ".join(r["drift"]) or "none"))
    if action in ("recover", "handoff", "receipt", "checkpoint", "status"):
        lines.append("## Checkpoints")
        for p in r["checkpoints"]:
            lines.append(f'- {p["time"]} · {p["head"][:12]} · {p["passed"]}/{r["total"]} · {p["note"]}')
        p = r["matching_checkpoint"] or r["last_passing_checkpoint"]
        if p:
            lines.append(("Matching" if r["matching_checkpoint"] else "Historical only") +
                         " passing checkpoint: " + p["note"])
        else:
            lines.append("No passing checkpoint recorded.")
        lines.append("Next: " + r["next_step"])
        lines.append("Evidence is user/agent reported. No files restored.")
    lines.append("Coverage excludes common credential paths and ignored untracked files.")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task", default="main")
    parser.add_argument("--json", action="store_true")
    sub = parser.add_subparsers(dest="action", required=True)
    start = sub.add_parser("start")
    start.add_argument("goal")
    start.add_argument("--check", action="append", required=True)
    start.add_argument("--scope", action="append", required=True)
    proof = sub.add_parser("proof")
    proof.add_argument("item")
    proof.add_argument("result", choices=["pass", "fail", "blocked"])
    proof.add_argument("note")
    sub.add_parser("checkpoint").add_argument("note")
    for name in "tasks status drift why deadends recover handoff receipt".split():
        sub.add_parser(name)
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", args.task):
        parser.error("Use letters, digits, hyphens or underscores for task IDs.")
    os.chdir(os.fsdecode(git("rev-parse", "--show-toplevel").rstrip(b"\n")))
    folder = Path(os.fsdecode(git("rev-parse", "--absolute-git-dir").rstrip(b"\n"))) / "blackbox"
    db = folder / "events.sqlite3"
    if folder.is_symlink() or db.is_symlink():
        raise ValueError("Refusing redirected storage.")
    if args.action == "start":
        folder.mkdir(mode=0o700, exist_ok=True)
    elif not db.is_file():
        raise ValueError("Start a task first.")
    conn = sqlite3.connect(db, timeout=10)
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("CREATE TABLE IF NOT EXISTS events(task TEXT, data TEXT)")
        if args.action == "tasks":
            rows = [json.loads(row[0]) for row in conn.execute(
                "SELECT data FROM events WHERE rowid IN (SELECT min(rowid) FROM events GROUP BY task)")]
            tasks = {row["task"]: row["goal"] for row in rows}
            print(json.dumps(tasks, indent=2) if args.json else
                  "\n".join(k + " · " + v for k, v in tasks.items()))
            return 0
        events = [json.loads(row[0]) for row in conn.execute(
            "SELECT data FROM events WHERE task=? ORDER BY rowid", (args.task,))]
        state = snapshot()
        event = dict(kind=args.action, task=args.task, fingerprint=fingerprint(state),
                     time=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"))
        if args.action == "start":
            if events:
                raise ValueError("Task exists. Choose another --task ID.")
            items = [clean(x) for x in args.check]
            if len(set(items)) != len(items):
                raise ValueError("Duplicate check.")
            event.update(goal=clean(args.goal), items=items, scope=[clean(s) for s in args.scope], state=state)
        elif not events:
            raise ValueError("Unknown task. Use start first.")
        elif args.action == "proof":
            if clean(args.item) not in events[0]["items"]:
                raise ValueError("Use an exact check name from status.")
            event.update(item=clean(args.item), result=args.result, note=clean(args.note))
        elif args.action == "checkpoint":
            r = report(events, state)
            event.update(note=clean(args.note), head=state["head"], passed=r["passed"],
                         ready=r["passed"] == r["total"] and not r["drift"])
        if args.action in ("start", "proof", "checkpoint"):
            conn.execute("INSERT INTO events VALUES (?,?)", (args.task, json.dumps(event)))
            events.append(event)
        r = report(events, state)
    conn.close()
    print(json.dumps(r, indent=2) if args.json else render(r, args.action))
    if args.action == "receipt" and r["status"] == "review required":
        return 1
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, sqlite3.Error, subprocess.TimeoutExpired) as exc:
        print("BlackBox:", exc, file=sys.stderr)
        sys.exit(2)
