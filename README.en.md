# CCSwitch Operations

![License](https://img.shields.io/github/license/RuriLothlorien/CCSwitch-operations)
![Release](https://img.shields.io/github/v/release/RuriLothlorien/CCSwitch-operations)
![Python](https://img.shields.io/badge/Python-3.11%2B-blue)
![Stars](https://img.shields.io/github/stars/RuriLothlorien/CCSwitch-operations?style=social)

> [简体中文](README.md) | English

A portable, publishable skill for operating **CC Switch (CCS)** safely: global prompts, skills, MCP servers, providers, and the Codex model catalog, across the sixteen apps CCS manages.

The package is self-contained: no installer script, no external helper dependencies. Installation is just copying/unzipping the skill folder into an agent's skills directory (or importing the zip from CC Switch).

If this skill helps you, please give it a ⭐.

> [!NOTE]
> **The old 3.20.x manual-edit bug was fixed in CC Switch 4.0.4 (#6719 is closed)**: in 3.20.0–3.20.3, saving the Codex provider page without changes could reorder `config.toml`, strip common-config blocks, and write `type="stdio"` + an empty `command`. From 4.0.4 the writer replaces only key fields — a zero-change save is byte-identical. **Already-damaged entries are not auto-fixed**: toggle the MCP server off/on in the panel to re-sync it, or use this skill's `check --strict` / `repair` / `mcp-upsert`.

> [!WARNING]
> **Codex desktop app requires `~/.codex/auth.json`**: CC Switch 3.20.1+ switches Codex third-party providers config-only (key goes into `[model_providers.*]` as `experimental_bearer_token`), but some Codex builds (especially the desktop app) decide login state by the *presence* of `auth.json` — writing the token and deleting `auth.json` can send Codex back to the default login screen. 3.20.2 fixed only the **takeover** path; a **direct** third-party switch still deletes `auth.json`. Keep `auth.json`, and enable “Preserve official Codex auth on switch” (`preserveCodexOfficialAuthOnSwitch=true`) in CCS settings.

> [!NOTE]
> **Codex 0.167+ groups sessions by provider**: in direct mode with unified session history off, official and third-party sessions live in separate buckets; after switching, sessions in the inactive bucket are read-only. Use route/stack mode or enable unified history when sessions must resume across providers. `doctor` checks the active combination.

## Why this skill?

CC Switch spreads its configuration across a database, `settings.json`, and each app's live config files. Maintaining it by hand means remembering a dozen locations, then checking **every agent one by one** — Codex, Claude Code, Claude Desktop, Gemini, and the rest — to see whether a change actually took effect. Miss one spot and the next provider switch overwrites your work, or a tool silently stops working. Worse, **AI agents maintaining their own configuration rarely know about your CC Switch installation** — their edits to `config.toml` / `settings.json` can conflict with what CCS manages and get overwritten on the next switch. Even worse, **CC Switch itself can misoperate your configuration** — in 3.20.0–3.20.3, saving the Codex provider edit page without changing anything could reorder `config.toml`, strip common config, and write an empty-command MCP block (fixed in 4.0.4; already-damaged entries still need a re-sync or this skill's repair). You should not have to spend time and effort manually keeping CCS and your agents consistent.

This skill turns safe maintenance into one repeatable workflow:

- **No database access required**: `mcp-upsert`, `prompt-set`, `skill-upsert`, `provider-block`, `provider-env`, and `set-flags` cover everyday tasks
- **Maintain per agent or in bulk, all sixteen covered**: Codex, Claude Code, Claude Desktop, Gemini, Grok Build, OpenCode, OpenClaw, Hermes, Pi, MiniMax Code, Kimi Code, Antigravity CLI, Oh My Pi, DeepSeek Harness, GitHub Copilot CLI, and Tencent WorkBuddy — update just one agent or several at once, no more checking each one by hand
- **Backup first, verify after**: backup → stop CCS → edit → validate → restart → re-check
- **Automatic path discovery, cross-platform**: honors `CC_SWITCH_HOME` / `~/.cc-switch` on Windows, macOS, and Linux
- **Chinese-safe by design**: UTF-8-safe reads and writes
- **Inspect before you change**: read-only `doctor` / `check` commands show the current state first
- **Proactive defense against misoperations**: `check --strict` / `doctor --audit` / `repair` block broken writes, verify after writes, and fix damage caused by CCS

## Compatibility

- Designed and tested with **CC Switch 4.0.62 / Codex 0.177** (database schema v31). 4.0.48–4.0.62 do not migrate the database either (4.0.58+ lazily adds three usage-table columns on open without bumping `user_version`; 4.0.60–4.0.62 add no migration); 4.0.30, 4.0.32, 4.0.33, 4.0.35–4.0.40, 4.0.42, 4.0.43, 4.0.46 and 4.0.47 do not migrate the database; 4.0.20 moved v22 to v23 with MCP `enabled_omp`, 4.0.22 moved v23 to v24 with MCP/Skills `enabled_dsh` and internal `session_log_sync.parser_state`, 4.0.29 moved v24 to v25 with MCP/Skills `enabled_copilot`, 4.0.31 moved v25 to v26 with MCP/Skills `enabled_workbuddy`, 4.0.34 moved v26 to v27 with `skills.repo_host` and `skill_repos.host`, 4.0.41 moved v27 to v28 with MCP/Skills `enabled_codebuddy`, 4.0.44 moved v28 to v29 with MCP/Skills `enabled_zcode`, 4.0.45 moved v29 to v30 by rebuilding `proxy_config` with an `agy` row for Antigravity routing/failover, and 4.0.48 moved v30 to v31 with MCP/Skills `enabled_qoder`. Older releases cannot open the migrated database.
- Historical databases remain readable where required columns exist: v17 (3.20.0), v18 (3.20.1–3.20.3), v19 (3.20.4), v20 (4.0.16–4.0.17), v21 (4.0.18), v22 (4.0.19), v23 (4.0.20–4.0.21), v24 (4.0.22–4.0.28), v25 (4.0.29–4.0.30), v26 (4.0.31–4.0.33), v27 (4.0.34–4.0.40), v28 (4.0.41–4.0.43), v29 (4.0.44) and v30 (4.0.45–4.0.47). The two v27 columns need no backfill: `NULL` always reads as `github.com`.
- What 4.0 changes: **the common-config snippet feature is gone** (shared settings now live in the client config file and survive provider switches; a model or effort picked inside the client reverts to the provider's value on switch); a third mode, **stack/aggregation** (Claude Code and Codex, plus Claude Desktop since 4.0.13; per-model dispatch, no failover; state in the device-local `~/.cc-switch/live-state.json`, Claude Code models in `providers.meta.stackModels`); config writing replaces only key fields (the #6719 fix); MCP syncs to Pi (`~/.pi/agent/mcp.json`, `enabled_pi`); Codex 0.158+'s MCP `type` rejection is fixed (CCS 4.0 strips it on write); optional Codex session compression writes `[features] local_thread_store_compression`; GitHub Copilot accounts work on Codex (router on).
- **`common-config` only works on CCS ≤ 3.20.4 (schema ≤ v19)**; on v20 every `common-config` subcommand is refused with guidance: shared keys belong in the client live config, provider-specific fields in the card (`provider-block` / `provider-set-key` / `provider-env`).
- mcode needs 3.20.4+; Pi needs 4.0+; Antigravity (`--enable-agy`) needs 4.0.18+; Kimi Code (`--enable-kimi`) needs 4.0.19+; Oh My Pi (`--enable-omp`) needs 4.0.20+; DeepSeek Harness (`--enable-dsh`) needs 4.0.22+; GitHub Copilot CLI (`--enable-copilot`) needs 4.0.29+ (schema v25); Tencent WorkBuddy (`--enable-workbuddy`) needs 4.0.31+ (schema v26). DSH resolves its directory as **CCS setting → `DSH_HOME` → `~/.dsh`** with `--dsh-home` as an explicit helper override; Copilot resolves `COPILOT_HOME` → `~/.copilot` and WorkBuddy `WORKBUDDY_CONFIG_DIR` → `~/.workbuddy`, and `doctor` prints the resolved path and source.
- Kimi/OMP/mcode/Copilot/WorkBuddy provider structures and Agy terminal-launch cards are managed in the CC Switch UI (Copilot cards never go through the CCS router, and WorkBuddy must be fully quit before switching accounts). DeepSeek Harness uses `dsh-provider-get/set/remove`, which atomically updates every profile patch, `.credentials.yaml`, and the database row, including the 4.0.24+ input-modality rules and 4.0.26+ headless credential store.
- Dotfiles-managed config files may be symlinks: the 4.0.27-aligned writer updates the link target instead of replacing the link with a regular file.
- Codex 0.167 removed `disable_response_storage`. `check --strict` detects legacy lines, and `repair --mode codex-0167` removes them from live config or provider cards; CC Switch 4.0.28 also clears the live line on its next switch.
- A 4.0.28 route may intentionally keep the built-in `openai` selector and point `openai_base_url` at the local CC Switch router. This is a session-bucket contract, not the old keyless misroute; the `codex-0149` repair recognizes and preserves it.
- Legacy 3.20.x behavior (missing-`model_provider` takeover routing, universal-sync child settings, proxy retry/timeout cross-writes, Kimi/DeepSeek presets) and the full 4.0 change list are in `references/migration.md`.
- **4.0.60–4.0.62 highlights**: **Codex MCP timeouts** (4.0.60) — `toolCallTimeoutMs` is no longer written into `[mcp_servers.*]`: a positive number becomes native `tool_timeout_sec` (milliseconds / 1000.0, sub-second precision kept, native value wins, invalid values dropped). Since v1.12.0 `check --strict` reports it and `repair --mode mcp-type` converts or strips it by the same rule. **Desktop "restart app" button** (4.0.60) appears in the success toast after a switch or save for Codex / Claude Desktop / Antigravity desktop builds (confirmation by default, can be re-enabled in Settings). **Claude Code stack per-tier bindings** (4.0.61) point haiku/sonnet/opus/fable at a member provider+model via `stack.roleBindings` in the device-local `live-state.json`. **Antigravity account switching** (4.0.61) is refused in route/stack mode; a direct-mode switch also moves to the matching official card and clears the gateway. **Saving the current Codex card** (4.0.62) keeps the `/model` and effort you picked (switch-away / cloud sync / proxy clears them), and an official card may store the legitimate `[model_providers.custom] supports_websockets = false`; the Gemini Native Codex catalog now sets `supports_search_tool:true`. Also: Gemini 4 Argon retired for `gemini-4-carbon` (edit existing cards), missing skill rows can be bulk-removed, skills.sh limit 200, new OpenCode Go/Zen base URLs, Opus/Sonnet 5.6 needs Claude Code ≥ 2.1.354. Schema stays v31.
- **4.0.54–4.0.59 highlights**: **Antigravity skills must be real directory copies** (4.0.58) — agy 1.5.29+ refuses links pointing outside `~/.gemini/config/skills`, so CCS now copies them on every platform regardless of `skillSyncMethod` and turns old links back into copies at startup; since v1.11.0 `doctor` prints `agy_skills:` when that directory exists and warns about entries still linked. **DeepSeek direct Codex catalogs follow the official script v1.7.0** (4.0.58): `deepseek-flash` regains `supports_search_tool:true` + `tool_mode:"code_mode_only"` with a 1M window while `deepseek-v4-pro` stays false; switch away and back to rebuild. **An Antigravity official card is auto-added** (4.0.54) when a third-party gateway is active and no official card is visible; while the gateway is active quota is not queried from Google (5-minute cache, with a hint to switch back). **Codex 0.177 no longer accepts `model_supports_reasoning_summaries`**, and CCS 4.0.54 stopped passing it via `-c` when opening a terminal. **DeepSeek peak pricing** (4.0.59) is toggled by `providers.meta.peakPricing` (CCS-written; absent means decide by upstream address). Preset swaps only affect new cards: Kimi `k3`/`k3-256k` → `k3.1-pro`/`k3.1-pro-highspeed` (4.0.57) and Step `step-5-preview` → `step-5` (4.0.59) — edit the model id by hand on existing cards.
- **4.0.49–4.0.53 highlights**: **every app can point at its own config directory** (4.0.49; the device setting **wins over the app's own environment variable** and only a leading `~` expands) — since v1.10.0 every path helper follows it, instead of reading the old directory while CCS writes the new one. **WorkBuddy AI and WorkBuddy are one app again** (4.0.52), split by `workbuddyEdition` between `~/.workbuddy-ai` and `~/.workbuddy` (falling back to the UI language, where zh means the cn edition). **Codex-managed MCP entries are no longer taken over** (4.0.53): `node_repl` and `computer-use` are rewritten by Codex from its own versioned runtime paths, so the helper neither reports them as drift nor lets `mcp-upsert` manage them. **Codex keeps a user-chosen `model_provider` id** (4.0.53): only CCS-created cards write `custom`, other ids stay as written and their table survives a switch-away — otherwise Codex 0.168+ resumes an old session and fails with `modelProviderNotConfigured`. **`gcp` is a Codex built-in like Bedrock** (4.0.53 / Codex 0.177), so a legitimate `model_provider = "gcp"` card is no longer reported as a missing table. **OpenCode v2 keeps MCP under `mcp.servers`** (4.0.53), where `servers` and `timeout` are not servers. Also in 4.0.53: one card per official account (id like `copilot-official-acct-…`, accounts are added/removed only in the authorization center) and CodeBuddy is displayed as **CodeBuddy CLI** (app key, directory and files unchanged).
- **4.0.45–4.0.48 highlights**: **Antigravity provider cards became switch-based** (4.0.45) — a third-party card writes the Enterprise Gateway into `~/.gemini/config/config.json`, which both the `agy` CLI and the desktop app read, so a directly launched `agy` uses the selected card; the official card clears the gateway and returns to Google login, and the desktop app only reads the file at startup. Since 4.0.46 Antigravity also supports route/failover/aggregation. **Cloud sync gained encryption** (4.0.47): the WebDAV/S3 `encryptionKey` uses AES-256-GCM and stays on the local device, so it never travels with the sync. **Qoder CLI** joins as the 19th managed app (4.0.48, schema v31): its global and cn editions are chosen by `qoderEdition`, falling back to the UI language, and `doctor` prints which one it resolved. 4.0.48 also fixed reading configs that start with a UTF-8 BOM.
- **4.0.39–4.0.44 highlights**: the **main database switched to WAL mode** (4.0.40) — a plain file copy of `cc-switch.db` drops whatever still sits in `-wal` and silently reverts to an older schema, so this skill takes snapshots through the SQLite backup API since v1.8.0; two new apps, **CodeBuddy** (4.0.41, schema v28) and **ZCode** (4.0.44, schema v29), bring the managed set to 18; **Antigravity accounts now belong to agy itself** (login, renewal and quota checks all happen in the agy terminal); the Plugins page grew from 6 apps to 7 (Antigravity added); backups gained a total-size cap `backup_max_total_mb`; and the skills source directory follows `skillStorageLocation` (`~/.agents/skills` when set to `unified`).
- **v1.9.0 validation work (independent of any CCS version)**: every CCS-owned text file is now read with **UTF-8 BOM tolerance**, so a BOM can no longer silently disable the structural checks or the MCP three-way comparison (before the fix a BOM cut `type` findings from 1 to 0 and emptied the parsed MCP definitions).
- **v1.8.1 validation work (independent of any CCS version)**: the DeepSeek Harness thinking-level audit now **parses real YAML** instead of guessing from strings (which produced false positives on hand-written files that were perfectly legal) and checks three layers — YAML syntax, field schema, model semantics — across both `models` and `modelOverrides`. Writes **refuse** input that cannot be normalized losslessly rather than dropping keys silently, and validate the candidate result first. Findings are split into blocking errors and advisory warnings, so an unreadable row no longer fails an entire run; `repair` runs the audit in advisory mode and never blocks itself. Unreadable provider/MCP rows can no longer be overwritten or switched on by accident, inspection opens the database **read-only**, and `doctor --audit` compares MCP **definitions** (command, args, url, env, enabled flag) instead of only comparing names.
- **4.0.36–4.0.38 highlights**: the new **Plugins page** (Claude Code, Codex, Grok Build, MiniMax Code, OpenClaw, Pi; the first three also manage marketplaces `[marketplaces]`, and disabling a Codex plugin only flips `enabled` under `[plugins."<plugin>@<marketplace>"]`); skill repositories now support **GitLab / Gitea / Forgejo** and **repositories that are not public** (tokens live in the OS credential manager and never travel with cloud sync); **unreadable provider/MCP entries are preserved as-is** (not editable or enableable, deletable on their own, skipped by failover); and the root cause behind **disappearing DeepSeek Harness providers is fixed** (a YAML tool rewrote the `off` reasoning level as `false`, which made DSH reject the whole provider block; 4.0.38 corrects it on read and write, `#9785`).
- Proxy-managed OAuth cards (xAI OAuth / GitHub Copilot) are forced to `requires_openai_auth = false` (the local proxy injects the token); `check --strict` flags the wrong value, and `repair --mode codex-0149` fixes it early.
- Run `python scripts/ccs_db.py doctor` to check the schema, each app's current mode (direct/route/stack), malformed state files, and the Codex auth-preservation guard before operating.
- Other versions may behave differently; see `references/migration.md` for official version behavior changes.

## Features

- Safe write workflow: backup → stop CCS → edit → validate → restart → re-check.
- UTF-8-safe database helper (`scripts/ccs_db.py`) for Chinese content.
- Covers all 18 managed apps: codex, claude, claude-desktop, gemini, grokbuild, opencode, openclaw, hermes, pi, mcode, kimi, agy, omp, dsh, copilot, workbuddy, codebuddy, zcode.
- Cross-platform: `CC_SWITCH_HOME` / `~/.cc-switch` discovery, PowerShell and bash examples.
- `doctor` prints resolved paths, the DSH/Copilot/WorkBuddy/CodeBuddy/ZCode config directories, the schema and journal mode, all 18 apps and provider counts, the resolved skills source directory, MCP/Skills flag availability, and each app's current mode; it also reports malformed state, session-group risks, whether pause-official-login is usable in the current mode, the effective quota-protection state, relative model-catalog pointers, OMP's exists-equals-enabled skill semantics, and health warnings.

## How it works

CC Switch stores its managed configuration in an SQLite database (`~/.cc-switch/cc-switch.db`), `settings.json`, and the per-app live config files. This skill does not guess: it reads and writes those files directly with a small, dependency-free Python helper (`scripts/ccs_db.py`).

Every write follows a safe, verifiable flow:

1. **Backup** the database and config files first.
2. **Stop** CC Switch so its in-memory state cannot overwrite your edit.
3. **Edit** through `ccs_db.py` (UTF-8-safe, so Chinese content is never corrupted).
4. **Validate** TOML/JSON syntax and scan for encoding damage.
5. **Restart** CC Switch and confirm it did not rewrite your changes.

### Security analysis

- **Runs fully locally**: reads and writes only files under `~/.cc-switch` (or `CC_SWITCH_HOME`); no network calls, no telemetry, no external services.
- **Minimal footprint and permissions**: standard-library Python plus one optional dependency (PyYAML, only for the DeepSeek Harness YAML audit; without it that audit says so and everything else still runs); normal operations need no admin rights and never touch system directories.
- **Safe-by-default writes**: backup → stop CCS → edit → validate → restart → re-check, so a running CCS cannot overwrite your changes from memory.
- **Encoding-safe**: UTF-8-safe reads and writes prevent Chinese content from being corrupted into `?`; `check` scans for likely mojibake before and after changes.
- **Read-only first**: `doctor` and `check` never modify anything — inspect the environment before changing it.
- **Credentials stay local**: generic commands never read credentials; the optional DSH provider command only writes the key you supply into the local `.credentials.yaml`, without echoing it, uploading it, or making a network request.
- **Transparent and auditable**: MIT-licensed, zero third-party dependencies, no hidden behavior — the full source is in this repository.


## Repository structure

```text
CCSwitch-operations/
├─ SKILL.md                    # Skill entrypoint (frontmatter + methodology)
├─ README.md                   # Chinese readme (default)
├─ README.en.md                # English readme
├─ LICENSE                     # MIT license
├─ agents/openai.yaml          # UI metadata for OpenAI/Codex
├─ assets/ccswitch-operations-banner.png  # Social preview banner (repo only)
├─ references/
│  ├─ architecture.md          # Architecture quick reference
│  ├─ apps.md                  # The 18 managed apps matrix
│  ├─ operations.md            # Command templates (PowerShell + bash)
│  ├─ pitfalls.md              # Known pitfalls
│  ├─ migration.md             # Official CCS version behavior changes
│  ├─ examples/                # Sample TOML/JSON/prompt files
│  └─ incidents/               # Incident retrospectives (repo only)
├─ scripts/
│  ├─ ccs_db.py                # Dependency-free DB helper (the only runtime script)
│  └─ build-zip.py             # Manual zip packaging helper (repo only)
└─ .github/workflows/release.yml  # Release build workflow (repo only)
```

The release zip contains only what the skill needs at runtime: `SKILL.md`, `agents/`, `references/`, `scripts/ccs_db.py`, the READMEs, and `LICENSE`.

## Install

The technical and invocation name is `ccswitch-operations`, supplied by the `SKILL.md` frontmatter. The repository, zip top-level folder and display name remain `CCSwitch-operations` for recognition; agents that support `SKILL.md` should use the frontmatter name.

### Codex

Copy or symlink the `CCSwitch-operations` folder into `~/.codex/skills/`, then start a new session.

### Claude Code

Copy or symlink the `CCSwitch-operations` folder into `~/.claude/skills/`, then restart Claude Code.

### Other SKILL.md agents

Place the `CCSwitch-operations` folder into the agent's skills directory (for example `~/.gemini/skills`, `~/.config/opencode/skills`, `~/.openclaw/skills`, `~/.pi/agent/skills`). Most agents load `SKILL.md` from the folder root.

### DeepSeek Harness (DSH)

If CC Switch already created a skill link under `~/.dsh/skills/`, do not import it again through the skill center; update the files and restart DSH or start a new session. For directory import, select the parent `skills` directory containing `<skill-name>/SKILL.md` folders. Selecting this single skill folder treats the root `README.md` as a skill candidate without frontmatter.

### CC Switch

Use the release zip: in CC Switch, import/install the skill from the zip. The zip contains a top-level `CCSwitch-operations/` folder with `SKILL.md` at its root.

Or add it to CC Switch's skill repository list with the deep link (click it with CC Switch installed; then open CC Switch -> Skills -> Browse GitHub repos to install the skill to the apps you want):

```text
ccswitch://v1/import?resource=skill&repo=RuriLothlorien/CCSwitch-operations&branch=main
```

## Usage

Requires **Python 3.11+** (bundled `tomllib`, recommended); Python 3.8–3.10 needs [tomli](https://pypi.org/project/tomli/) installed first. One dependency is optional: **PyYAML** (`pip install pyyaml`), used only by the DeepSeek Harness `reasoningEfforts` audit so it can parse the file by real YAML rules instead of guessing from strings. Without it those commands say the audit did not run, everything else keeps working, and nothing falls back to string guessing.

```bash
# Discover the environment (paths, schema, per-app mode: direct/route/stack)
python scripts/ccs_db.py doctor

# Safe checks
python scripts/ccs_db.py check
python scripts/ccs_db.py check --strict      # structural safety (MCP semantics / markers / header order / live-only / Codex routing & keys / MCP type)
python scripts/ccs_db.py doctor --audit      # three-way consistency audit + per-app modes

# Write commands run an automatic preflight, scoped to what each one writes:
# blocking problems refuse the write, warnings (unreadable rows, invalid DSH
# thinking levels, ...) are printed only. Put --force before the subcommand to
# downgrade a block into a printed warning.
python scripts/ccs_db.py repair --target config.toml --mode header-order   # dry-run
python scripts/ccs_db.py repair --target provider --mode codex-0149        # dry-run: migrate legacy openai_base_url misroutes
python scripts/ccs_db.py repair --target provider --mode codex-key         # dry-run: restore a key wiped by CCS #7434
python scripts/ccs_db.py repair --target provider --mode mcp-type         # dry-run: strip MCP keys Codex rejects (incl. toolCallTimeoutMs conversion)
python scripts/ccs_db.py repair --target config.toml --mode codex-catalog-path  # dry-run: fix the CCS-owned catalog pointer
python scripts/ccs_db.py repair --target config.toml --mode codex-0167  # dry-run: remove settings Codex 0.167 rejects

# Examples (see references/operations.md for the full set)
python scripts/ccs_db.py mcp-upsert --name my-server --config-file server_config.json --enable-codex --enable-claude
python scripts/ccs_db.py mcp-upsert --name my-server --config-file server_config.json --enable-pi  # Pi 1.0 (CCS 4.0+)
python scripts/ccs_db.py mcp-upsert --name my-server --config-file server_config.json --enable-agy --enable-kimi  # CCS 4.0.19+
python scripts/ccs_db.py mcp-upsert --name my-server --config-file server_config.json --enable-omp --enable-dsh    # CCS 4.0.28
python scripts/ccs_db.py dsh-provider-get --provider-id <id>
python scripts/ccs_db.py dsh-provider-set --provider-id <id> --config-file dsh-provider.json --apply
python scripts/ccs_db.py dsh-provider-remove --provider-id <id> --apply
python scripts/ccs_db.py prompt-set --app-type codex --content-file prompt.txt
python scripts/ccs_db.py prompt-set --app-type mcode --content-file mcode-prompt.txt  # MiniMax Code (32 KiB limit)
python scripts/ccs_db.py skill-upsert --name my-skill --description "My skill" --enable-codex
python scripts/ccs_db.py set-flags --table skills --name my-skill --mcode 1
```

Set `CC_SWITCH_HOME` to override the CC Switch home directory (default: `~/.cc-switch`).

> CCS 4.0 removed the common-config snippet, so `common-config` subcommands only work on schema ≤ v19 (CCS ≤ 3.20.4); on v20 they are refused with guidance to put shared keys into the client live config.

## Build the zip

To package the skill into a distributable zip (for example to install it in CC Switch or share it manually):

```bash
python scripts/build-zip.py --version 1.10.0
```

Output: `dist/CCSwitch-operations-v1.10.0.zip`.

## License

MIT — see [LICENSE](LICENSE).
