---
paths:
  - "doc/**"
  - "plans/**"
  - ".claude/rules/**"
  - ".claude/skills/**"
  - ".claude/commands/**"
  - "packages/**"
  - "custom_templates/**"
  - "configuration.yaml"
  - "automations.yaml"
  - "scripts.yaml"
  - "fakesecrets.yaml"
  - "tests/**"
  - "CLAUDE.md"
  - "README.md"
---

# No local or secret data in this public repo

This repo is public. Every file, commit message and PR body is published. The single home of
this policy; other files point here.

## Never write
- Addresses: LAN/private/link-local IPs, host names (`*.local`, `*.lan`, `*.fritz.box`, DDNS),
  a URL or `host:port` of a device on the LAN, a MAC.
- Identifiers of this installation: serial numbers, portal/gateway/node ids, device URLs, pairing
  or PIN codes, account names, e-mail addresses.
- Credentials of any kind: passwords, tokens, API keys, JWTs, cookies, share links.
- Where the house is: coordinates, street, a map or weather-station id near it.
- Local paths and user names from a machine (`C:\Users\<name>`, `/home/<name>`).

## Write instead
- A role or placeholder: "the Loxone Miniserver", "the TaHoma gateway", `<ebusd-host>`,
  `<serial>`, `<portal-id>`.
- In YAML: `!secret <key>`, with a placeholder value under the same key in `fakesecrets.yaml`
  (CI copies it to `secrets.yaml`). Deploy note in the PR: the owner adds the key on the host
  BEFORE `git pull`.
- An entity id instead of the device's address.

## Allowed
Maker, model, article and firmware numbers; bus addresses (eBUS `08`, a Modbus unit id); a
protocol's default port without a host; loopback; documentation addresses (RFC 5737
`192.0.2.0/24` etc., RFC 3849 `2001:db8::/32`, `example.com`).

## Quoting output
Command output, ha-mcp answers (device info: serial, MAC, `configuration_url`), API and setup
dumps, logs and screenshots are redacted BEFORE they are written anywhere: replace each value
above with its placeholder. A redacted dump says so in its first line.

## Exceptions
A value the owner decided to keep: an inline `sensitive-ok: <why>` comment on the same line, or
a row with the why in `SENSITIVE_ALLOW` of `.github/scripts/check_knowledge_layout.py` (owner
review). Never add either on your own: ask the owner.

## Enforcement
`check_knowledge_layout.py` scans every tracked text file (CI, `ci-local.sh`, the pre-commit hook
in `.githooks/`) and prints hits masked. A hit is fixed, never silenced. A value already pushed
stays in git history: tell the owner (rotate a credential; history rewrite is their call).
