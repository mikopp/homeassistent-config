# Plan: no local or secret data in the public repo

## Status
- [x] Audit done: tracked files on master and all remote branches, full history, knowledge rules and skills (session 2026-12-13)
- [x] Step 1 rule `.claude/rules/no-sensitive-data.md`
- [x] Step 2 pointers in knowledge homes and device templates (`.claude/rules/devices.md` skipped:
  at its warn level; the device templates it points to carry the hint)
- [x] Step 3 automated check in `check_knowledge_layout.py`, `.githooks/pre-commit` and
  `.githooks/commit-msg`, README; D6 (local literal denylist) declined
- [x] Step 4 current hits on this branch fixed; `pergola/frost-lock` still holds Somfy node ids and
  device URLs (owner's branch: redact there before it merges, the check now fails it)
- [ ] Step 5 Close (after merge)
- Owner to-dos: add `loxone_send_url` to `secrets.yaml` on the host BEFORE
  `git pull`; `git config core.hooksPath .githooks`; enable GitHub secret scanning + push protection.
- D7 DECIDED: the ebusd example config is skipped by path (`SENSITIVE_SKIP_FILES`); owner confirmed
  it holds only examples, no real data.

This plan names hits by file and kind only. It must never quote a value it is meant to remove.

## Overview
The repo is public. The audit found no token, password, key, JWT, MAC or personal e-mail in any
pushed ref, and `secrets.yaml` was never committed. It did find:

| Kind | Where (tracked, master) | Fix |
|---|---|---|
| Loxone Miniserver LAN IP | `configuration.yaml` `rest_command` URL | whole URL template via `!secret`; placeholder in `fakesecrets.yaml`; unused `update_loxone` removed |
| Victron GX portal id (MAC-derived) | `packages/victron.yaml` topics, `doc/victron/*`, 4 test files | keep, allowlist the literal (D1) |
| go-e charger serial | `doc/energy/notes.md` (energy note) | `<serial>` placeholder |
| Somfy io node ids | pergola device README, setup-devices JSON dump | drop from README; redact in dump |
| Linz city-centre coordinates | `tests/e2e/stage.py` and 3 mentions | keep, allowlist (D2) |
| Venus OS default `.local` host name | `packages/victron.yaml` `configuration_url` | `sensitive-ok` marker or drop |
| Gemini share link | `doc/sources/pergola/gemini-conversation-slat-formulas.md` | remove the link line (D5) |
| `.claude/settings.local.json` tracked despite `.gitignore` | repo root `.claude/` | `git rm --cached` |

Also: the Somfy gateway LAN address is in the history of `pergola/frost-lock` only (already removed
from its tree); local `refs/agents/*` checkpoint refs hold an unredacted Somfy dump but were never
pushed.

Root cause on the knowledge side: no general rule forbids local values (only the `ebusd` skill has
one), and several homes invite them: `doc/KNOWLEDGE.md` K-9 "how it is reached / addressing",
`doc/devices/_template/*` (interface, access, type plate, raw evidence output), `device-knowledge`
taking identity from ha-mcp device info (serial, MAC, `configuration_url`), `record-learning`
without a "never record" item. The layout check runs only after a push.

## Design
- One home for the policy: a new auto-loading rule; other homes only point to it (K-1.1, no copies).
- Agents write a role or placeholder (`<ebusd-host>`, "the TaHoma gateway", `<serial>`), `!secret`,
  or an entity id. Allowed: maker/model/article no., bus addresses (eBUS `08`, Modbus unit id), a
  default port without a host, loopback, RFC 5737/3849 documentation addresses.
- Enforcement in `check_knowledge_layout.py` (K-8), run by CI, `ci-local.sh` and a pre-commit
  hook so a leak is caught before it is pushed. Hits are printed masked (CI logs are public).

## Step 1 – Rule [DONE]
- Create `.claude/rules/no-sensitive-data.md` (paths: `doc/**`, `plans/**`, `.claude/rules|skills|commands/**`,
  `packages/**`, `custom_templates/**`, `configuration.yaml`, `tests/**`, `CLAUDE.md`, `README.md`).
  Content: banned kinds, what to write instead, what stays allowed, redact command output / ha-mcp
  answers / API dumps before quoting, exception marker `sensitive-ok: <why>`. Under the 4,000 rule cap.

## Step 2 – Pointers and templates [DONE]
Depends on Step 1.
- `doc/KNOWLEDGE.md`: rules row in the homes table, one bullet in K-1, K-9 "addressing" limited to bus
  address / circuit / unit id, K-8 names the new scan. Warn-level overshoot accepted (D4).
- `record-learning`: "Do NOT record" item; "how it is reached" by role.
- `device-knowledge`: identity without serial/MAC/`configuration_url`/host; access path by role;
  evidence without host, address, serial or token.
- `ebusd`: one pointer line under `## Never`.
- `doc/devices/_template/{README,access,interface,evidence}.md`: field hints say "by role, no IP,
  host, port, serial".
- `.claude/rules/devices.md` (near its warn level): pointer only if it fits.
- `CLAUDE.md`: constraint 9 for commits and PR bodies, which no file rule reaches; warn-level overshoot accepted (D3).

## Step 3 – Automated check [DONE]
Depends on Step 1.
- `check_sensitive()` in `.github/scripts/check_knowledge_layout.py`, stdlib only: private/link-local
  IPv4/IPv6, LAN/DDNS host names, URL with host:port, MAC, JWT, long hex, high-entropy token, literal
  credential (not `!secret`/template/placeholder), serial/portal/gateway id, coordinates, e-mail.
  Exceptions: inline `sensitive-ok: <why>` or a reviewed `SENSITIVE_ALLOW` table. Scans all tracked
  text files incl. background and sources. Output masked.
- Local literal denylist (gitignored file of the owner's real values): declined (D6).
- Tune against the repo for false positives (version strings like `26.1.26.1`, test names, SHAs) before
  making it an error; then error from day one, hits fixed in Step 4 of the same PR.
- `.githooks/pre-commit` running the check; owner enables with `git config core.hooksPath .githooks`.
- Rename the step in `knowledge-layout.yml`; docstring bullet.
- Recommend enabling GitHub secret scanning + push protection (owner, repo settings).

## Step 4 – Fix current hits [DONE]
Depends on Step 3 (the check proves they are gone) and D1–D5.
- Loxone: `url: !secret loxone_send_url` (`update_loxone` had no caller in repo or live HA: removed); verify a templated URL from `!secret`
  still renders at the pinned HA version (source check + `check_config` / e2e boot). Deploy note: owner
  adds the key to `secrets.yaml` on the host BEFORE `git pull`.
- go-e serial, Somfy node ids, Venus OS default host name, coordinates, portal id per decisions.
- `git rm --cached .claude/settings.local.json`; drop the contradictory `.claude/settings.json` line
  from `.gitignore` if it is tracked on purpose.
- Full `.github/scripts/ci-local.sh` (and `--e2e` for the Loxone secret) before pushing.

## Owner decisions
- D1 DECIDED: allowlist the Victron portal id in `SENSITIVE_ALLOW` (why: useless without VRM login or LAN
  access). Owner checks the GX is linked to their own VRM account, so nobody else can claim it.
- D2 DECIDED: keep the coordinates, allowlist them (Linz centre; the home is elsewhere in the same state).
- D3 DECIDED: add constraint 9 to `CLAUDE.md`, accepting its warn-level overshoot.
- D4 DECIDED: accept the `doc/KNOWLEDGE.md` warn-level overshoot.
- D5 DECIDED: remove the Gemini share link. Owner confirmed the ebusd skill's tracked example config
  template holds only placeholders.
- D6 DECLINED: no local literal denylist; the pattern scan stays the only automated check.
- History rewrite: not planned (private IPs only). After merge, delete `pergola/frost-lock` on GitHub
  once merged; owner may delete the local `refs/agents/*` refs.

## Knowledge homes updated
New rule `.claude/rules/no-sensitive-data.md`; `doc/KNOWLEDGE.md` (K-1, K-8, K-9); skills
`record-learning`, `device-knowledge`, `ebusd`; `doc/devices/_template/`; possibly `CLAUDE.md`,
`.claude/rules/devices.md`. No package design doc changes.

## Step 5 – Close [TODO]
- Close: per `doc/KNOWLEDGE.md#K-6`. Confirm the check passes on master after merge, pointers in place,
  sizes within caps (K-1.2), then delete this plan.
