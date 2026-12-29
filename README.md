![BlackBox by RAMZISS — The flight recorder for AI coding agents](assets/blackbox.webp)

<p align="center">
  <a href="#install-from-github"><img src="assets/badges/plugin.svg" alt="PLUGIN Grok Build" height="28"></a>
  <a href=".grok-plugin/marketplace.json"><img src="assets/badges/version.svg" alt="VERSION 0.1.1" height="28"></a>
  <a href="LICENSE"><img src="assets/badges/license.svg" alt="LICENSE MIT" height="28"></a>
  <a href="external_plugins/blackbox/tests/test_blackbox.py"><img src="assets/badges/tests.svg" alt="LINUX TESTS 11 passed" height="28"></a>
  <br>
  <a href="#try-the-recorder-without-grok"><img src="assets/badges/python.svg" alt="PYTHON 3.10+" height="28"></a>
  <a href="#command-guide"><img src="assets/badges/commands.svg" alt="COMMANDS 9" height="28"></a>
  <a href="external_plugins/blackbox/skills/blackbox/SKILL.md"><img src="assets/badges/skills.svg" alt="SKILLS 1" height="28"></a>
  <a href="#what-the-evidence-means"><img src="assets/badges/storage.svg" alt="STORAGE Local" height="28"></a>
</p>

# BlackBox

Independent plugin for Grok Build. No extra API key required.

**What worked? What failed? What changed since the last passing check?**

You fix a checkout bug. The tax test passes. Then you edit the rounding logic. Can you still trust that green check?

BlackBox links each recorded result to a Git worktree fingerprint. When the fingerprint changes, the old result becomes **stale**. A recovery report shows what to recheck, which approaches already failed and where you left off. Your files stay untouched.

[Install](#install-from-github) · [Commands](#command-guide) · [Try it locally](#try-the-recorder-without-grok) · [Privacy and limits](#what-the-evidence-means)

## Install from GitHub

Review the source before granting trust. Requires Grok Build, Git and Python 3.10+ with SQLite.

```sh
grok plugin marketplace add ramz1ss/BlackBox
grok plugin install blackbox --trust
grok plugin enable blackbox
grok inspect --json
```

## Install from the marketplace ZIP

Unzip the package. Adjust the folder name below to match the extracted directory. From its parent directory, inspect the files, then run these commands if you trust the source.

```sh
grok plugin marketplace add ./BlackBox
grok plugin install blackbox --trust
grok plugin enable blackbox
grok inspect --json
```

Open a fresh Grok Build session in a trusted Git project with at least one commit. Check /plugins for BlackBox and /skills for its skill. The commands may appear with a plugin prefix. Use the displayed names or ask in plain English.

> Use BlackBox to start task cart-tax before editing. Only cart.py and tests/* are in scope. Check that tax rounds correctly and that an empty cart totals zero. Run the relevant local tests, record the actual outcomes, save a checkpoint and show the receipt.

![A passing result becomes stale after a code edit and needs to be checked again](assets/evidence.webp)

## Command guide

| Command file | Purpose |
|---|---|
| blackbox | Start a task or inspect progress |
| checkpoint | Save a timestamp, code fingerprint and progress note |
| why | Review the most recent recorded failure |
| deadends | Read failed attempts, including subsequently fixed ones |
| recover | Identify the latest matching passing checkpoint or a historical reference |
| drift | Find changed paths outside the original scope |
| proof | Record a pass, failure or blocked check with evidence |
| handoff | Summarize the task for another session |
| receipt | Review all criteria and flag stale results |

## Try the recorder without Grok

Requires Git and Python 3.10+ with SQLite. No pip packages. Set BB to the absolute path of external_plugins/blackbox/skills/blackbox/scripts/blackbox.py inside the extracted marketplace. Run from a disposable Git project. This example uses a POSIX shell. Windows users can replace python3 with py -3 and use a PowerShell path variable.

```sh
python3 -I "$BB" --task demo start "Check the README" --check "README exists" --scope "README.md"
if test -f README.md; then
  python3 -I "$BB" --task demo proof "README exists" pass "test -f README.md returned 0"
else
  python3 -I "$BB" --task demo proof "README exists" fail "README.md missing"
fi
python3 -I "$BB" --task demo checkpoint "Initial inspection"
python3 -I "$BB" --task demo recover
python3 -I "$BB" --task demo --json receipt
python3 -I "$BB" tasks
```

Receipt returns 0 for all checks reported passing on current state with no unexpected paths, 1 for review required and 2 for errors. Other successful commands return 0. Use --json before an action for structured reports. Save redirected reports outside the worktree to avoid triggering drift.

## What the evidence means

- Recording is explicit. There are no background hooks, automatic test execution or session transcript capture. The operator or Grok supplies the outcome and note. A pass reflects the evidence supplied by the operator or agent.
- A change to HEAD, branch, or changed and nonignored untracked file fingerprints makes earlier results stale. The latest result for each check wins. Recheck after edits. Environment, dependency services, ignored files and index-only changes are outside this model. Avoid concurrent edits during scans.
- Scope uses case-sensitive Python fnmatch patterns on repository-relative paths. A star can span directories. Pre-existing changes form the baseline. Commit transitions can conservatively flag previously dirty files. Changed submodules may require manual review.
- Checkpoints store metadata only. There are no source backups, automatic rollbacks or native Grok session restores. Use Git commits for durable versions. Recovery suggests what to review next.
- Storage is plaintext in the worktree Git directory under blackbox/events.sqlite3. It contains task text, evidence notes, timestamps, paths, commit IDs and fingerprints. The helper hashes changed and nonignored untracked file contents locally, except for common credential paths. The PRIVATE list in blackbox.py excludes .env variants, key files, .ssh, .aws and other common secret names from worktree checks and drift reporting. Other filenames can still contain secrets. Git commit IDs can change even when only excluded files change. It stores no file bodies. Avoid secrets in notes. Basic credential filtering is incomplete. Review exported reports. To erase history, close all sessions and remove only that BlackBox database and its SQLite sidecars after backing up anything needed.
- The helper calls local Git and Python only. No plugin network endpoints, API keys, telemetry, MCP servers or additional credentials. Use trusted repositories since local Git settings and filters may run programs. Grok's own data handling applies to content shown to the agent.

## Development and release

From the plugin directory run `python3 -B tests/test_blackbox.py -v`. Tests use isolated temporary repositories. The Linux recorder suite passes. Live Grok Build command discovery, Windows and macOS remain unverified.

## Review boundaries

Only use a trusted worktree. No additional account, external endpoint, telemetry, credential, lifecycle hook or MCP server is needed by the recorder. It uses local Git metadata, paths and content fingerprints. It writes SQLite records under the Git directory. Review permission prompts for any separate tests Grok proposes to run. The recorder never runs commands copied from notes. Do not use it to certify changes to excluded paths.
