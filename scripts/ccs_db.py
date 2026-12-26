#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ccs_db.py - portable, UTF-8-safe CC Switch DB operations helper.

No machine-specific paths or credentials. The CC Switch home directory is
resolved in this order:
  1. --cc-home
  2. CC_SWITCH_HOME environment variable
  3. ~/.cc-switch

Subcommands:
  mcp-upsert      upsert a row in mcp_servers (JSON server_config)
  prompt-set      set a global prompt for an app_type
  skill-upsert    register a local skill and refresh its content_hash
  provider-block  append/replace/insert a TOML block in a provider's config
  provider-env    set/remove environment variables on a provider
  dsh-provider-get/set/remove  manage DeepSeek Harness providers across profiles,
                  credentials and the database
  set-flags       toggle enabled_* flags without touching other fields
  check           scan for likely mojibake '?' in text/JSON/TOML fields
  check --strict  also run structural safety checks (MCP semantics, markers,
                  header order, live-only sections, Codex 0.149 routing shapes
                  (top-level openai_base_url reroutes, selector tables that are
                  missing, inline model_providers); proxy-managed OAuth cards
                  are judged by the 3.20.2 flag rule; a Codex card whose stored
                  API key was wiped by CCS #7434 is reported when it can be
                  restored from the provider table; Codex-invalid MCP keys
                  type/timeout/autoApprove/toolCallTimeoutMs and the Codex
                  0.167-obsolete disable_response_storage key are reported)
  doctor          print resolved paths, schema, per-app provider status,
                  Antigravity skills directory form when it exists (`agy_skills:`
                  plus linked entries), Codex session grouping/auth settings and
                  effective quota guard
  doctor --audit  read-only three-way consistency audit
  doctor --compare-backup <db>  diff current DB against a backup
  snapshot        save a point-in-time snapshot (DB + config.toml + settings + live-state)
  diff            show changes since a snapshot
  repair          dry-run/apply fixes for header order / live-only sections
                  (codex-0149 also rewrites legacy openai_base_url reroutes into
                  a routable provider table and flips requires_openai_auth on
                  proxy OAuth cards; codex-key restores auth.OPENAI_API_KEY from
                  the provider table's experimental_bearer_token; mcp-type strips
                  type/timeout/autoApprove lines that Codex rejects and
                  rewrites legacy toolCallTimeoutMs as native
                  tool_timeout_sec (CCS 4.0.60+); codex-0167 removes
                  settings removed by Codex 0.167)
  common-config   get/set/check/extract/set-key/remove-key/status/enable/disable

Safety model:
- Every mutating command runs a read-only structural preflight first. If the
  configuration is already broken (empty-command stdio MCP, unpaired markers,
  misplaced table headers, live-only sections in provider config), the write
  is refused unless --force is passed.
- Common-config snippet is only modified by explicit common-config subcommands.
- Enabling the per-provider "use common config" flag requires an idempotence
  check: stripping the snippet from the provider config and merging it back
  must be semantically equivalent, otherwise enable is refused.

Chinese values can be passed inline (wide argv survives Windows PowerShell) or
via UTF-8 files (--*-file) for large/sensitive content.
"""

import argparse
import hashlib
import ipaddress
import json
import os
import re
import shutil
import sqlite3
import stat
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

try:
    import tomllib
except ImportError:  # Python 3.8-3.10
    import tomli as tomllib

# PyYAML is not in the standard library. The DeepSeek Harness audit below uses
# it when present; without it the helper falls back to a conservative text scan
# and says so, instead of guessing at YAML structure (guessing is what made
# earlier revisions flag valid files).
try:
    import yaml
except ImportError:  # optional dependency
    yaml = None

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

APP_TYPES = (
    "codex",
    "claude",
    "claude-desktop",
    "gemini",
    "grokbuild",
    "opencode",
    "openclaw",
    "hermes",
    "pi",
    "mcode",
    "kimi",
    "agy",
    "omp",
    "dsh",
    "copilot",
    "workbuddy",
    "codebuddy",
    "zcode",
    "qoder",
)

# CC Switch 4.0 (schema v20) removed the common-config snippet; the DB may
# still carry legacy `common_config_*` rows and per-provider flags, but they no
# longer affect any live config.
COMMON_CONFIG_MAX_SCHEMA = 19
COMMON_CONFIG_REMOVED_MSG = (
    "CC Switch 4.0 removed the common-config snippet (schema v20): shared settings now live in "
    "the client config file and survive provider switches. Put shared keys in the live config "
    "(e.g. ~/.codex/config.toml for Codex) and keep provider cards for provider-specific fields; "
    "use provider-block / provider-set-key / provider-env for cards. common-config only applies "
    "to CCS <= 3.20.4 (schema <= v19)."
)

# app id -> per-app enable column in `mcp_servers` / `skills`. Older schemas
# lack some of these columns (v18: no `enabled_mcode`, v19: no `enabled_pi`,
# v20: no `enabled_agy`, v21: no `enabled_kimi`);
# commands detect which columns exist so the helper keeps working against old
# databases. Pi skills are enabled by existence, so `enabled_pi` only exists on
# `mcp_servers`.
FLAG_COLUMNS = (
    ("claude", "enabled_claude"),
    ("codex", "enabled_codex"),
    ("gemini", "enabled_gemini"),
    ("opencode", "enabled_opencode"),
    ("hermes", "enabled_hermes"),
    ("grokbuild", "enabled_grokbuild"),
    ("mcode", "enabled_mcode"),
    ("pi", "enabled_pi"),
    ("agy", "enabled_agy"),
    ("kimi", "enabled_kimi"),
    ("omp", "enabled_omp"),
    ("dsh", "enabled_dsh"),
    ("copilot", "enabled_copilot"),
    ("workbuddy", "enabled_workbuddy"),
    ("codebuddy", "enabled_codebuddy"),
    ("zcode", "enabled_zcode"),
    ("qoder", "enabled_qoder"),
)

# Only these app types have a common-config snippet and the per-provider
# "use common config" checkbox. Other agents are ignored for compatibility.
COMMON_CONFIG_APP_TYPES = ("codex", "claude", "gemini")


def default_cc_home() -> Path:
    env = os.environ.get("CC_SWITCH_HOME")
    if env:
        return Path(env).expanduser()
    return Path.home() / ".cc-switch"


def resolve_paths(args) -> tuple:
    cc_home = Path(args.cc_home).expanduser() if args.cc_home else default_cc_home()
    db_path = Path(args.db).expanduser() if args.db else cc_home / "cc-switch.db"
    set_active_cc_home(cc_home)
    return cc_home, db_path


def read_ccs_settings(cc_home):
    """`<cc-home>/settings.json` as a dict (empty when missing or unreadable)."""
    path = Path(cc_home) / "settings.json"
    if not path.exists():
        return {}
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            obj = json.load(f)
    except Exception:
        return {}
    return obj if isinstance(obj, dict) else {}


# CC Switch 4.0.49 lets every managed app point at a custom config directory.
# The device setting wins over that app's own environment variable, matching
# upstream `settings::get_override_dir` (src-tauri/src/settings.rs) and
# `resolve_override_path`, which expands only a leading `~` / `~/` and treats
# everything else literally.
DIRECTORY_FIELDS = {
    "claude": "claudeConfigDir",
    "claude-desktop": "claudeDesktopConfigDir",
    "codex": "codexConfigDir",
    "gemini": "geminiConfigDir",
    "grokbuild": "grokConfigDir",
    "opencode": "opencodeConfigDir",
    "openclaw": "openclawConfigDir",
    "hermes": "hermesConfigDir",
    "pi": "piConfigDir",
    "mcode": "mcodeConfigDir",
    "kimi": "kimiConfigDir",
    "dsh": "dshConfigDir",
    "agy": "agyConfigDir",
    "omp": "ompConfigDir",
    "copilot": "copilotConfigDir",
    "workbuddy": "workbuddyConfigDir",
    "codebuddy": "codebuddyConfigDir",
    "zcode": "zcodeConfigDir",
    "qoder": "qoderConfigDir",
}

# Edition-split apps keep one override field per edition (CCS 4.0.52 / 4.0.48).
EDITION_DIRECTORY_FIELDS = {
    "qoder": {"cn": "qoderCnConfigDir"},
    "workbuddy": {"global": "workbuddyAiConfigDir"},
}

_ACTIVE_CC_HOME = None


def set_active_cc_home(cc_home):
    """Remember the resolved cc-home so path helpers can consult settings.json."""
    global _ACTIVE_CC_HOME
    _ACTIVE_CC_HOME = Path(cc_home) if cc_home else None


def active_cc_home():
    return _ACTIVE_CC_HOME if _ACTIVE_CC_HOME is not None else default_cc_home()


def expand_override_path(raw):
    """Mirror upstream `resolve_override_path`: only `~` and `~/` expand."""
    if raw == "~":
        return Path.home()
    if raw.startswith("~/") or raw.startswith("~\\"):
        parts = [part for part in re.split(r"[/\\]", raw[2:]) if part]
        return Path.home().joinpath(*parts) if parts else Path.home()
    return Path(raw)


def config_dir_override(app_type, cc_home=None, edition=None):
    """The per-app directory override, as `(path, source)` or `(None, None)`.

    CC Switch 4.0.49 added these fields for all 19 apps; 4.0.48 added the Qoder
    pair and 4.0.52 the WorkBuddy pair. An empty or blank value means "use the
    app's own default", so the caller falls back to the environment variable.
    """
    field = DIRECTORY_FIELDS.get(app_type)
    if edition and app_type in EDITION_DIRECTORY_FIELDS:
        field = EDITION_DIRECTORY_FIELDS[app_type].get(edition, field)
    if not field:
        return None, None
    settings = read_ccs_settings(cc_home or active_cc_home())
    raw = settings.get(field)
    if isinstance(raw, str) and raw.strip():
        return expand_override_path(raw.strip()), f"settings.json:{field}"
    return None, None


def resolve_skills_root(cc_home):
    """The skills SSOT directory, following the `skillStorageLocation` setting.

    CC Switch keeps skill sources in one of two places (`SkillStorageLocation`
    in `src-tauri/src/services/skill.rs`):
      * `cc_switch` (default) -> `<cc-home>/skills`
      * `unified`             -> `~/.agents/skills`
    Returns `(path, source)` so callers can print where the value came from.
    """
    settings = read_ccs_settings(cc_home)
    location = settings.get("skillStorageLocation")
    if location == "unified":
        return Path.home() / ".agents" / "skills", "settings.json:unified"
    if location == "cc_switch":
        return Path(cc_home) / "skills", "settings.json:cc_switch"
    if location:
        return (
            Path(cc_home) / "skills",
            f"settings.json:{location} (unknown value, assuming cc_switch)",
        )
    return Path(cc_home) / "skills", "default"


def read_text(path):
    with open(path, "r", encoding="utf-8-sig") as f:
        return f.read()


def parse_tags(s):
    """Accept a JSON array string or a comma-separated list."""
    s = (s or "").strip()
    if not s:
        return "[]"
    if s.startswith("["):
        return json.dumps(json.loads(s), ensure_ascii=False)
    return json.dumps([t.strip() for t in s.split(",") if t.strip()], ensure_ascii=False)


def _is_sub_section(section, header):
    base = section.strip().lstrip("[").rstrip("]").strip()
    h = header.strip().lstrip("[").rstrip("]").strip()
    return h == base or h.startswith(base + ".")


def connect(db_path):
    """Open the database for writing.

    Every caller of this function mutates something. Audits and checks must use
    `connect_readonly` instead, so a read cannot create a `-wal` file, take a
    lock, or trip over a database CC Switch currently has open.
    """
    con = sqlite3.connect(str(db_path))
    con.row_factory = sqlite3.Row
    return con


def connect_readonly(db_path):
    """Open the database read-only.

    `mode=ro` also stops SQLite from creating `-wal`/`-shm` files next to a
    database it was only asked to inspect, which matters because CC Switch
    4.0.40+ runs the main database in WAL mode.
    """
    path = Path(db_path)
    con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


def table_columns(con, table):
    """Column names of `table` (empty set when it does not exist)."""
    try:
        return {r["name"] for r in con.execute(f"PRAGMA table_info({table})")}
    except sqlite3.Error:
        return set()


def db_schema_version(db_path):
    """`PRAGMA user_version` of a CCS database (None when unavailable)."""
    path = Path(db_path)
    if not path.exists():
        return None
    try:
        con = connect_readonly(path)
        try:
            return con.execute("PRAGMA user_version").fetchone()[0]
        finally:
            con.close()
    except sqlite3.Error:
        return None


def schema_at_least(db_path, minimum):
    """True when the database schema version is >= `minimum`."""
    version = db_schema_version(db_path)
    return version is not None and version >= minimum


def common_config_removed(db_path):
    """True when the database belongs to CCS >= 4.0 (schema v20+), where the
    common-config snippet feature no longer exists."""
    return schema_at_least(db_path, COMMON_CONFIG_MAX_SCHEMA + 1)


def device_state_path():
    """CCS device-local state file (`live-state.json`).

    CC Switch keeps it next to the default home (`~/.cc-switch`), NOT under a
    `CC_SWITCH_HOME` override. `CC_SWITCH_DEVICE_HOME` lets tests and portable
    setups point at another device directory.
    """
    override = os.environ.get("CC_SWITCH_DEVICE_HOME")
    if override:
        return Path(override).expanduser() / "live-state.json"
    return Path.home() / ".cc-switch" / "live-state.json"


def verify_no_q(label, values):
    bad = [v for v in values if isinstance(v, str) and "?" in v]
    if bad:
        raise SystemExit(f"[FAIL] {label}: '?' found: {bad!r}")
    print(f"[OK] {label}: no '?' in text values")


def load_settings_provider_ids(cc_home: Path) -> dict:
    settings_file = cc_home / "settings.json"
    try:
        with open(settings_file, "r", encoding="utf-8-sig") as f:
            s = json.load(f)
    except Exception:
        return {}
    if not isinstance(s, dict):
        return {}
    return settings_provider_ids_from_obj(s)


def settings_provider_ids_from_obj(s: dict) -> dict:
    return {
        "codex": s.get("currentProviderCodex"),
        "claude": s.get("currentProviderClaude"),
        "claude-desktop": s.get("currentProviderClaudeDesktop"),
        "gemini": s.get("currentProviderGemini"),
        "agy": s.get("currentProviderAgy"),
    }


def resolve_provider_id(con, cc_home: Path, app_type, explicit_id=None):
    """Explicit id > settings.json currentProvider* > providers.is_current=1."""
    if explicit_id:
        return explicit_id
    settings_ids = load_settings_provider_ids(cc_home)
    if settings_ids.get(app_type):
        return settings_ids[app_type]
    row = con.execute(
        "SELECT id FROM providers WHERE app_type=? AND is_current=1", (app_type,)
    ).fetchone()
    if row:
        return row["id"]
    raise SystemExit(
        f"cannot resolve provider for app_type={app_type!r}: "
        "no --provider-id, no currentProvider* in settings.json, "
        "and no providers.is_current=1 row"
    )


def enabled_flag_columns(con, table):
    """(app, column) pairs for the enable flags this schema actually has."""
    cols = table_columns(con, table)
    return [(app, col) for app, col in FLAG_COLUMNS if col in cols]


def _flag_values(args, flag_cols):
    return [int(getattr(args, f"enable_{app}")) for app, _ in flag_cols]


def _unavailable_flag_notes(table, flag_cols, args):
    """Explain `--enable-*` flags this schema cannot store instead of silently
    ignoring them (v18 has no `enabled_mcode`, v19 has no `enabled_pi`)."""
    have = {col for _, col in flag_cols}
    notes = []
    for app, col in FLAG_COLUMNS:
        if col in have or not getattr(args, f"enable_{app}", False):
            continue
        if table == "skills" and app in ("pi", "omp"):
            notes.append(
                f"[note] {app} skills are enabled by existence (no enabled_{app} column); "
                f"--enable-{app} is ignored for skills"
            )
        else:
            notes.append(
                f"[warn] {table}: --enable-{app} ignored — this CCS schema has no "
                f"{col} column (needs a newer CC Switch)"
            )
    return notes


def _flag_disabled_warning(table, prev_row, flag_cols, values):
    """`mcp-upsert` / `skill-upsert` set the whole `--enable-*` flag set: warn
    when that would silently disable apps that were enabled before."""
    if not prev_row:
        return None
    disabled = [
        app for (app, col), value in zip(flag_cols, values)
        if prev_row[col] == 1 and value == 0
    ]
    if not disabled:
        return None
    return (
        f"[warn] {table}: `--enable-*` is a full flag set; this update disables "
        f"{', '.join(disabled)} — use 'set-flags' to toggle a single app"
    )


def _flag_summary(row, flag_cols):
    return " ".join(f"{app}={row[col]}" for app, col in flag_cols)


def _unreadable_reason(raw):
    """Why a stored `server_config` / `settings_config` cannot be used, or None."""
    if raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None
    try:
        obj = json.loads(text)
    except Exception as exc:
        return f"it does not parse as JSON ({type(exc).__name__})"
    if not isinstance(obj, dict):
        return f"its top-level JSON value is {type(obj).__name__}, not an object"
    return None


def _refuse_unreadable_mcp_row(raw, name, override_flag, forced):
    """Refuse to overwrite or toggle a row CC Switch 4.0.37+ treats as unreadable.

    SKILL.md tells operators such a row is preserved and must be deleted
    explicitly. Writing over it would silently destroy whatever the user still
    has there, and flipping its flags would produce an enabled entry CC Switch
    cannot display. `--force` is the documented escape hatch.
    """
    reason = _unreadable_reason(raw)
    if reason is None:
        return
    message = (
        f"mcp_servers[{name}] is an unreadable entry: {reason}. "
        "CC Switch 4.0.37+ keeps such a row as-is, cannot edit or enable it, and "
        "skips it in failover. Deleting it is the only supported change; writing "
        f"over it is refused here so nothing is lost. Pass {override_flag} to "
        "overwrite anyway"
    )
    if forced:
        print(f"[WARN] {message} (overwriting because {override_flag} was given)")
        return
    raise SystemExit(message)


def cmd_mcp_upsert(args):
    cc_home, db_path = resolve_paths(args)
    run_preflight(args, cc_home, db_path, command="mcp-upsert")
    cfg = read_text(args.config_file) if args.config_file else args.config
    json.loads(cfg)
    desc = read_text(args.description_file) if args.description_file else (args.description or "")
    tags = read_text(args.tags_file) if args.tags_file else parse_tags(args.tags)

    con = connect(db_path)
    cur = con.cursor()
    flag_cols = enabled_flag_columns(con, "mcp_servers")
    col_names = [col for _, col in flag_cols]
    values = _flag_values(args, flag_cols)
    notes = _unavailable_flag_notes("mcp_servers", flag_cols, args)
    if args.name in CODEX_UNMANAGED_MCP_SERVERS:
        con.close()
        raise SystemExit(
            f"{args.name} is a Codex-managed MCP entry (CC Switch 4.0.53 "
            "CODEX_UNMANAGED_MCP_SERVERS): Codex writes and rewrites it itself "
            "with its own runtime paths, and CC Switch deliberately preserves "
            "whatever the live config holds. Managing it here would fight Codex "
            "on every upgrade — enable or disable it in Codex instead"
        )
    existing = cur.execute(
        "SELECT id, server_config FROM mcp_servers WHERE name=?", (args.name,)
    ).fetchone()
    warn = None
    if existing:
        _refuse_unreadable_mcp_row(
            existing["server_config"], args.name, "--force", getattr(args, "force", False)
        )
    if existing and col_names:
        prev = cur.execute(
            f"SELECT {', '.join(col_names)} FROM mcp_servers WHERE name=?", (args.name,)
        ).fetchone()
        warn = _flag_disabled_warning("mcp_servers", prev, flag_cols, values)
    if existing:
        sets = "server_config=?, description=?, tags=?"
        if col_names:
            sets += ", " + ", ".join(f"{col}=?" for col in col_names)
        cur.execute(
            f"UPDATE mcp_servers SET {sets} WHERE name=?",
            (cfg, desc, tags, *values, args.name),
        )
        action = "UPDATED"
    else:
        cols = ["id", "name", "server_config", "description", "homepage", "docs", "tags"] + col_names
        cur.execute(
            f"INSERT INTO mcp_servers ({', '.join(cols)}) "
            f"VALUES ({', '.join('?' * len(cols))})",
            [args.name, args.name, cfg, desc, "", "", tags, *values],
        )
        action = "INSERTED"
    con.commit()
    sel = "name, description" + (", " + ", ".join(col_names) if col_names else "")
    row = cur.execute(
        f"SELECT {sel} FROM mcp_servers WHERE name=?", (args.name,)
    ).fetchone()
    print(f"[{action}] mcp_servers: {row['name']} {_flag_summary(row, flag_cols)}".rstrip())
    if warn:
        print(warn)
    for note in notes:
        print(note)
    verify_no_q("mcp_servers.description", [row["description"]])
    con.close()


def cmd_prompt_set(args):
    cc_home, db_path = resolve_paths(args)
    run_preflight(args, cc_home, db_path, command="prompt-set")
    content = read_text(args.content_file) if args.content_file else (args.content or "")
    if args.app_type == "mcode":
        size = len(content.encode("utf-8"))
        if size > 32 * 1024:
            raise SystemExit(
                "MiniMax Code global prompts are limited to 32 KiB (UTF-8 bytes): "
                f"got {size} bytes — CC Switch refuses to write it"
            )
    name = args.name or "全局"
    now_ms = int(time.time() * 1000)
    con = connect(db_path)
    cur = con.cursor()
    existing = cur.execute(
        "SELECT id FROM prompts WHERE app_type=? AND name=?", (args.app_type, name)
    ).fetchone()
    if existing:
        cur.execute(
            "UPDATE prompts SET content=?, updated_at=? WHERE app_type=? AND name=?",
            (content, now_ms, args.app_type, name),
        )
        action = "UPDATED"
    else:
        cur.execute(
            "INSERT INTO prompts (id, app_type, name, content, description, enabled, created_at, updated_at) "
            "VALUES (?,?,?,?,?,1,?,?)",
            (f"prompt-{now_ms}", args.app_type, name, content, None, now_ms, now_ms),
        )
        action = "INSERTED"
    con.commit()
    row = cur.execute(
        "SELECT app_type, name, length(content) AS n FROM prompts WHERE app_type=? AND name=?",
        (args.app_type, name),
    ).fetchone()
    print(f"[{action}] prompts: {row['app_type']}/{row['name']} content_len={row['n']}")
    verify_no_q("prompts.content", [content])
    con.close()


def cmd_skill_upsert(args):
    desc = read_text(args.description_file) if args.description_file else args.description
    directory = args.directory or args.name
    cc_home, db_path = resolve_paths(args)
    run_preflight(args, cc_home, db_path, command="skill-upsert")
    skills_root, _skills_source = resolve_skills_root(cc_home)
    source_dir = skills_root / directory
    source = source_dir / "SKILL.md"
    content_hash = args.content_hash or ""
    if source.exists():
        content_hash = _skill_directory_hash(source_dir)
    now = int(time.time())
    skill_id = f"local:{args.name}"
    con = connect(db_path)
    cur = con.cursor()
    flag_cols = enabled_flag_columns(con, "skills")
    col_names = [col for _, col in flag_cols]
    notes = _unavailable_flag_notes("skills", flag_cols, args)
    select_cols = ["id", "description", *col_names]
    existing = cur.execute(
        f"SELECT {', '.join(select_cols)} FROM skills WHERE id=?", (skill_id,)
    ).fetchone()
    if args.preserve_flags:
        if not existing:
            raise SystemExit("--preserve-flags requires an existing skills row")
        values = [existing[col] for col in col_names]
    else:
        values = _flag_values(args, flag_cols)
    if desc is None:
        desc = (existing["description"] or "") if existing else ""
    warn = None
    if existing and col_names and not args.preserve_flags:
        prev = cur.execute(
            f"SELECT {', '.join(col_names)} FROM skills WHERE id=?", (skill_id,)
        ).fetchone()
        warn = _flag_disabled_warning("skills", prev, flag_cols, values)
    # CC Switch 4.0.34 (schema v27) added `skills.repo_host`: the site a skill
    # was installed from (github.com by default, plus GitLab/Gitea/Forgejo).
    # NULL reads as github.com, so a local skill stays NULL unless the caller
    # names a host.
    has_repo_host = "repo_host" in table_columns(con, "skills")
    repo_host = (getattr(args, "repo_host", None) or "").strip() or None
    if existing:
        sets = ["name=?", "description=?", "directory=?"]
        params = [args.name, desc, directory]
        if has_repo_host and repo_host is not None:
            sets.append("repo_host=?")
            params.append(repo_host)
        sets += [f"{col}=?" for col in col_names]
        params += values
        sets += ["content_hash=?", "updated_at=?"]
        params += [content_hash, now, skill_id]
        cur.execute(
            f"UPDATE skills SET {', '.join(sets)} WHERE id=?", params
        )
        action = "UPDATED"
    else:
        cols = [
            "id", "name", "description", "directory", "repo_owner", "repo_name",
            "repo_branch", "readme_url",
        ] + col_names + ["installed_at", "content_hash", "updated_at"]
        params = [skill_id, args.name, desc, directory, None, None, None, None]
        params += values + [now, content_hash, now]
        if has_repo_host:
            # Appended at the tail so it stays aligned with `cols`.
            cols.append("repo_host")
            params.append(repo_host)
        cur.execute(
            f"INSERT INTO skills ({', '.join(cols)}) "
            f"VALUES ({', '.join('?' * len(cols))})",
            params,
        )
        action = "INSERTED"
    con.commit()
    sel = "id, name, content_hash" + (", " + ", ".join(col_names) if col_names else "")
    row = cur.execute(
        f"SELECT {sel} FROM skills WHERE id=?", (skill_id,)
    ).fetchone()
    print(
        f"[{action}] skills: {row['name']} {_flag_summary(row, flag_cols)} "
        f"hash={row['content_hash'][:16]}..."
    )
    if warn:
        print(warn)
    for note in notes:
        print(note)
    verify_no_q("skills.description", [desc])
    con.close()


def _reject_structured_provider_edit(app_type):
    """Refuse provider shapes this helper cannot safely edit.

    MiniMax Code uses YAML custom-provider entries, Kimi Code uses a structured
    `{provider, models}` JSON object, and Antigravity cards own the gateway
    block in `~/.gemini/config/config.json` (switch-based since CCS 4.0.45).
    Do not pretend the TOML/env helpers support these formats.
    """
    if app_type == "mcode":
        raise SystemExit(
            "MiniMax Code providers live in ~/.minimax/config.yaml (custom_provider) and are "
            "edited through the CC Switch UI; this helper manages mcode prompts, skills and MCP "
            "flags only (provider-block/provider-env/provider-set-key do not support mcode)."
        )
    if app_type == "kimi":
        raise SystemExit(
            "Kimi Code providers use the structured {provider, models} shape in "
            "~/.kimi-code/config.toml and are edited through the CC Switch UI; this helper "
            "manages kimi prompts, skills and MCP flags only. Set KIMI_CODE_HOME to relocate "
            "the Kimi data directory."
        )
    if app_type == "agy":
        raise SystemExit(
            "Antigravity provider cards are switch-based since CCS 4.0.45: the selected card writes "
            "the Enterprise Gateway block (gateway.url / gateway.apiKey / gateway.wireProtocol / "
            "gateway.customHeaders / gateway.modelOptions) plus the card's models list into "
            "~/.gemini/config/config.json, and both the agy CLI and the Antigravity desktop app "
            "read that file. The official card clears the gateway block and returns agy to its own "
            "Google login. provider-block/provider-env/provider-set-key do not support agy because "
            "the file carries the key and CCS validates and writes it as a whole document; use the "
            "CC Switch card. This helper manages agy prompts, skills and MCP flags only."
        )
    if app_type == "omp":
        raise SystemExit(
            "Oh My Pi providers live in models.yml and are edited through the CC Switch UI; "
            "this helper manages omp prompts, skills and MCP flags only. models.yml may contain "
            "YAML profiles, anchors or tags that provider-block cannot safely rewrite."
        )
    if app_type == "dsh":
        raise SystemExit(
            "DeepSeek Harness providers span cordis.patch.yml profiles, .credentials.yaml and the "
            "provider database row. Use 'dsh-provider-get/set/remove' for this app, or the CC "
            "Switch UI; provider-block/provider-env/provider-set-key do not support dsh."
        )
    if app_type == "copilot":
        raise SystemExit(
            "GitHub Copilot CLI BYOK providers live in <COPILOT_HOME>/providers.json as one "
            "provider plus its models, validated as a whole document before CCS writes it; this "
            "helper manages copilot prompts, skills and MCP flags only. Use the CC Switch card; "
            "note that copilot cards never go through the CCS router."
        )
    if app_type == "workbuddy":
        raise SystemExit(
            "Tencent WorkBuddy providers are flattened into <WORKBUDDY_CONFIG_DIR>/models.json "
            "entries that each carry their own url/apiKey, tagged with ccSwitchProviderId; this "
            "helper manages workbuddy prompts, skills and MCP flags only. Use the CC Switch card "
            "and fully quit WorkBuddy before switching accounts."
        )
    if app_type == "codebuddy":
        raise SystemExit(
            "CodeBuddy providers live in <CODEBUDDY_CONFIG_DIR>/models.json, one custom entry per "
            "card with a 'custom-local:' model id; the file must stay strict JSON because CodeBuddy "
            "ignores the whole file when it contains comments, and CCS validates it as a whole "
            "document before writing. This helper manages codebuddy prompts, skills and MCP flags "
            "only; use the CC Switch card for providers."
        )
    if app_type == "zcode":
        raise SystemExit(
            "ZCode providers live in <ZCODE_HOME>/v2/provider_config.json (config.modelConfigRules "
            "plus providerOrder) and are validated as a whole document before CCS writes them; CCS "
            "never writes provider fields into v2/config.json. This helper manages zcode prompts, "
            "skills and MCP flags only; use the CC Switch card for providers."
        )
    if app_type == "qoder":
        raise SystemExit(
            "Qoder CLI providers live in <QODER_CONFIG_DIR or ~/.qoder>/settings.json (global "
            "edition) or <QODERCN_CONFIG_DIR or ~/.qoder-cn>/settings.json (cn edition) under "
            "'providers', and the default model is settings['model']['name'] ('auto' means the "
            "official auto-picker). The file is JSONC with comments CCS must preserve, provider ids "
            "are whitelisted ([A-Za-z0-9._-], not 'qoder'/'constructor'/'prototype'), and type / "
            "protocol / authType / baseUrl are validated as a whole document before CCS writes "
            "them. Which edition applies comes from settings 'qoderEdition' and otherwise falls "
            "back to the UI language. This helper manages qoder prompts, skills and MCP flags "
            "only; use the CC Switch card for providers."
        )


_YAML_SAFE_KEY = re.compile(r"^[A-Za-z_][A-Za-z0-9_.-]*$")
_YAML_RESERVED_WORDS = {"null", "true", "false", "yes", "no", "on", "off"}


def _read_optional_text(path):
    try:
        return Path(path).read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return None


def _resolve_symlink_target(path):
    """Return the final file targeted by a chain of file symlinks.

    Atomic replacement must target the linked file rather than the link itself.
    Replacing the link breaks dotfiles-managed configs; Windows may instead fail
    with error 1464. Directory links are left to the OS path resolver.
    """
    current = Path(path)
    for _ in range(40):
        try:
            is_link = current.is_symlink()
        except OSError:
            return current
        if not is_link:
            return current
        try:
            target = Path(os.readlink(current))
        except OSError:
            return current
        if target.is_absolute():
            current = target
            continue
        parent = current.parent
        if ".." in target.parts:
            try:
                parent = parent.resolve(strict=False)
            except OSError:
                pass
        current = parent / target
    raise SystemExit(f"too many symlink hops while writing {path}")


def _atomic_write_text(path, text, private=False):
    path = _resolve_symlink_target(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f".{path.name}.tmp-{os.getpid()}-{time.time_ns()}")
    existing_mode = None
    try:
        existing_mode = stat.S_IMODE(path.stat().st_mode)
    except OSError:
        pass
    try:
        with open(temp, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        if os.name != "nt":
            if private:
                os.chmod(temp, 0o600)
            elif existing_mode is not None:
                os.chmod(temp, existing_mode)
        os.replace(temp, path)
    finally:
        if temp.exists():
            temp.unlink()


def _skill_directory_hash(root):
    """Match CC Switch 4.0.27's Skill directory hash.

    Hidden entries and Python bytecode caches are excluded. Each remaining file
    contributes `relative/path + NUL + bytes + NUL`, in relative-path order.
    """
    root = Path(root)
    files = []
    for path in root.rglob("*"):
        relative = path.relative_to(root)
        if any(part.startswith(".") for part in relative.parts):
            continue
        if "__pycache__" in relative.parts or path.suffix == ".pyc":
            continue
        if path.is_file():
            files.append(path)
    files.sort(key=lambda path: path.relative_to(root).as_posix())
    hasher = hashlib.sha256()
    for path in files:
        relative = path.relative_to(root).as_posix()
        hasher.update(relative.encode("utf-8"))
        hasher.update(b"\0")
        hasher.update(path.read_bytes())
        hasher.update(b"\0")
    return hasher.hexdigest()


def _yaml_key(key):
    value = str(key)
    if _YAML_SAFE_KEY.fullmatch(value) and value.lower() not in _YAML_RESERVED_WORDS:
        return value
    return json.dumps(value, ensure_ascii=False)


def _yaml_scalar(value):
    if value is None:
        return "null"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return repr(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    raise SystemExit(f"unsupported YAML scalar: {type(value).__name__}")


def _yaml_inline(value):
    if isinstance(value, dict) and not value:
        return "{}"
    if isinstance(value, list) and not value:
        return "[]"
    if value is None or isinstance(value, (str, int, float, bool)):
        return _yaml_scalar(value)
    return None


def _render_yaml(value, indent=0):
    """Render the JSON-compatible subset used by DSH provider config."""
    pad = " " * indent
    lines = []
    if isinstance(value, dict):
        for key, item in value.items():
            prefix = f"{pad}{_yaml_key(key)}:"
            inline = _yaml_inline(item)
            if inline is not None:
                lines.append(f"{prefix} {inline}")
            else:
                lines.append(prefix)
                lines.extend(_render_yaml(item, indent + 2))
        return lines
    if isinstance(value, list):
        for item in value:
            inline = _yaml_inline(item)
            if inline is not None:
                lines.append(f"{pad}- {inline}")
            elif isinstance(item, dict):
                first = True
                for key, child in item.items():
                    prefix = f"{pad}{'- ' if first else '  '}{_yaml_key(key)}:"
                    child_inline = _yaml_inline(child)
                    if child_inline is not None:
                        lines.append(f"{prefix} {child_inline}")
                    else:
                        lines.append(prefix)
                        lines.extend(_render_yaml(child, indent + 4))
                    first = False
            else:
                lines.append(f"{pad}-")
                lines.extend(_render_yaml(item, indent + 2))
        return lines
    raise SystemExit(f"unsupported YAML node: {type(value).__name__}")


def _line_indent(line):
    if line.startswith("\t"):
        raise SystemExit("DSH YAML uses tabs; refusing to rewrite it")
    return len(line) - len(line.lstrip(" "))


def _meaningful(line):
    stripped = line.strip()
    return bool(stripped and not stripped.startswith("#"))


def resolve_dsh_home(args, cc_home=None, strict_settings=True):
    """Resolve DSH_HOME using CC Switch 4.0.26+ precedence.

    `--dsh-home` is the helper-only explicit override. Otherwise CC Switch's
    Settings > App Config > DeepSeek Harness directory wins over `DSH_HOME`,
    which wins over `~/.dsh`.
    """
    override = getattr(args, "dsh_home", None)
    if override:
        return Path(override).expanduser(), "--dsh-home"
    if cc_home:
        settings_file = Path(cc_home) / "settings.json"
        if settings_file.exists():
            try:
                with open(settings_file, "r", encoding="utf-8-sig") as f:
                    settings = json.load(f)
                if not isinstance(settings, dict):
                    raise ValueError("top-level JSON value is not an object")
            except Exception as exc:
                if strict_settings:
                    raise SystemExit(
                        f"cannot resolve dshConfigDir from {settings_file}: {exc}"
                    )
            else:
                configured = settings.get("dshConfigDir")
                if isinstance(configured, str) and configured.strip():
                    return Path(configured.strip()).expanduser(), "settings.json:dshConfigDir"
    env = os.environ.get("DSH_HOME")
    if env:
        return Path(env).expanduser(), "DSH_HOME"
    return Path.home() / ".dsh", "default"


def dsh_home(args, cc_home=None):
    return resolve_dsh_home(args, cc_home=cc_home)[0]


def copilot_home(cc_home=None):
    """GitHub Copilot CLI data dir (CCS 4.0.29+).

    CC Switch 4.0.49+ Settings > App Config directory wins over `COPILOT_HOME`,
    which wins over `~/.copilot`.
    """
    override, source = config_dir_override("copilot", cc_home)
    if override:
        return override, source
    env = os.environ.get("COPILOT_HOME")
    if env:
        return Path(env).expanduser(), "COPILOT_HOME"
    return Path.home() / ".copilot", "default"


def copilot_providers_path(home):
    """Copilot BYOK file; `COPILOT_PROVIDERS_CONFIG` overrides the whole path."""
    env = os.environ.get("COPILOT_PROVIDERS_CONFIG")
    if env:
        return Path(env).expanduser(), "COPILOT_PROVIDERS_CONFIG"
    return Path(home) / "providers.json", "default"


WORKBUDDY_EDITIONS = ("cn", "global")


def workbuddy_edition(cc_home=None):
    """Which WorkBuddy edition CCS manages (CCS 4.0.52+).

    WorkBuddy AI (international, `~/.workbuddy-ai`) and WorkBuddy (cn,
    `~/.workbuddy`) are one managed app. Upstream
    `workbuddy_config::edition_for` reads `workbuddyEdition` and otherwise falls
    back to the UI language, where a Chinese UI means the cn edition. Unlike
    Qoder, this is not purely cosmetic: the two editions use different data
    dirs, so a wrong guess reads the wrong files. Return `(edition, source)`.
    """
    settings = read_ccs_settings(cc_home or active_cc_home())
    chosen = settings.get("workbuddyEdition")
    if isinstance(chosen, str):
        value = chosen.strip().lower()
        if value in WORKBUDDY_EDITIONS:
            return value, "settings.json:workbuddyEdition"
    language = settings.get("language")
    if isinstance(language, str) and language.strip():
        edition = "cn" if language.strip().lower().startswith("zh") else "global"
        return edition, f"settings.json:language={language}"
    return "global", "default"


def workbuddy_home(cc_home=None, edition=None):
    """Tencent WorkBuddy data dir (CCS 4.0.31+; edition-split since 4.0.52).

    Precedence: the edition's Settings > App Config directory, then
    `WORKBUDDY_CONFIG_DIR`, then `~/.workbuddy-ai` (global) or `~/.workbuddy`.
    """
    if edition is None:
        edition = workbuddy_edition(cc_home)[0]
    override, source = config_dir_override("workbuddy", cc_home, edition=edition)
    if override:
        return override, source
    env = os.environ.get("WORKBUDDY_CONFIG_DIR")
    if env:
        return Path(env).expanduser(), "WORKBUDDY_CONFIG_DIR"
    folder = ".workbuddy-ai" if edition == "global" else ".workbuddy"
    return Path.home() / folder, "default"


QODER_EDITIONS = ("global", "cn")


def qoder_edition(cc_home):
    """Resolve which Qoder CLI edition CCS manages (CCS 4.0.48+).

    Upstream `qoder_config::edition_for` reads the device setting
    `qoderEdition`; when it was never chosen it falls back to the UI language,
    where a Chinese UI means the cn edition. Return `(edition, source)`.
    """
    settings = read_ccs_settings(cc_home)
    chosen = settings.get("qoderEdition")
    if isinstance(chosen, str):
        value = chosen.strip().lower()
        if value in QODER_EDITIONS:
            return value, "settings.json:qoderEdition"
    language = settings.get("language")
    if isinstance(language, str) and language.strip():
        edition = "cn" if language.strip().lower().startswith("zh") else "global"
        return edition, f"settings.json:language={language}"
    return "global", "default"


def qoder_home(edition, cc_home=None):
    """Qoder CLI data dir: the edition's Settings override, then the env var.

    Precedence (CCS 4.0.49): `qoderConfigDir` / `qoderCnConfigDir`, then
    `QODER_CONFIG_DIR` / `QODERCN_CONFIG_DIR`, then `~/.qoder` / `~/.qoder-cn`.
    """
    override, source = config_dir_override("qoder", cc_home, edition=edition)
    if override:
        return override, source
    variable, directory = (
        ("QODERCN_CONFIG_DIR", ".qoder-cn")
        if edition == "cn"
        else ("QODER_CONFIG_DIR", ".qoder")
    )
    env = os.environ.get(variable)
    if env:
        return Path(env).expanduser(), variable
    return Path.home() / directory, "default"


def qoder_settings_path(edition, cc_home=None):
    return qoder_home(edition, cc_home)[0] / "settings.json"


AGY_ROOT_SUBDIR_NAMES = ("antigravity-cli", "antigravity", "config")


def agy_root_home(cc_home=None):
    """Antigravity root dir (`~/.gemini`) as CC Switch 4.0.49+ resolves it.

    Upstream `agy_config::override_root_dir` reads `settings.json:agyConfigDir`
    (only a leading `~` expands, an empty value means unset) and, when the
    value points at a distribution sub-directory (`antigravity-cli`,
    `antigravity` or `config`), steps back to its parent
    (`agy_root_from_override`). No environment variable is consulted.
    Return `(root, source)`.
    """
    override, source = config_dir_override("agy", cc_home)
    if override:
        if override.name in AGY_ROOT_SUBDIR_NAMES and override.parent.name:
            override = override.parent
        return override, source
    return Path.home() / ".gemini", "default"


def agy_skills_dir(cc_home=None):
    """Antigravity skills dir (`<agy root>/config/skills`).

    CC Switch 4.0.58+ always syncs skills there as real directory copies:
    agy 1.5.29+ resolves a link and refuses one pointing outside that
    directory, and on Windows an NTFS reparse point is skipped.
    """
    root, source = agy_root_home(cc_home)
    return root / "config" / "skills", source


def is_link_like(path):
    """True for a symlink, and on Windows for any junction / reparse point."""
    try:
        info = os.lstat(path)
    except OSError:
        return False
    if stat.S_ISLNK(info.st_mode):
        return True
    attributes = getattr(info, "st_file_attributes", 0)
    return bool(attributes & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0))


def agy_skills_snapshot(skills_dir):
    """Immediate entries of an agy skills dir: `(count, [(name, target), ...])`.

    `links` lists link-like entries that agy 1.5.29+ cannot read in place.
    """
    try:
        entries = sorted(Path(skills_dir).iterdir(), key=lambda p: p.name.lower())
    except OSError:
        return 0, []
    links = []
    for entry in entries:
        if not is_link_like(entry):
            continue
        try:
            target = os.readlink(entry)
        except OSError:
            target = "?"
        links.append((entry.name, target))
    return len(entries), links


def workbuddy_system_shared_data_dir():
    """Shared CodeBuddy data root that holds the desktop account info file.

    Returns `None` when the platform root cannot be determined, so callers fall
    back to the plain data dir instead of guessing a machine-specific path.
    """
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA")
        if not base:
            return None
        return Path(base) / "CodeBuddyExtension" / "Data" / "Public"
    if sys.platform == "darwin":
        return (
            Path.home() / "Library" / "Application Support"
            / "CodeBuddyExtension" / "Data" / "Public"
        )
    xdg = os.environ.get("XDG_DATA_HOME")
    root = Path(xdg) if xdg else Path.home() / ".local" / "share"
    return root / "CodeBuddyExtension" / "Data" / "Public"


def _workbuddy_path_segment(value):
    """WorkBuddy only accepts plain path segments as account ids."""
    return bool(re.fullmatch(r"[A-Za-z0-9._-]+", value or "")) and value not in (".", "..")


def workbuddy_prompt_dir(home):
    """Account-scoped WorkBuddy dir holding the shared `MEMORY.md` prompt file.

    CC Switch writes WorkBuddy prompts to `user_data_dir()`, which is
    `<data dir>/user-<uid>-<enterpriseId|personal>` for the signed-in account and the
    plain data dir when the logged-out marker exists (upstream
    `services/workbuddy_account/mod.rs`). WorkBuddy must be fully quit while CCS
    switches accounts, otherwise it writes the current login back.
    """
    root = Path(home)
    if (root / "workbuddy-desktop.info.logged-out").exists():
        return root, "logged-out"
    shared = workbuddy_system_shared_data_dir()
    if shared is None:
        return root, "no-account-info"
    info = shared / "auth" / "workbuddy-desktop.info"
    try:
        payload = json.loads(info.read_text(encoding="utf-8-sig"))
    except Exception:
        return root, "no-account-info"
    account = payload.get("account") if isinstance(payload, dict) else None
    account = account if isinstance(account, dict) else {}
    uid = account.get("uid")
    if not isinstance(uid, str) or not _workbuddy_path_segment(uid):
        return root, "no-account-info"
    scope = account.get("enterpriseId")
    if not isinstance(scope, str) or not scope.strip():
        scope = "personal"
    return root / f"user-{uid}-{scope}", "account"


def dsh_profile_paths(home):
    """Every profile patch file under a DSH home.

    DSH treats `profiles/` as the home of *every* profile: `PROFILES_DIR =
    "profiles"` with `PROFILE_PATCH_FILENAME = "cordis.patch.yml"` in
    `@deepseek-ai/dsh-app-boot/profile`, and a profile may be created with any
    name the user picks. A hardcoded web/desktop/headless/acp list therefore
    skipped user-made profiles that point at the same broken provider, so this
    enumerates the directory and keeps the four known names in place as the
    fallback for a home that does not exist yet.
    """
    base = Path(home) / "profiles"
    paths = [base / "web" / "cordis.patch.yml", base / "desktop" / "cordis.patch.yml"]
    discovered = []
    try:
        for child in sorted(base.iterdir()):
            if not child.is_dir() or child.name.startswith("."):
                continue
            if child.name == "node_modules":
                continue
            candidate = child / "cordis.patch.yml"
            if candidate.exists():
                discovered.append(candidate)
    except OSError:
        discovered = []
    paths.extend(discovered)
    for name in ("headless", "acp"):
        path = base / name / "cordis.patch.yml"
        if path.exists():
            paths.append(path)
    unique = []
    seen = set()
    for path in paths:
        try:
            identity = path.parent.resolve() / path.name
        except Exception:
            identity = path
        if identity not in seen:
            seen.add(identity)
            unique.append(path)
    return unique


def _dsh_yaml_key_value(raw):
    value = raw.strip()
    if value.startswith('"') and value.endswith('"'):
        try:
            decoded = json.loads(value)
            return decoded if isinstance(decoded, str) else None
        except Exception:
            return None
    if value.startswith("'") and value.endswith("'"):
        return value[1:-1].replace("''", "'")
    return value


def _dsh_entry_bounds(lines):
    starts = [i for i, line in enumerate(lines) if re.match(r"^-\s*", line)]
    entries = []
    for pos, start in enumerate(starts):
        end = starts[pos + 1] if pos + 1 < len(starts) else len(lines)
        entries.append((start, end))
    return entries


def _dsh_find_entry(lines, must_exist=True):
    found = []
    for start, end in _dsh_entry_bounds(lines):
        for idx in range(start, end):
            stripped = lines[idx].strip()
            if re.match(r"^(?:-\s+)?id:\s*(?:\"llm-pi-ai\"|'llm-pi-ai'|llm-pi-ai)\s*(?:#.*)?$", stripped):
                found.append((start, end, idx))
                break
    if len(found) > 1:
        raise SystemExit("DSH profile has duplicate llm-pi-ai entries; refusing to rewrite")
    if not found:
        if must_exist:
            return None
        return None
    return found[0]


def _dsh_provider_location(lines, provider_id):
    entry = _dsh_find_entry(lines, must_exist=False)
    if entry is None:
        return None
    start, end, id_idx = entry
    id_indent = 2 if lines[id_idx].lstrip().startswith("- id:") else _line_indent(lines[id_idx])
    config_indent = id_indent
    config_idx = next(
        (
            i
            for i in range(id_idx + 1, end)
            if _meaningful(lines[i])
            and _line_indent(lines[i]) == config_indent
            and re.match(r"^config:\s*(?:.*)$", lines[i].strip())
        ),
        None,
    )
    if config_idx is None:
        return None
    providers_indent = config_indent + 2
    providers_idx = next(
        (
            i
            for i in range(config_idx + 1, end)
            if _meaningful(lines[i])
            and _line_indent(lines[i]) == config_indent
        ),
        end,
    )
    providers_idx_found = next(
        (
            i
            for i in range(config_idx + 1, providers_idx)
            if _meaningful(lines[i])
            and _line_indent(lines[i]) == providers_indent
            and re.match(r"^providers:\s*(.*)$", lines[i].strip())
        ),
        None,
    )
    if providers_idx_found is None:
        return None
    providers_line = lines[providers_idx_found]
    if providers_line.strip() not in ("providers:", "providers: {}", "providers: null"):
        raise SystemExit("DSH providers use unsupported flow YAML; edit it in DeepSeek Harness")
    providers_end = next(
        (
            i
            for i in range(providers_idx_found + 1, end)
            if _meaningful(lines[i]) and _line_indent(lines[i]) <= providers_indent
        ),
        end,
    )
    provider_indent = providers_indent + 2
    block_start = None
    for idx in range(providers_idx_found + 1, providers_end):
        if not _meaningful(lines[idx]) or _line_indent(lines[idx]) != provider_indent:
            continue
        stripped = lines[idx].strip()
        if ":" not in stripped:
            continue
        key = _dsh_yaml_key_value(stripped.split(":", 1)[0])
        if key == provider_id:
            block_start = idx
            break
    block_end = None
    if block_start is not None:
        block_end = next(
            (
                i
                for i in range(block_start + 1, providers_end)
                if _meaningful(lines[i]) and _line_indent(lines[i]) <= provider_indent
            ),
            providers_end,
        )
        block_text = "\n".join(lines[block_start:block_end])
        if "!!" in block_text or re.search(r"(^|\s)[&*][A-Za-z0-9_]", block_text):
            raise SystemExit(
                f"DSH provider '{provider_id}' uses YAML tags, anchors or aliases; "
                "edit it in DeepSeek Harness"
            )
    return {
        "entry_end": end,
        "id_idx": id_idx,
        "id_indent": id_indent,
        "config_idx": config_idx,
        "config_indent": config_indent,
        "providers_idx": providers_idx_found,
        "providers_indent": providers_indent,
        "providers_end": providers_end,
        "provider_indent": provider_indent,
        "block_start": block_start,
        "block_end": block_end,
    }


def _dsh_provider_block(text, provider_id):
    if text is None:
        return None
    lines = text.splitlines()
    loc = _dsh_provider_location(lines, provider_id)
    if not loc or loc["block_start"] is None:
        return None
    return "\n".join(lines[loc["block_start"]:loc["block_end"]]).strip()


def _dsh_replace_provider(text, provider_id, native=None):
    lines = [] if text is None else text.splitlines()
    entry = _dsh_find_entry(lines, must_exist=False)
    if entry is None:
        if native is None:
            return text or ""
        new = ["- id: llm-pi-ai", "  config:", "    providers:"] + _render_yaml(
            {provider_id: native}, 6
        )
        prefix = text or ""
        if prefix and not prefix.endswith("\n"):
            prefix += "\n"
        if prefix.strip():
            prefix += "\n"
        return prefix + "\n".join(new) + "\n"

    start, end, id_idx = entry
    id_indent = 2 if lines[id_idx].lstrip().startswith("- id:") else _line_indent(lines[id_idx])
    config_indent = id_indent
    providers_indent = config_indent + 2
    provider_indent = providers_indent + 2
    rendered = [] if native is None else _render_yaml({provider_id: native}, provider_indent)

    if _dsh_provider_location(lines, provider_id) is None:
        config_idx = next(
            (
                i
                for i in range(id_idx + 1, end)
                if _meaningful(lines[i])
                and _line_indent(lines[i]) == config_indent
                and re.match(r"^config:\s*(.*)$", lines[i].strip())
            ),
            None,
        )
        if config_idx is None and native is None:
            return text or ""
        inserted = [
            " " * config_indent + "config:",
            " " * providers_indent + "providers:",
        ]
        if native is not None:
            inserted += _render_yaml({provider_id: native}, provider_indent)
        else:
            inserted[1] = " " * providers_indent + "providers: {}"
        if config_idx is not None:
            lines[config_idx:config_idx + 1] = inserted
        else:
            lines[id_idx + 1:id_idx + 1] = inserted
        return "\n".join(lines).rstrip("\n") + "\n"

    loc = _dsh_provider_location(lines, provider_id)
    providers_line = lines[loc["providers_idx"]]
    if providers_line.strip() != "providers:":
        lines[loc["providers_idx"]] = " " * providers_indent + "providers:"

    # Re-locate after converting an inline empty/null providers mapping.
    loc = _dsh_provider_location(lines, provider_id)
    if loc is None:
        # The conversion removed the inline value but no provider existed.
        lines[loc["providers_idx"]:loc["providers_idx"] + 1] = [
            " " * providers_indent + "providers:"
        ]
        insert_at = loc["providers_idx"] + 1
        if native is not None:
            lines[insert_at:insert_at] = _render_yaml({provider_id: native}, provider_indent)
        return "\n".join(lines).rstrip("\n") + "\n"

    if loc["block_start"] is not None:
        if native is None:
            del lines[loc["block_start"]:loc["block_end"]]
        else:
            lines[loc["block_start"]:loc["block_end"]] = rendered
    elif native is not None:
        insert_at = loc["providers_idx"] + 1
        lines[insert_at:insert_at] = rendered
    elif native is None:
        return text or ""

    loc = _dsh_provider_location(lines, provider_id)
    remaining = []
    if loc:
        for idx in range(loc["providers_idx"] + 1, loc["providers_end"]):
            if not _meaningful(lines[idx]) or _line_indent(lines[idx]) != loc["provider_indent"]:
                continue
            stripped = lines[idx].strip()
            if ":" in stripped:
                remaining.append(_dsh_yaml_key_value(stripped.split(":", 1)[0]))
    if not remaining and loc:
        keep_comments = [
            line
            for line in lines[loc["providers_idx"] + 1:loc["providers_end"]]
            if line.strip().startswith("#")
        ]
        lines[loc["providers_idx"]] = " " * loc["providers_indent"] + "providers: {}"
        lines[loc["providers_idx"] + 1:loc["providers_end"]] = keep_comments

    return "\n".join(lines).rstrip("\n") + "\n"


def _dsh_update_credential_ref(text, reference, api_key=None, remove=False):
    if remove:
        api_key = None
    elif api_key is None:
        return text or ""
    lines = [] if text is None else text.splitlines()
    if not [line for line in lines if _meaningful(line)]:
        if remove:
            return text or ""
        return (
            "version: 1\n"
            "refs:\n"
            f"  {reference}: {json.dumps(api_key, ensure_ascii=False)}\n"
            "records: {}\n"
        )
    version_idx = next(
        (i for i, line in enumerate(lines) if re.match(r"^version:\s*1\s*(?:#.*)?$", line)),
        None,
    )
    if version_idx is None:
        raise SystemExit("DSH credentials must use version: 1; refusing to rewrite")
    refs_idx = next(
        (i for i, line in enumerate(lines) if re.match(r"^refs:\s*(.*)$", line)),
        None,
    )
    if refs_idx is None:
        if remove:
            return "\n".join(lines).rstrip("\n") + "\n"
        lines[version_idx + 1:version_idx + 1] = [
            "refs:",
            f"  {reference}: {json.dumps(api_key, ensure_ascii=False)}",
        ]
        return "\n".join(lines).rstrip("\n") + "\n"
    inline = lines[refs_idx].split(":", 1)[1].strip()
    if inline not in ("", "{}", "null"):
        raise SystemExit("DSH credentials refs use unsupported flow YAML; refusing to rewrite")
    lines[refs_idx] = "refs:"
    refs_end = next(
        (
            i
            for i in range(refs_idx + 1, len(lines))
            if _meaningful(lines[i]) and _line_indent(lines[i]) == 0
        ),
        len(lines),
    )
    key_idx = next(
        (
            i
            for i in range(refs_idx + 1, refs_end)
            if _meaningful(lines[i])
            and _line_indent(lines[i]) == 2
            and ":" in lines[i]
            and _dsh_yaml_key_value(lines[i].strip().split(":", 1)[0]) == reference
        ),
        None,
    )
    if remove:
        if key_idx is not None:
            del lines[key_idx]
    else:
        value_line = f"  {reference}: {json.dumps(api_key, ensure_ascii=False)}"
        if key_idx is None:
            lines[refs_idx + 1:refs_idx + 1] = [value_line]
        else:
            lines[key_idx] = value_line
    return "\n".join(lines).rstrip("\n") + "\n"


def _dsh_home_shadows_providers(home):
    path = Path(home) / "cordis.patch.yml"
    text = _read_optional_text(path)
    if not text:
        return False
    lines = text.splitlines()
    entry = _dsh_find_entry(lines, must_exist=False)
    if not entry:
        return False
    start, end, id_idx = entry
    for idx in range(id_idx + 1, end):
        line = lines[idx]
        if _meaningful(line) and re.match(r"^\s*config:\s*", line):
            value = line.split(":", 1)[1].strip()
            return value not in ("", "{}", "null")
    return False


def _dsh_has_entry(text, entry_id):
    lines = [] if text is None else text.splitlines()
    pattern = re.compile(
        rf"^(?:-\s+)?id:\s*(?:\"{re.escape(entry_id)}\"|'{re.escape(entry_id)}'|{re.escape(entry_id)})\s*(?:#.*)?$"
    )
    for start, end in _dsh_entry_bounds(lines):
        if any(pattern.match(lines[idx].strip()) for idx in range(start, end)):
            return True
    return False


def _dsh_credentials_has_ref(text, reference):
    lines = [] if text is None else text.splitlines()
    refs_idx = next(
        (i for i, line in enumerate(lines) if re.match(r"^refs:\s*(?:#.*)?$", line)),
        None,
    )
    if refs_idx is None:
        return False
    refs_end = next(
        (
            i
            for i in range(refs_idx + 1, len(lines))
            if _meaningful(lines[i]) and _line_indent(lines[i]) == 0
        ),
        len(lines),
    )
    for idx in range(refs_idx + 1, refs_end):
        if not _meaningful(lines[idx]) or _line_indent(lines[idx]) != 2:
            continue
        key, sep, value = lines[idx].strip().partition(":")
        if sep and _dsh_yaml_key_value(key) == reference and value.strip():
            return True
    return False


def _dsh_restore_headless_credentials(path, text, native, credentials_text):
    """Restore the managed credential store in an existing headless profile.

    DSH's shipped headless profile disables `.credentials.yaml`, so a provider
    whose key is stored there otherwise fails with MISSING_CREDENTIAL. An
    explicit user-authored credentials entry is always preserved.
    """
    if Path(path).parent.name != "headless":
        return text or ""
    reference = native.get("apiKeyEnv")
    if not isinstance(reference, str) or not _dsh_credentials_has_ref(
        credentials_text, reference
    ):
        return text or ""
    if _dsh_has_entry(text, "credentials"):
        return text or ""
    prefix = text or ""
    if prefix and not prefix.endswith("\n"):
        prefix += "\n"
    if prefix and not prefix.endswith("\n\n"):
        prefix += "\n"
    return prefix + "- id: credentials\n  disabled: false\n"


def _dsh_validate_provider(provider_id, config):
    if (
        not provider_id
        or provider_id == "deepseek-official"
        or provider_id.startswith("-")
        or provider_id.endswith("-")
        or "--" in provider_id
        or not re.fullmatch(r"[a-z0-9-]+", provider_id)
    ):
        raise SystemExit(
            "DSH provider ids must be lowercase hyphenated identifiers; "
            "deepseek-official is reserved"
        )
    if not isinstance(config, dict):
        raise SystemExit("DSH provider config must be a JSON object")
    if config.get("api") not in (
        "openai-completions", "openai-responses", "anthropic-messages"
    ):
        raise SystemExit("DSH api must be openai-completions, openai-responses or anthropic-messages")
    base_url = config.get("options", {}).get("baseURL")
    parsed = urlparse(base_url) if isinstance(base_url, str) else None
    if not parsed or parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise SystemExit("DSH options.baseURL must be a valid http(s) URL")
    api_key = config.get("options", {}).get("apiKey")
    api_key = api_key if isinstance(api_key, str) and api_key.strip() else ""
    api_key_env = config.get("apiKeyEnv")
    api_key_env = api_key_env if isinstance(api_key_env, str) and api_key_env else ""
    if not api_key and not api_key_env:
        raise SystemExit("DSH requires options.apiKey or an existing apiKeyEnv reference")
    models = config.get("models")
    if not isinstance(models, dict) or not models:
        raise SystemExit("DSH requires at least one model")
    for model_id, model in models.items():
        if not isinstance(model_id, str) or not model_id.strip() or not isinstance(model, dict):
            raise SystemExit("DSH models must map non-empty ids to JSON objects")
        limit = model.get("limit") or {}
        for field in ("context", "output"):
            value = limit.get(field) if isinstance(limit, dict) else None
            if value is not None and (
                not isinstance(value, int) or isinstance(value, bool) or value <= 0
            ):
                raise SystemExit("DSH model capacities must be positive integers")
    return api_key, api_key_env


# Keys accepted by DSH's `llm-pi-ai` schema for a model's `reasoningEfforts`
# map (CCS 4.0.38 `src-tauri/src/dsh_config.rs` DSH_REASONING_EFFORT_LEVELS).
DSH_REASONING_EFFORT_LEVELS = (
    "off", "minimal", "low", "medium", "high", "xhigh", "max",
)


def normalize_reasoning_efforts(value, where="reasoningEfforts"):
    """Normalize a `reasoningEfforts` map without silently losing meaning.

    `llm-pi-ai` accepts `false`, or a non-empty map keyed by
    [`DSH_REASONING_EFFORT_LEVELS`] whose values are `string | null`. YAML 1.1
    parsers turn an unquoted `off: null` into the boolean key `false`, and DSH
    then refuses the whole provider block, which is why every third-party
    provider disappears (#9785). Renaming that key back to `off` is lossless,
    so it is applied and reported.

    Everything else — an unknown level name, a value that is not a string or
    null, a value that is not a map at all — cannot be repaired without
    guessing what the author meant. Those raise instead of being dropped,
    because a silently trimmed map is how a working config turns into one that
    DSH refuses for a different reason later.

    Returns ``(normalized, changes)`` where `changes` lists human-readable
    notes for the caller to print.
    """
    changes = []
    if value is False:
        return False, changes
    if not isinstance(value, dict):
        raise SystemExit(
            f"{where} must be false or a map of "
            f"{'/'.join(DSH_REASONING_EFFORT_LEVELS)}, not "
            f"{type(value).__name__}; DSH refuses the whole provider block otherwise"
        )
    normalized = {}
    for key, entry in value.items():
        if key is False or key == "false":
            if "off" in normalized:
                changes.append(
                    "dropped a second 'off' entry ('false' key already mapped to 'off')"
                )
                continue
            changes.append(
                "renamed key 'false' to 'off' (a YAML 1.1 parser turned an unquoted "
                "`off` into a boolean; #9785)"
            )
            key = "off"
        if not isinstance(key, str) or key not in DSH_REASONING_EFFORT_LEVELS:
            raise SystemExit(
                f"{where} level {key!r} is not one of "
                f"{'/'.join(DSH_REASONING_EFFORT_LEVELS)}; DSH refuses the block. "
                "Fix the level name instead of letting it be dropped"
            )
        if not (isinstance(entry, str) or entry is None):
            raise SystemExit(
                f"{where}.{key} is {type(entry).__name__}, not a string or null; "
                "DSH refuses the block. Give the wire value to send, or use null "
                "for 'off'"
            )
        normalized[key] = entry
    if not normalized:
        raise SystemExit(
            f"{where} is an empty map; DSH refuses it — declare a thinking level "
            "or set reasoningEfforts to false"
        )
    return normalized, changes


def _dsh_native_provider(provider_id, config, credentials_text):
    api_key, api_key_env = _dsh_validate_provider(provider_id, config)
    cfg = json.loads(json.dumps(config, ensure_ascii=False))
    native = cfg
    for key in ("name", "options", "kind", "enabled", "headers"):
        native.pop(key, None)
    native["displayName"] = config.get("name") or provider_id
    native["baseURL"] = config["options"]["baseURL"]
    headers = config["options"].get("headers")
    if isinstance(headers, dict) and headers:
        native["headers"] = headers
    reference = api_key_env or (
        f"CC_SWITCH_DSH_{provider_id.replace('-', '_').upper()}"
    )
    if api_key:
        reference = f"CC_SWITCH_DSH_{provider_id.replace('-', '_').upper()}"
        credentials_text = _dsh_update_credential_ref(
            credentials_text, reference, api_key=api_key
        )
        native["apiKeyEnv"] = reference
    elif api_key_env:
        native["apiKeyEnv"] = api_key_env

    models = []
    for model_id, source in config["models"].items():
        model = json.loads(json.dumps(source, ensure_ascii=False))
        model["id"] = model_id
        limit = model.pop("limit", None)
        if isinstance(limit, dict):
            if "context" in limit:
                model["contextWindow"] = limit["context"]
            if "output" in limit:
                model["maxTokens"] = limit["output"]
        modalities = model.pop("modalities", None)
        raw_input = (
            modalities.get("input")
            if isinstance(modalities, dict)
            else None
        )
        if raw_input is None:
            raw_input = model.pop("input", None)
        else:
            model.pop("input", None)
        allowed_input = []
        dropped_input = []
        if isinstance(raw_input, list):
            for value in raw_input:
                if value in ("text", "image"):
                    if value not in allowed_input:
                        allowed_input.append(value)
                else:
                    dropped_input.append(value)
        if dropped_input:
            print(
                f"[WARN] DSH model {model_id!r}: filtered unsupported input modalities "
                f"{dropped_input!r}; DSH accepts only 'text' and 'image'"
            )
        if allowed_input:
            model["input"] = allowed_input
        _dsh_apply_reasoning(model, f"model {model_id!r}")
        models.append(model)
    native["models"] = models

    overrides = native.get("modelOverrides")
    if isinstance(overrides, dict):
        for model_id, override in overrides.items():
            if isinstance(override, dict):
                _dsh_apply_reasoning(
                    override, f"modelOverrides[{model_id}]", default=False
                )

    # Validate the candidate we are about to write, not the input we read: the
    # normalization above can leave a map that DSH still refuses (empty, or
    # offering nothing beyond 'off'), and that must fail here rather than turn
    # into a provider that silently disappears after the next DSH start.
    problems = []
    for model in native["models"]:
        problems += _dsh_efforts_issues(
            f"model {model.get('id')!r}",
            model.get("reasoningEfforts"),
            "reasoningEfforts" in model,
        )
    if isinstance(overrides, dict):
        for model_id, override in overrides.items():
            if isinstance(override, dict):
                problems += _dsh_efforts_issues(
                    f"modelOverrides[{model_id}]",
                    override.get("reasoningEfforts"),
                    "reasoningEfforts" in override,
                )
    if problems:
        raise SystemExit(
            "refusing to write a DSH provider DSH would reject:\n  "
            + "\n  ".join(problems)
        )
    return native, credentials_text


def _dsh_apply_reasoning(model, where, default=True):
    """Normalize one model's `reasoning`/`reasoningEfforts` pair in place."""
    reasoning = model.pop("reasoning", None)
    if reasoning is False:
        model["reasoningEfforts"] = False
        return
    if "reasoningEfforts" in model:
        normalized, changes = normalize_reasoning_efforts(
            model["reasoningEfforts"], where=f"{where} reasoningEfforts"
        )
        for change in changes:
            print(f"[WARN] DSH {where}: {change}")
        if normalized is None:
            model.pop("reasoningEfforts", None)
            print(
                f"[WARN] DSH {where}: reasoningEfforts had no usable entry, so the "
                "key was removed and the installed catalog's capability applies"
            )
        else:
            model["reasoningEfforts"] = normalized
    if default and reasoning is True and "reasoningEfforts" not in model:
        model["reasoningEfforts"] = {
            "off": None, "low": "low", "medium": "medium", "high": "high"
        }
        print(
            f"[WARN] DSH {where}: reasoning was true without reasoningEfforts, so the "
            "default four levels were written"
        )


def _dsh_db_upsert(con, provider_id, config):
    name = config.get("name") or provider_id
    row = con.execute(
        "SELECT id FROM providers WHERE id=? AND app_type='dsh'", (provider_id,)
    ).fetchone()
    payload = json.dumps(config, ensure_ascii=False)
    if row:
        con.execute(
            "UPDATE providers SET name=?, settings_config=? WHERE id=? AND app_type='dsh'",
            (name, payload, provider_id),
        )
    else:
        con.execute(
            "INSERT INTO providers (id, app_type, name, settings_config) VALUES (?,?,?,?)",
            (provider_id, "dsh", name, payload),
        )


def _dsh_restore_files(originals):
    for path, old_text in originals.items():
        try:
            if old_text is None:
                path.unlink(missing_ok=True)
            else:
                _atomic_write_text(
                    path, old_text, private=(path.name == ".credentials.yaml")
                )
        except Exception:
            pass


def _dsh_apply_file_set(args, db_path, writes, db_change):
    if not getattr(args, "apply", False):
        for path in writes:
            print(f"[DRY-RUN] would update {path}")
        return
    cc_home = resolve_paths(args)[0]
    backup_db(cc_home, db_path, "dsh-provider")
    originals = {path: _read_optional_text(path) for path in writes}
    con = connect(db_path)
    try:
        db_change(con)
        for path, text in writes.items():
            _atomic_write_text(path, text, private=(path.name == ".credentials.yaml"))
        con.commit()
    except Exception:
        con.rollback()
        _dsh_restore_files(originals)
        raise
    finally:
        con.close()


def cmd_provider_block(args):
    block = read_text(args.block_file) if args.block_file else (args.block or "")
    cc_home, db_path = resolve_paths(args)
    _reject_structured_provider_edit(getattr(args, "app_type", None))
    run_preflight(args, cc_home, db_path, command="provider-block")
    con = connect(db_path)
    cur = con.cursor()
    provider_id = resolve_provider_id(cur, cc_home, args.app_type, args.provider_id)
    section = args.section.strip()
    row = cur.execute(
        "SELECT app_type, settings_config FROM providers WHERE id=?", (provider_id,)
    ).fetchone()
    if not row:
        raise SystemExit(f"provider not found: {provider_id}")
    _reject_structured_provider_edit(row["app_type"])
    obj = json.loads(row["settings_config"])
    if "config" not in obj or not isinstance(obj.get("config"), str):
        raise SystemExit(
            f"provider {provider_id} has no 'config' TOML text "
            "(claude/claude-desktop providers store env instead); use 'provider-env'"
        )
    cfg = obj.get("config", "")
    lines = cfg.splitlines(keepends=True)

    def line_strip(line):
        return line.rstrip("\r\n")

    start = next((i for i, line in enumerate(lines) if line_strip(line) == section), None)
    if start is not None:
        if not args.replace:
            raise SystemExit(f"section already exists: {section} (use --replace)")
        end = len(lines)
        for j in range(start + 1, len(lines)):
            if lines[j].lstrip().startswith("[") and not _is_sub_section(section, line_strip(lines[j])):
                end = j
                break
        lines = lines[:start] + [block] + lines[end:]
        action = "REPLACED"
    else:
        if args.insert_before:
            target = args.insert_before.strip()
            pos = next((i for i, line in enumerate(lines) if line_strip(line) == target), None)
            if pos is None:
                raise SystemExit(f"--insert-before section not found: {target}")
            lines.insert(pos, block)
            action = f"INSERTED_BEFORE {target}"
        else:
            cfg = cfg.rstrip() + "\n\n" + block.rstrip() + "\n"
            lines = cfg.splitlines(keepends=True)
            action = "APPENDED"
    obj["config"] = "".join(lines)
    if getattr(args, "check_semantics", False):
        try:
            prow = cur.execute(
                "SELECT category, meta FROM providers WHERE id=?", (provider_id,)
            ).fetchone()
        except sqlite3.OperationalError:
            prow = None
        try:
            pmeta = json.loads(prow["meta"] or "{}") if prow else {}
        except Exception:
            pmeta = {}
        issues = find_header_issues(
            "".join(lines),
            is_provider_config=True,
            is_official=bool(prow and prow["category"] == "official"),
            provider_type=pmeta.get("provider_type"),
        )
        if issues:
            print("[CHECK-SEMANTICS] issues in resulting provider config:")
            for iss in issues[:30]:
                print("  -", iss)
            raise SystemExit(2)
    cur.execute(
        "UPDATE providers SET settings_config=? WHERE id=?",
        (json.dumps(obj, ensure_ascii=False), provider_id),
    )
    con.commit()
    cfg2 = json.loads(cur.execute("SELECT settings_config FROM providers WHERE id=?", (provider_id,)).fetchone()["settings_config"])["config"]
    print(f"[{action}] provider config: section present={section in cfg2}")
    con.close()


def cmd_provider_env(args):
    cc_home, db_path = resolve_paths(args)
    _reject_structured_provider_edit(getattr(args, "app_type", None))
    run_preflight(args, cc_home, db_path, command="provider-env")
    con = connect(db_path)
    cur = con.cursor()
    provider_id = resolve_provider_id(cur, cc_home, args.app_type, args.provider_id)
    row = cur.execute(
        "SELECT app_type, settings_config FROM providers WHERE id=?", (provider_id,)
    ).fetchone()
    if not row:
        raise SystemExit(f"provider not found: {provider_id}")
    _reject_structured_provider_edit(row["app_type"])
    obj = json.loads(row["settings_config"])
    env = obj.get("env")
    if not isinstance(env, dict):
        env = {}
    for kv in args.set or []:
        k, sep, v = kv.partition("=")
        if not sep or not k.strip():
            raise SystemExit(f"--set expects KEY=VALUE, got: {kv}")
        env[k.strip()] = v
    for k in args.remove or []:
        env.pop(k, None)
    obj["env"] = env
    cur.execute(
        "UPDATE providers SET settings_config=? WHERE id=?",
        (json.dumps(obj, ensure_ascii=False), provider_id),
    )
    con.commit()
    row = cur.execute("SELECT settings_config FROM providers WHERE id=?", (provider_id,)).fetchone()
    env2 = json.loads(row["settings_config"]).get("env", {})
    print(f"[UPDATED] provider {provider_id} env keys: {sorted(env2.keys())}")
    verify_no_q("provider.env values", list(env2.values()))
    con.close()


def cmd_provider_set_key(args):
    cc_home, db_path = resolve_paths(args)
    _reject_structured_provider_edit(getattr(args, "app_type", None))
    run_preflight(args, cc_home, db_path, command="provider-set-key")
    con = connect(db_path)
    cur = con.cursor()
    provider_id = resolve_provider_id(cur, cc_home, args.app_type, args.provider_id)
    row = cur.execute(
        "SELECT app_type, settings_config FROM providers WHERE id=?", (provider_id,)
    ).fetchone()
    if not row:
        raise SystemExit(f"provider not found: {provider_id}")
    _reject_structured_provider_edit(row["app_type"])
    obj = json.loads(row["settings_config"])
    if "config" not in obj or not isinstance(obj.get("config"), str):
        raise SystemExit(
            f"provider {provider_id} has no 'config' TOML text; use 'provider-env' for env-only providers"
        )
    cfg = obj.get("config", "")
    new_cfg = edit_snippet_key("codex", cfg, args.key, args.value or "", args.remove)
    tomllib.loads(new_cfg)
    obj["config"] = new_cfg
    cur.execute(
        "UPDATE providers SET settings_config=? WHERE id=?",
        (json.dumps(obj, ensure_ascii=False), provider_id),
    )
    con.commit()
    line = next(
        (l.strip() for l in new_cfg.splitlines() if l.strip().startswith(args.key + " =")),
        None,
    )
    if args.remove:
        print(f"[REMOVED] provider {provider_id} key '{args.key}'")
    else:
        print(f"[SET] provider {provider_id} key '{args.key}' -> {line}")
    con.close()


def _require_dsh_schema(db_path):
    if not schema_at_least(db_path, 24):
        raise SystemExit("DeepSeek Harness support requires CC Switch 4.0.22+ (schema v24)")
    con = connect(db_path)
    try:
        if "enabled_dsh" not in table_columns(con, "mcp_servers"):
            raise SystemExit("DeepSeek Harness support requires schema v24 (enabled_dsh)")
    finally:
        con.close()


def cmd_dsh_provider_get(args):
    _, db_path = resolve_paths(args)
    _require_dsh_schema(db_path)
    con = connect(db_path)
    try:
        row = con.execute(
            "SELECT settings_config FROM providers WHERE id=? AND app_type='dsh'",
            (args.provider_id,),
        ).fetchone()
    finally:
        con.close()
    if not row:
        raise SystemExit(f"DSH provider not found: {args.provider_id}")
    try:
        config = json.loads(row["settings_config"])
    except Exception as exc:
        raise SystemExit(f"DSH provider database JSON is invalid: {exc}")
    print(json.dumps(config, ensure_ascii=False, indent=2))


def cmd_dsh_provider_set(args):
    cc_home, db_path = resolve_paths(args)
    run_preflight(args, cc_home, db_path, command="dsh-provider-set")
    _require_dsh_schema(db_path)
    home, home_source = resolve_dsh_home(args, cc_home=cc_home)
    print(f"dsh_home: {home} ({home_source})")
    if _dsh_home_shadows_providers(home):
        raise SystemExit(
            f"DSH providers are shadowed by llm-pi-ai config in {home / 'cordis.patch.yml'}; "
            "remove that home-level config first"
        )
    raw = read_text(args.config_file) if args.config_file else args.config
    try:
        config = json.loads(raw)
    except Exception as exc:
        raise SystemExit(f"invalid DSH provider JSON: {exc}")
    # Read credentials once and carry the reference update through all profiles.
    credentials_text = _read_optional_text(home / ".credentials.yaml")
    native, credentials_text = _dsh_native_provider(
        args.provider_id, config, credentials_text
    )
    profiles = dsh_profile_paths(home)
    blocks = {}
    for path in profiles:
        try:
            blocks[path] = _dsh_provider_block(
                _read_optional_text(path), args.provider_id
            )
        except SystemExit as exc:
            raise SystemExit(f"{path}: {exc}")
    distinct = {block for block in blocks.values() if block is not None}
    if len(distinct) > 1:
        raise SystemExit(
            "DSH profile copies of this provider differ; edit or repair them in DeepSeek Harness first"
        )
    writes = {}
    for path in profiles:
        try:
            next_text = _dsh_replace_provider(
                _read_optional_text(path), args.provider_id, native
            )
            writes[path] = _dsh_restore_headless_credentials(
                path, next_text, native, credentials_text
            )
        except SystemExit as exc:
            raise SystemExit(f"{path}: {exc}")
    for path in profiles:
        if _dsh_provider_block(writes[path], args.provider_id) is None:
            raise SystemExit(f"DSH provider projection verification failed for {path}")
    if credentials_text is not None:
        writes[home / ".credentials.yaml"] = credentials_text
    if not args.apply:
        print(f"[DRY-RUN] would upsert DSH provider {args.provider_id}")
        _dsh_apply_file_set(
            args, db_path, writes,
            lambda con: _dsh_db_upsert(con, args.provider_id, config),
        )
        return
    _dsh_apply_file_set(
        args, db_path, writes,
        lambda con: _dsh_db_upsert(con, args.provider_id, config),
    )
    for path in profiles:
        if _dsh_provider_block(_read_optional_text(path), args.provider_id) is None:
            raise SystemExit(f"DSH provider verification failed in {path}")
    print(
        f"[UPSERTED] dsh provider {args.provider_id}: "
        f"{len(profiles)} profile(s) + credentials + database"
    )


def cmd_dsh_provider_remove(args):
    cc_home, db_path = resolve_paths(args)
    run_preflight(args, cc_home, db_path, command="dsh-provider-remove")
    _require_dsh_schema(db_path)
    home, home_source = resolve_dsh_home(args, cc_home=cc_home)
    print(f"dsh_home: {home} ({home_source})")
    profiles = dsh_profile_paths(home)
    originals = {}
    blocks = {}
    for path in profiles:
        try:
            originals[path] = _read_optional_text(path)
            blocks[path] = _dsh_provider_block(
                originals[path], args.provider_id
            )
        except SystemExit as exc:
            raise SystemExit(f"{path}: {exc}")
    distinct = {block for block in blocks.values() if block is not None}
    if len(distinct) > 1:
        raise SystemExit(
            "DSH profile copies of this provider differ; edit or repair them in DeepSeek Harness first"
        )
    credentials_path = home / ".credentials.yaml"
    credentials_text = _read_optional_text(credentials_path)
    reference = f"CC_SWITCH_DSH_{args.provider_id.replace('-', '_').upper()}"
    credentials_text = _dsh_update_credential_ref(
        credentials_text, reference, remove=True
    )
    writes = {}
    for path, text in originals.items():
        try:
            writes[path] = _dsh_replace_provider(text, args.provider_id, None)
        except SystemExit as exc:
            raise SystemExit(f"{path}: {exc}")
    for path in profiles:
        if _dsh_provider_block(writes[path], args.provider_id) is not None:
            raise SystemExit(f"DSH provider removal projection failed for {path}")
    if credentials_text is not None:
        writes[credentials_path] = credentials_text
    if not args.apply:
        print(f"[DRY-RUN] would remove DSH provider {args.provider_id}")
        _dsh_apply_file_set(
            args, db_path, writes,
            lambda con: con.execute(
                "DELETE FROM providers WHERE id=? AND app_type='dsh'",
                (args.provider_id,),
            ),
        )
        return
    _dsh_apply_file_set(
        args, db_path, writes,
        lambda con: con.execute(
            "DELETE FROM providers WHERE id=? AND app_type='dsh'",
            (args.provider_id,),
        ),
    )
    for path in profiles:
        if _dsh_provider_block(_read_optional_text(path), args.provider_id) is not None:
            raise SystemExit(f"DSH provider removal verification failed in {path}")
    print(f"[REMOVED] dsh provider {args.provider_id} from profiles, credentials and database")


def cmd_set_flags(args):
    updates = {}
    for app, col in FLAG_COLUMNS:
        val = getattr(args, app, None)
        if val is not None:
            updates[col] = int(val)
    if not updates:
        raise SystemExit("provide at least one flag with 0 or 1 (e.g. --claude 1 --codex 0)")
    cc_home, db_path = resolve_paths(args)
    run_preflight(args, cc_home, db_path, command="set-flags")
    con = connect(db_path)
    cur = con.cursor()
    cols = table_columns(con, args.table)
    if args.table == "skills":
        for app in ("pi", "omp"):
            if getattr(args, app, None) is not None:
                raise SystemExit(
                    f"{app} skills are enabled by existence in their native skills directory; "
                    "there is no database flag to toggle"
                )
    missing = [col for col in updates if col not in cols]
    if missing:
        raise SystemExit(
            f"{args.table}: column(s) not present in this CCS schema: {', '.join(missing)}; "
            "upgrade CC Switch (enabled_pi needs 4.0+, enabled_agy needs 4.0.18+, "
            "enabled_kimi needs 4.0.19+, enabled_omp needs 4.0.20+, "
            "enabled_dsh needs 4.0.22+, enabled_copilot needs 4.0.29+ (schema v25), "
            "enabled_workbuddy needs 4.0.31+ (schema v26), enabled_codebuddy needs "
            "4.0.41+ (schema v28), enabled_zcode needs 4.0.44+ (schema v29), "
            "enabled_qoder needs 4.0.48+ (schema v31), "
            "enabled_mcode needs 3.20.4+)"
        )
    wants_on = any(updates.get(col) for col in updates)
    selected = "name, server_config" if args.table == "mcp_servers" else "name"
    row = cur.execute(
        f"SELECT {selected} FROM {args.table} WHERE name=?", (args.name,)
    ).fetchone()
    if not row:
        raise SystemExit(f"{args.table} row not found: {args.name}")
    if args.table == "mcp_servers" and wants_on:
        # Turning an app on for a row CC Switch cannot read would create an
        # enabled entry the panel cannot display or edit. Turning one off is
        # allowed: that only removes exposure.
        _refuse_unreadable_mcp_row(
            row["server_config"], args.name, "--force", getattr(args, "force", False)
        )
    sets = ", ".join(f"{col}=?" for col in updates)
    cur.execute(f"UPDATE {args.table} SET {sets} WHERE name=?", (*updates.values(), args.name))
    con.commit()
    flag_cols = [(app, col) for app, col in FLAG_COLUMNS if col in cols]
    sel = "name, " + ", ".join(col for _, col in flag_cols)
    row = cur.execute(
        f"SELECT {sel} FROM {args.table} WHERE name=?", (args.name,)
    ).fetchone()
    print(f"[UPDATED] {args.table}/{row['name']}: {_flag_summary(row, flag_cols)}")
    con.close()


def cmd_check(args):
    _, db_path = resolve_paths(args)
    con = connect_readonly(db_path)
    cur = con.cursor()
    hits = []

    def text_scan(table, cols):
        for col in cols:
            try:
                rows = cur.execute(
                    f"SELECT rowid, CAST({col} AS TEXT) AS v FROM {table} "
                    f"WHERE CAST({col} AS TEXT) LIKE '%?%'"
                )
            except sqlite3.OperationalError:
                # Older or trimmed schemas may lack a column; skip it.
                continue
            for row in rows:
                hits.append((table, col, row["rowid"], row["v"][:80]))

    for table, cols in (
        ("mcp_servers", ("name", "description", "tags", "server_config")),
        ("skills", ("name", "description", "directory")),
        ("prompts", ("name", "content")),
        ("providers", ("name", "notes")),
        ("model_pricing", ("display_name",)),
    ):
        text_scan(table, cols)

    def suspicious(value):
        if not isinstance(value, str) or "?" not in value:
            return False
        cjk = any("\u4e00" <= ch <= "\u9fff" for ch in value)
        return cjk or "??" in value

    def scan_json_blob(table, col, rowid, raw):
        try:
            obj = json.loads(raw)
        except Exception:
            if suspicious(raw):
                hits.append((table, col, rowid, raw[:80]))
            return
        stack = [obj]
        while stack:
            item = stack.pop()
            if isinstance(item, dict):
                stack.extend(item.values())
            elif isinstance(item, list):
                stack.extend(item)
            elif suspicious(item):
                hits.append((table, col, rowid, item[:80]))

    for table, col in (
        ("providers", "settings_config"),
        ("settings", "value"),
    ):
        try:
            rows = cur.execute(
                f"SELECT rowid, CAST({col} AS TEXT) AS v FROM {table} WHERE CAST({col} AS TEXT) LIKE '%?%'"
            )
        except sqlite3.OperationalError:
            continue
        for row in rows:
            scan_json_blob(table, col, row["rowid"], row["v"])
    con.close()
    if hits:
        for h in hits:
            print("HIT:", h)
        raise SystemExit(f"[FAIL] {len(hits)} field(s) contain '?'")
    print("[OK] no mojibake '?' in CCS DB text fields")
    if getattr(args, "strict", False):
        cc_home, db_path = resolve_paths(args)
        issues = collect_structural_issues(cc_home, db_path)
        dsh_dir, _dsh_source = resolve_dsh_home(
            args, cc_home=cc_home, strict_settings=False
        )
        issues += collect_dsh_issues(dsh_dir)
        if issues:
            print(f"[STRICT] {len(issues)} finding(s):")
            errors, warnings = report_issues(issues)
            if errors:
                print(
                    f"[STRICT] {len(errors)} error(s); fix them or run 'repair' "
                    f"({len(warnings)} warning(s) tolerated)"
                )
                raise SystemExit(2)
            print(
                f"[STRICT] no blocking errors; {len(warnings)} warning(s) reported "
                "above (same list as 'doctor --audit')"
            )
        print("[OK] strict structural checks passed")


def cmd_doctor(args):
    cc_home, db_path = resolve_paths(args)
    skills_root, skills_source = resolve_skills_root(cc_home)
    settings_file = cc_home / "settings.json"
    codex_unified_history = None
    codex_migrate_existing = None
    codex_pause_official = None
    codex_quota_effective = None
    codex_quota_pending = None
    codex_mode = None
    print(f"cc_home:    {cc_home}")
    print(f"db:         {db_path}  exists={db_path.exists()}")
    print(f"skills_dir: {skills_root}  exists={skills_root.exists()}  source={skills_source}")
    print(f"settings:   {settings_file}  exists={settings_file.exists()}")

    if not db_path.exists():
        print("[warn] database not found; run doctor after installing CC Switch")
        return
    con = connect_readonly(db_path)
    cur = con.cursor()
    try:
        version = cur.execute("PRAGMA user_version").fetchone()[0]
    except Exception:
        version = None
    print(f"db schema user_version: {version}")
    journal = None
    try:
        journal = cur.execute("PRAGMA journal_mode").fetchone()[0]
    except Exception:
        journal = None
    sidecars = [p.name for p in db_sidecars(db_path) if p.exists()]
    print(
        f"db journal_mode: {journal}"
        + (f"  sidecars={', '.join(sidecars)}" if sidecars else "  sidecars=none")
    )
    tables = [r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
    print(f"tables ({len(tables)}): {', '.join(tables)}")
    print("providers per app:")
    provider_counts = {
        row["app_type"]: (row["n"], row["current_n"] or 0)
        for row in cur.execute(
        "SELECT app_type, COUNT(*) AS n, SUM(is_current) AS current_n "
        "FROM providers GROUP BY app_type ORDER BY app_type"
        )
    }
    for app in APP_TYPES:
        total, current = provider_counts.get(app, (0, 0))
        print(f"  {app}: total={total} current={current}")
    for app in sorted(set(provider_counts) - set(APP_TYPES)):
        total, current = provider_counts[app]
        print(f"  {app}: total={total} current={current} [unknown]")
    for table in ("mcp_servers", "skills"):
        cols = table_columns(con, table)
        availability = " ".join(
            (
                f"{app}=existence"
                if table == "skills" and app in ("pi", "omp")
                else f"{app}={'yes' if col in cols else 'no'}"
            )
            for app, col in FLAG_COLUMNS
        )
        print(f"{table} flag columns: {availability}")
    skill_cols = table_columns(con, "skills")
    if "repo_host" in skill_cols:
        host_counts = {}
        for row in cur.execute(
            "SELECT COALESCE(NULLIF(TRIM(repo_host), ''), 'github.com') AS host, "
            "COUNT(*) AS n FROM skills GROUP BY host ORDER BY n DESC, host"
        ):
            host_counts[row["host"]] = row["n"]
        detail = " ".join(f"{host}={n}" for host, n in host_counts.items()) or "(no skills)"
        print(f"skills repo_host: {detail}  (NULL reads as github.com)")
    else:
        print("skills repo_host: column absent (pre-4.0.34 schema)")
    repo_cols = table_columns(con, "skill_repos")
    if "host" in repo_cols:
        repo_counts = {}
        for row in cur.execute(
            "SELECT COALESCE(NULLIF(TRIM(host), ''), 'github.com') AS host, "
            "COUNT(*) AS n FROM skill_repos GROUP BY host ORDER BY n DESC, host"
        ):
            repo_counts[row["host"]] = row["n"]
        detail = " ".join(f"{host}={n}" for host, n in repo_counts.items()) or "(no repos)"
        print(f"skill_repos host: {detail}")
    else:
        print("skill_repos host: column absent (pre-4.0.34 schema)")
    con.close()

    settings_obj = None
    if settings_file.exists():
        try:
            with open(settings_file, "r", encoding="utf-8-sig") as f:
                settings_obj = json.load(f)
            if not isinstance(settings_obj, dict):
                raise ValueError("top-level JSON value is not an object")
        except Exception as exc:
            settings_obj = None
            print(
                f"[warn] settings.json is not valid JSON ({type(exc).__name__}: {exc}); "
                "CC Switch 4.0.15 repairs incomplete files on startup and keeps a "
                "settings.json.broken-<time>.bak copy. Provider-ID resolution falls back to "
                "providers.is_current until then."
            )
        else:
            settings_ids = settings_provider_ids_from_obj(settings_obj)
            print("settings currentProvider*:", {k: v for k, v in settings_ids.items() if v})
            if settings_obj.get("preserveCodexOfficialAuthOnSwitch") is not True:
                print(
                    "[warn] preserveCodexOfficialAuthOnSwitch is not true: a direct switch to a "
                    "third-party Codex provider may delete ~/.codex/auth.json. Some Codex desktop "
                    "builds then fall back to the login screen; enable this guard if that build "
                    "requires auth.json."
                )
            codex_unified_history = bool(
                settings_obj.get("unifyCodexSessionHistory", False)
            )
            codex_migrate_existing = bool(
                settings_obj.get("unifyCodexMigrateExisting", False)
            )
            codex_pause_official = bool(
                settings_obj.get("codexProxyWithoutOfficialLogin", False)
            )
            quota = settings_obj.get("codexQuotaProtection")
            quota = quota if isinstance(quota, dict) else {}
            migrations = settings_obj.get("localMigrations")
            migrations = migrations if isinstance(migrations, dict) else {}
            quota_migrated = (
                migrations.get("codexQuotaProtectionDefaultOnV1") is not None
            )
            raw_quota_enabled = quota.get("enabled") is True
            codex_quota_effective = raw_quota_enabled if quota_migrated else True
            codex_quota_pending = not quota_migrated
            five_hour = quota.get("fiveHourThreshold", 95)
            weekly = quota.get("weeklyThreshold", 98)
            history_state = (
                "unified"
                if codex_unified_history
                else "split"
            )
            print(
                "codex session/auth: "
                f"history={history_state} "
                f"migrate_existing={str(codex_migrate_existing).lower()} "
                f"pause_official={str(codex_pause_official).lower()} "
                f"quota_protection={'on' if codex_quota_effective else 'off'}"
                f"{' (pending default-on)' if codex_quota_pending else ''} "
                f"thresholds={five_hour}/{weekly}"
            )

    dsh_dir, dsh_source = resolve_dsh_home(
        args, cc_home=cc_home, strict_settings=False
    )
    print(f"dsh_home:   {dsh_dir}  source={dsh_source}")

    copilot_dir, copilot_source = copilot_home(cc_home)
    copilot_providers, copilot_providers_source = copilot_providers_path(copilot_dir)
    print(
        f"copilot_home: {copilot_dir}  source={copilot_source}  "
        f"providers={copilot_providers}  source={copilot_providers_source}  "
        f"exists={copilot_providers.exists()}"
    )
    wb_edition, wb_edition_source = workbuddy_edition(cc_home)
    wb_dir, wb_source = workbuddy_home(cc_home, edition=wb_edition)
    wb_prompt_dir, wb_prompt_state = workbuddy_prompt_dir(wb_dir)
    print(
        f"workbuddy_home: {wb_dir}  edition={wb_edition}  "
        f"source={wb_edition_source}  dir_source={wb_source}  "
        f"models_exists={(wb_dir / 'models.json').exists()}  "
        f"prompt_dir={wb_prompt_dir}  account={wb_prompt_state}"
    )

    q_edition, q_source = qoder_edition(cc_home)
    q_dir, q_dir_source = qoder_home(q_edition, cc_home)
    print(
        f"qoder_home: {q_dir}  edition={q_edition}  source={q_source}  "
        f"dir_source={q_dir_source}  settings_exists={(q_dir / 'settings.json').exists()}"
    )

    agy_skills, agy_skills_source = agy_skills_dir(cc_home)
    if agy_skills.is_dir():
        agy_entries, agy_links = agy_skills_snapshot(agy_skills)
        print(
            f"agy_skills: {agy_skills}  exists=True  entries={agy_entries}  "
            f"links={len(agy_links)}  source={agy_skills_source}"
        )
        if agy_links:
            preview = ", ".join(f"{name} -> {target}" for name, target in agy_links[:5])
            more = f" (+{len(agy_links) - 5} more)" if len(agy_links) > 5 else ""
            print(
                "[warn] agy skills directory holds link entries: "
                f"{preview}{more}. agy 1.5.29+ resolves a link and refuses one that "
                "points outside that directory (Matches hardcoded system protection "
                "boundary rule); on Windows an NTFS reparse point is skipped, so the "
                "skill lists but cannot be opened. CC Switch 4.0.58+ always copies "
                "Antigravity skills and turns links it created back into real "
                "directories at startup: start CC Switch once, or replace each link "
                "with a folder copy."
            )

    overrides = []
    for app_type, field in DIRECTORY_FIELDS.items():
        edition = None
        if app_type == "qoder":
            edition = q_edition
        elif app_type == "workbuddy":
            edition = wb_edition
        resolved, source = config_dir_override(app_type, cc_home, edition=edition)
        if resolved:
            overrides.append(f"{app_type}={resolved} ({source})")
    if overrides:
        print("config dir overrides: " + "  ".join(overrides))
    else:
        print("config dir overrides: none (each app uses its own default/env var)")

    if common_config_removed(db_path):
        print(
            "common-config: removed in CC Switch 4.0 (schema v20) — "
            "shared settings live in the client config file"
        )
    state_file = device_state_path()
    if state_file.exists():
        try:
            state = json.loads(state_file.read_text(encoding="utf-8-sig"))
            if not isinstance(state, dict):
                raise ValueError("top-level JSON value is not an object")
            if not isinstance(state.get("apps") or {}, dict):
                raise ValueError("'apps' is not a JSON object")
        except Exception as exc:
            state = {}
            print(
                f"[warn] live-state.json is not valid JSON ({type(exc).__name__}: {exc}); "
                "current direct/route/stack modes are unavailable."
            )
        modes = []
        for app, st in sorted((state.get("apps") or {}).items()):
            if not isinstance(st, dict):
                continue
            stack = st.get("stack") or {}
            if not isinstance(stack, dict):
                stack = {}
            raw_mode = st.get("mode")
            # live-state.json stores the internal enum value "proxy"; CCS's own
            # AppModeView exposes the same state to users as "route".
            if raw_mode in (None, "direct"):
                mode = "direct"
            elif raw_mode in ("proxy", "route"):
                mode = "stack" if stack.get("enabled") else "route"
            elif raw_mode == "stack":
                mode = "stack"
            else:
                mode = str(raw_mode)
            if app == "codex":
                codex_mode = mode
            modes.append(f"{app}={mode}")
        if modes:
            print("modes (live-state.json):", " ".join(modes))

    if settings_obj is not None and codex_mode:
        if codex_mode == "direct" and not codex_unified_history:
            print(
                "[warn] Codex direct mode with unified session history off: "
                "Codex 0.167+ keeps official and third-party sessions in separate "
                "provider buckets; sessions from the inactive group are read-only. "
                "Use route/stack mode or enable unifyCodexSessionHistory if sessions "
                "must resume across providers."
            )
        if codex_pause_official and codex_mode not in ("route", "stack"):
            print(
                "[warn] codexProxyWithoutOfficialLogin is enabled but Codex is not "
                "in route/stack mode; the switch has no effect in direct mode."
            )

    issues = collect_structural_issues(cc_home, db_path)
    dsh_dir_for_audit, _dsh_audit_source = resolve_dsh_home(
        args, cc_home=cc_home, strict_settings=False
    )
    dsh_issues = collect_dsh_issues(dsh_dir_for_audit)
    issues += dsh_issues
    if issues:
        _errors, _warnings = split_issues(issues)
        print(
            f"structural issues: {len(issues)} "
            f"({len(_errors)} error(s), {len(_warnings)} warning(s)) "
            "(run 'doctor --audit' or 'check --strict' for details)"
        )
    else:
        print("structural issues: 0")

    if getattr(args, "audit", False):
        print("== audit ==")
        if issues:
            report_issues(issues)
        else:
            print("  no structural issues")
        unreadable = collect_unreadable_entries(db_path)
        if unreadable:
            print(f"  unreadable entries: {len(unreadable)} (CC Switch 4.0.37+ keeps "
                  "them; they cannot be edited or enabled here)")
            for table, label, row_id, reason in unreadable[:40]:
                print(f"    {table}[{label}] id={row_id}: {reason}")
        else:
            print("  unreadable entries: 0")
        con = connect_readonly(db_path)
        # Compare definitions, not just names. Two sides can list the same
        # server and still disagree about command/args/url or the enabled flag,
        # which is exactly the mismatch that produces "it is in the panel but
        # Codex cannot start it".
        # Keyed by the row id: CCS writes the panel id as the TOML section name
        # ([mcp_servers.context7]); the row's `name` is only a display label
        # ("@upstash/context7-mcp") and never appears in the card or the file.
        panel = {}
        try:
            for r in con.execute(
                "SELECT id, name, server_config FROM mcp_servers WHERE enabled_codex=1"
            ):
                definition = _mcp_definition(r["server_config"])
                if definition is not None:
                    panel[r["id"]] = definition
        except sqlite3.OperationalError:
            panel = {}
        live = {}
        cfg_path = codex_config_path()
        live_available = cfg_path.exists()
        if live_available:
            live = _codex_mcp_definitions(read_text(cfg_path))
        for r in con.execute(
            "SELECT id, name, settings_config FROM providers WHERE app_type='codex'"
        ):
            try:
                obj = json.loads(r["settings_config"] or "{}")
            except Exception:
                # Unreadable row (CCS 4.0.37+): reported above, nothing to compare.
                print(f"  provider[{r['name']}] mcp: skipped (unreadable settings_config)")
                continue
            if not isinstance(obj, dict):
                print(
                    f"  provider[{r['name']}] mcp: skipped (settings_config is "
                    f"{type(obj).__name__}, not an object)"
                )
                continue
            cfg = obj.get("config", "")
            if not isinstance(cfg, str):
                cfg = ""
            prov = _codex_mcp_definitions(cfg)
            diffs = _mcp_definition_diffs(prov, panel, set(live), live_available)
            if diffs:
                print(f"  provider[{r['name']}] mcp mismatch:")
                for line in diffs:
                    print(f"    {line}")
            else:
                if live_available:
                    print(
                        f"  provider[{r['name']}] mcp: consistent "
                        f"({len(prov)} server(s), card and panel agree; "
                        f"{len(set(prov) & set(live))} present in the live config)"
                    )
                else:
                    print(
                        f"  provider[{r['name']}] mcp: consistent "
                        f"({len(prov)} server(s), card and panel agree; "
                        "no live Codex config to compare)"
                    )
        con.close()

    if getattr(args, "compare_backup", None):
        print(f"== compare backup {args.compare_backup} ==")
        _compare_db(db_path, Path(args.compare_backup))


# ================= structural safety =================

LIVE_ONLY_HEADERS = (
    "[projects", "[plugins", "[marketplaces", "[desktop", "[features",
    "[memories", "[windows", "[shell_environment_policy",
    "[sandbox_workspace_write", "[hooks.state",
)

TOP_LEVEL_ONLY_KEYS = (
    "model", "model_provider", "model_catalog_json", "model_reasoning_effort",
    "disable_response_storage", "sandbox_mode", "personality",
    "windows_wsl_setup_acknowledged", "web_search", "model_reasoning_summary",
    "notify", "model_instructions_file",
)

CODEX_OBSOLETE_TOP_LEVEL_KEYS = {
    "disable_response_storage": (
        "Codex 0.167 removed this setting; keeping it triggers an "
        "'unrecognized configuration setting' warning on every session"
    ),
}

# Built-in providers that authenticate from the environment (Bedrock/GCP ADC)
# or run locally (Ollama/LM Studio). A card pointed at one of these is not an
# "empty third-party card" just because it carries no bearer token — Codex never
# reads a token for them. `openai` is deliberately absent: it needs the official
# login, so a keyless card there is still a real problem.
CODEX_KEYLESS_BUILTIN_IDS = {
    "amazon-bedrock",
    "amazon-bedrock-runtime",
    "gcp",
    "ollama",
    "lmstudio",
}

CODEX_LEGACY_RESERVED_IDS = {"openai", "ollama", "lmstudio"}
CODEX_RESERVED_BEDROCK_ID = "amazon-bedrock-runtime"
# Codex 0.148/0.149 built-in provider ids (upstream
# `CODEX_RESERVED_MODEL_PROVIDER_IDS`, case-sensitive). A `model_provider`
# selector outside this set must have its own `[model_providers.<id>]` table,
# otherwise the key has no provider-scoped slot: Codex 0.149 ignores top-level
# tokens and falls back to the built-in openai route / auth.json.
#
# Codex 0.177.3 declares exactly these six; `gcp` is newer than 0.149 and
# 0.148 also lacks `amazon-bedrock-runtime`. CC Switch 4.0.53 treats gcp like
# bedrock ("Codex 内置供应商"), so leaving it out of this set made a legitimate
# `model_provider = "gcp"` card report a missing-table error that does not exist.
CODEX_RESERVED_BUILTIN_IDS = {
    "amazon-bedrock",
    "amazon-bedrock-runtime",
    "gcp",
    "openai",
    "ollama",
    "lmstudio",
}
# CC Switch 3.20.2 forces requires_openai_auth=false on providers whose token is
# injected per request by the local proxy (xAI OAuth, GitHub Copilot). Codex
# OAuth is deliberately excluded: the official login IS its credential.
CODEX_PROXY_MANAGED_OAUTH_TYPES = {"xai_oauth", "github_copilot"}

# Codex owns these MCP entries itself: they point at Codex's bundled or
# version-pinned runtime paths and Codex rewrites them on upgrade or when the
# feature is toggled (upstream `CODEX_UNMANAGED_MCP_SERVERS`, CC Switch 4.0.53).
# CC Switch deliberately keeps whatever the live config says instead of
# restoring them from the database snapshot, so a stale card copy must never be
# reported as drift and the helper must never re-create one.
CODEX_UNMANAGED_MCP_SERVERS = ("node_repl", "computer-use")

MARKER_TAGS = ("instructions", "hooks", "mcp")


def codex_config_path() -> Path:
    """`~/.codex/config.toml`, following the CCS directory override first.

    CC Switch 4.0.49+ `codexConfigDir` beats `CODEX_HOME`; ignoring it would make
    every audit and repair read a stale file while CCS writes the new place.
    """
    override, _source = config_dir_override("codex")
    if override:
        return override / "config.toml"
    env = os.environ.get("CODEX_HOME")
    if env:
        return Path(env).expanduser() / "config.toml"
    return Path.home() / ".codex" / "config.toml"


def _is_local_router_url(raw):
    """True for an HTTP(S) URL that can identify CC Switch's local router."""
    if not isinstance(raw, str):
        return False
    parsed = urlparse(raw)
    host = (parsed.hostname or "").strip().lower()
    if parsed.scheme not in ("http", "https") or not host:
        return False
    if host in ("localhost", "host.docker.internal", "gateway.docker.internal"):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def codex_obsolete_key_issues(text):
    """Report top-level Codex settings that current Codex versions reject."""
    issues = []
    for header, path, i, body in parse_sections(text):
        if path is not None:
            continue
        for offset, line in enumerate(body):
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                continue
            key = stripped.partition("=")[0].strip()
            reason = CODEX_OBSOLETE_TOP_LEVEL_KEYS.get(key)
            if reason:
                issues.append(
                    f"{key} (line {i + 1 + offset}) is obsolete: {reason}; "
                    "run 'repair --mode codex-0167'"
                )
    return issues


CATALOG_FILENAME = "cc-switch-model-catalog.json"
WSL_DESKTOP_KEY = "runCodexInWindowsSubsystemForLinux"


def codex_desktop_runs_codex_in_wsl(text):
    r"""True when the Codex desktop app runs Codex inside WSL (CCS 4.0.29, #9375).

    In that mode the Windows `config.toml` is read by a Linux Codex binary, where a
    `C:\...` catalog path resolves relative to the config directory and the desktop app
    fails at startup with `os error 2`. CC Switch therefore writes the bare filename.
    """
    if os.name != "nt":
        return False
    try:
        data = tomllib.loads(text)
    except Exception:
        return False
    desktop = data.get("desktop")
    if not isinstance(desktop, dict):
        return False
    return desktop.get(WSL_DESKTOP_KEY) is True


def codex_catalog_pointer_value(path, text=None):
    """Return the CCS-owned catalog pointer form used by CC Switch 4.0.27+.

    4.0.29 added the WSL branch: when `[desktop] runCodexInWindowsSubsystemForLinux`
    is true the pointer stays a bare filename, otherwise a native config dir gets an
    absolute path and WSL/UNC config dirs keep the filename.
    """
    config_path = Path(path)
    catalog_path = config_path.parent / CATALOG_FILENAME
    rendered = str(catalog_path)
    is_unc = rendered.startswith(r"\\") or rendered.startswith("//")
    if is_unc or not catalog_path.is_absolute():
        return CATALOG_FILENAME
    if text is not None and codex_desktop_runs_codex_in_wsl(text):
        return CATALOG_FILENAME
    return rendered


def codex_catalog_pointer_issues(text, path):
    try:
        data = tomllib.loads(text)
    except Exception:
        return []
    actual = data.get("model_catalog_json")
    if not isinstance(actual, str):
        return []
    if Path(actual).name != CATALOG_FILENAME:
        return []
    expected = codex_catalog_pointer_value(path, text)
    if expected == CATALOG_FILENAME:
        if not Path(actual).is_absolute():
            return []
        return [
            "model_catalog_json is an absolute path, but Codex desktop runs Codex in WSL "
            f"(desktop.{WSL_DESKTOP_KEY} = true): Windows paths break startup there "
            f"(upstream #9375). Expected the bare filename {CATALOG_FILENAME!r}; "
            "run 'repair --mode codex-catalog-path'"
        ]
    if Path(actual).is_absolute():
        return []
    return [
        "model_catalog_json is a bare filename; Codex 4.0.27+ custom-permission "
        f"parsing needs an absolute native path (expected {expected!r})"
    ]


def repair_codex_catalog_pointer(text, path):
    try:
        data = tomllib.loads(text)
    except Exception:
        return text, []
    actual = data.get("model_catalog_json")
    if not isinstance(actual, str) or Path(actual).name != CATALOG_FILENAME:
        return text, []
    expected = codex_catalog_pointer_value(path, text)
    if expected == CATALOG_FILENAME:
        if not Path(actual).is_absolute():
            return text, []
    elif Path(actual).is_absolute():
        return text, []
    sections = parse_sections(text)
    preamble = next((section for section in sections if section[0] is None), None)
    if preamble is None:
        return text, []
    body, changed = _set_top_level_key(
        preamble[3], "model_catalog_json", json.dumps(expected, ensure_ascii=False)
    )
    if not changed:
        return text, []
    preamble[3] = body
    repaired = _join_sections(sections)
    tomllib.loads(repaired)
    return repaired, [f"model_catalog_json -> {expected}"]


def _split_header(header):
    s = header.strip()
    if s.startswith("[") and s.endswith("]"):
        s = s[1:-1].strip()
    parts = []
    buf = ""
    quote = None
    escaped = False
    for ch in s:
        if quote:
            buf += ch
            if quote == '"' and ch == "\\" and not escaped:
                escaped = True
                continue
            if ch == quote and not escaped:
                quote = None
            escaped = False
        elif ch in ("'", '"'):
            quote = ch
            buf += ch
        elif ch == ".":
            parts.append(_decode_toml_key_part(buf))
            buf = ""
        else:
            buf += ch
    if buf:
        parts.append(_decode_toml_key_part(buf))
    return tuple(parts)


def _decode_toml_key_part(part):
    """Decode one quoted TOML table-key part while keeping the raw header.

    CC Switch 4.0.13 recognizes headers such as
    `[model_providers."custom"]`. Structural checks compare decoded key names,
    so quoted and bare forms behave the same; edits still use the original
    header text stored by parse_sections.
    """
    value = part.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        try:
            decoded = tomllib.loads(f"key = {value}")["key"]
            if isinstance(decoded, str):
                return decoded
        except Exception:
            pass
    return value


def parse_sections(text):
    lines = text.splitlines()
    sections = []
    cur = None
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]") and not stripped.startswith("[["):
            if cur is not None:
                sections.append(cur)
            cur = [stripped, _split_header(stripped), i, []]
        else:
            if cur is None:
                if sections and sections[-1][0] is None:
                    sections[-1][3].append(line)
                else:
                    sections.append([None, None, i, [line]])
            else:
                cur[3].append(line)
    if cur is not None:
        sections.append(cur)
    return sections


def marker_issues(text):
    openers = len(re.findall(
        r"#\s*>>>\s*codex-deepseek-routing-suite\s+(?:instructions|hooks|mcp)\s*:\s*begin\s*>>>",
        text, re.I,
    ))
    closers = len(re.findall(
        r"#\s*>>>\s*codex-deepseek-routing-suite\s+(?:instructions|hooks|mcp)\s*:\s*end\s*<<<",
        text, re.I,
    ))
    if openers != closers:
        return [f"routing-suite begin/end markers unbalanced: begin={openers} end={closers}"]
    return []


def _body_map(body):
    m = {}
    for line in body:
        s = line.strip()
        if s and not s.startswith("#") and "=" in s:
            k, _, v = s.partition("=")
            m[k.strip()] = v.strip()
    return m


def _parsed_toml(text):
    """Parse TOML into a dict; {} when the text is not valid TOML."""
    try:
        data = tomllib.loads(text)
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def _rewrite_key_value(body, key, value):
    """Rewrite `key = ...` lines inside a section body; returns (body, changed)."""
    out = []
    changed = False
    for line in body:
        s = line.strip()
        if s and not s.startswith("#") and "=" in s and s.partition("=")[0].strip() == key:
            out.append(f"{key} = {value}")
            changed = True
        else:
            out.append(line)
    return out, changed


def mcp_semantic_issues(text):
    issues = []
    for header, path, _, body in parse_sections(text):
        if path and len(path) >= 2 and path[0] == "mcp_servers":
            m = _body_map(body)
            if m.get("type") == '"stdio"' and m.get("command") == '""':
                issues.append(f"{header}: stdio MCP with empty command")
            if m.get("type") == '"stdio"' and "command" not in m:
                issues.append(f"{header}: stdio MCP missing command")
            if "url" in m and m.get("command") == '""':
                issues.append(f"{header}: url-only remote MCP written with empty stdio command")
    return issues


CODEX_INVALID_MCP_KEYS = {"type", "timeout", "autoApprove"}
# Pre-4.0.60 CCS copied this client field into Codex MCP entries; Codex does
# not know it. 4.0.60+ converts a positive number to native `tool_timeout_sec`.
CODEX_TIMEOUT_MS_KEY = "toolCallTimeoutMs"


def _codex_timeout_ms_to_seconds(value_text):
    """Convert a legacy `toolCallTimeoutMs` value to float seconds.

    Mirrors CC Switch 4.0.60's Codex MCP writer: only a positive number is
    converted (milliseconds / 1000.0, keeping sub-second precision); zero,
    negative and non-numeric values yield None, so the key is simply dropped.
    """
    try:
        value = tomllib.loads(f"v = {value_text}")["v"]
    except Exception:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not value > 0:
        return None
    return value / 1000.0


def codex_mcp_type_issues(text):
    """Report keys that Codex rejects inside `[mcp_servers.*]`.

    `type` comes from the pre-4.0 writer; CCS 4.0.21 also stopped copying the
    client-specific `timeout` and `autoApprove` fields into Codex MCP entries.
    `toolCallTimeoutMs` was dropped in 4.0.60, which now writes a positive
    value as native `tool_timeout_sec` (seconds) instead.
    """
    issues = []
    for header, path, i, body in parse_sections(text):
        if not path or path[0] != "mcp_servers" or len(path) != 2:
            continue
        for offset, line in enumerate(body):
            s = line.strip()
            key = s.partition("=")[0].strip() if s and not s.startswith("#") and "=" in s else ""
            if key in CODEX_INVALID_MCP_KEYS:
                issues.append(
                    f"{header} (line {i + 1 + offset}): `{key}` is rejected by Codex "
                    "(CCS 4.0.21 no longer writes the client-only MCP fields) — re-sync the "
                    "entry (MCP panel off/on) or run "
                    "'repair --mode mcp-type'"
                )
            elif key == CODEX_TIMEOUT_MS_KEY:
                issues.append(
                    f"{header} (line {i + 1 + offset}): `{key}` is rejected by Codex "
                    "(CCS 4.0.60+ writes native `tool_timeout_sec` in seconds instead) — "
                    "re-sync the entry (MCP panel off/on) or run "
                    "'repair --mode mcp-type'"
                )
    return issues


def top_level_key_issues(text):
    issues = []
    for header, path, i, body in parse_sections(text):
        if path is None:
            continue
        for offset, line in enumerate(body):
            s = line.strip()
            if not s or s.startswith("#") or "=" not in s:
                continue
            key = s.partition("=")[0].strip()
            if key in TOP_LEVEL_ONLY_KEYS:
                issues.append(
                    f"{key} (line {i + 1 + offset}) misplaced inside {header}: "
                    "top-level key must stay in the preamble before any [table]"
                )
    return issues


def codex_provider_global_key_issues(text):
    """Report client-global Codex keys that do not belong in provider cards."""
    issues = []
    for header, path, i, body in parse_sections(text):
        for offset, line in enumerate(body):
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                continue
            key = stripped.partition("=")[0].strip()
            if path == ("agents",) and key == "max_threads":
                issues.append(
                    f"[agents].max_threads (line {i + 1 + offset}) is a Codex-global "
                    "setting (CCS 4.0.25+), not a provider-card field; remove it from the "
                    "provider and set it in the Codex live config / CCS provider form"
                )
            elif path is None and key in (
                "agents.max_threads",
                '"agents".max_threads',
                'agents."max_threads"',
            ):
                issues.append(
                    f"{key} (line {i + 1 + offset}) is a Codex-global setting "
                    "(CCS 4.0.25+), not a provider-card field"
                )
    return issues


def _active_provider_id(top):
    """`model_provider` selector as a plain id, or None when unset."""
    raw = top.get("model_provider")
    if raw is None:
        return None
    pid = raw.strip().strip('"').strip("'")
    return pid or None


def _parsed_model_providers(text):
    """Return {id: table-dict} for the `model_providers` table.

    Uses the TOML parser so inline declarations
    (`model_providers = { id = { ... } }`) are seen too; returns {} when the
    text is not valid TOML (the line-based section view still covers the
    structural checks).
    """
    try:
        data = tomllib.loads(text)
    except Exception:
        return {}
    providers = data.get("model_providers")
    return providers if isinstance(providers, dict) else {}


def _table_has_own_key(entry):
    return any(k in entry for k in ("experimental_bearer_token", "api_key", "apiKey"))


def _table_flag_true(entry):
    value = entry.get("requires_openai_auth")
    if value is True:
        return True
    return isinstance(value, str) and value.strip().strip('"').lower() == "true"


def _table_shape_issues(header, pid, entry, proxy_oauth, provider_type):
    """Per-provider-table rules shared by section tables and inline tables."""
    issues = []
    if pid in CODEX_LEGACY_RESERVED_IDS:
        issues.append(
            f"{header}: legacy reserved provider id '{pid}' must be renamed (Codex 0.149 rejects)"
        )
    if "name" not in entry and pid != CODEX_RESERVED_BEDROCK_ID:
        issues.append(f"{header}: missing 'name' (Codex 0.149 rejects whole config)")
    if _table_flag_true(entry) and not _table_has_own_key(entry):
        if proxy_oauth:
            issues.append(
                f"{header}: requires_openai_auth=true on a proxy-managed OAuth card "
                f"(provider_type={provider_type}); the local proxy injects the token, so this must "
                "be false — run 'repair --target provider --mode codex-0149 --apply'"
            )
        else:
            issues.append(
                f"{header}: requires_openai_auth=true but no own credentials (switch will be refused)"
            )
    return issues


def codex_provider_token_from_config(config_text):
    """The bearer token Codex actually reads for this config, mirroring CCS:
    a custom `model_provider` table when a selector is set, otherwise the
    top-level `experimental_bearer_token` (built-in provider path)."""
    data = _parsed_toml(config_text)
    if not data:
        return None
    selector = data.get("model_provider")
    selector = selector.strip() if isinstance(selector, str) else None
    providers = data.get("model_providers")
    if selector and selector not in CODEX_RESERVED_BUILTIN_IDS and isinstance(providers, dict):
        entry = providers.get(selector)
        if isinstance(entry, dict):
            token = (
                entry.get("experimental_bearer_token")
                or entry.get("api_key")
                or entry.get("apiKey")
            )
            if isinstance(token, str) and token.strip():
                return token.strip()
    token = data.get("experimental_bearer_token")
    if isinstance(token, str) and token.strip():
        return token.strip()
    return None


def codex_key_issues(settings_obj, category, provider_type):
    """Detect the recoverable CC Switch #7434 shape: the stored
    `auth.OPENAI_API_KEY` was overwritten with an empty value while the
    provider text still carries the bearer token. Official cards and
    proxy-managed OAuth cards are keyless by design and are skipped."""
    if category == "official":
        return []
    if (provider_type or "").strip().lower() in CODEX_PROXY_MANAGED_OAUTH_TYPES:
        return []
    if not isinstance(settings_obj, dict):
        return []
    cfg = settings_obj.get("config")
    if not isinstance(cfg, str) or not cfg.strip():
        return []
    if not codex_provider_token_from_config(cfg):
        return []
    auth = settings_obj.get("auth")
    key = auth.get("OPENAI_API_KEY") if isinstance(auth, dict) else None
    if isinstance(key, str) and key.strip():
        return []
    return [
        "auth.OPENAI_API_KEY is empty while the provider text still carries "
        "`experimental_bearer_token` (CC Switch #7434 wipe) — run "
        "'repair --target provider --mode codex-key --apply' to restore it"
    ]


def codex_0149_issues(text, is_official=False, provider_type=None):
    """Detect Codex CLI 0.149-rejected or mis-routed shapes in a provider config.

    Official-category providers legitimately have no [model_providers.*] table
    and may carry requires_openai_auth=true without own credentials, so they
    are skipped entirely.

    Proxy-managed OAuth providers (xai_oauth / github_copilot) are keyless by
    design, so a `requires_openai_auth = true` on them is reported as the wrong
    flag value instead of "no own credentials" (CCS 3.20.2 forces it to false).

    Routing rules mirror CC Switch 3.20.3 / Codex 0.149:
    - a top-level `openai_base_url` only reroutes the built-in `openai`
      provider (selector absent or exactly "openai"); the top-level token is
      ignored by 0.149, so the pair must move into a provider table;
    - a custom selector whose `[model_providers.<id>]` table is missing has no
      provider-scoped slot for the key either, so the route silently falls
      back to the built-in openai/auth.json path.
    """
    if is_official:
        return []
    proxy_oauth = (provider_type or "").strip().lower() in CODEX_PROXY_MANAGED_OAUTH_TYPES
    issues = []
    sections = parse_sections(text)
    top = {}
    for header, path, i, body in sections:
        if path is None:
            top = _body_map(body)

    selector = _active_provider_id(top)
    parsed_top = _parsed_toml(text)
    provider_tables = [
        (header, path, body)
        for header, path, _, body in sections
        if path and path[0] == "model_providers" and len(path) >= 2
    ]
    section_ids = {path[1] for _, path, _ in provider_tables}
    parsed_tables = _parsed_model_providers(text)
    provider_ids = section_ids | set(parsed_tables)

    if "openai_base_url" in top and (selector is None or selector == "openai"):
        if "experimental_bearer_token" in top:
            issues.append(
                "top-level openai_base_url legacy reroute must be migrated to a "
                "routable provider table (model_provider + wire_api=responses + "
                "base_url + experimental_bearer_token): Codex 0.149 ignores the "
                "top-level token — run 'repair --target provider --mode codex-0149 --apply'"
            )
        elif _is_local_router_url(parsed_top.get("openai_base_url")):
            # CC Switch 4.0.28 may intentionally keep third-party routing on
            # the built-in openai provider so the session stays in the ChatGPT
            # provider bucket. The local router replaces the credential.
            pass
        else:
            issues.append(
                "top-level openai_base_url legacy reroute has no own key; not "
                "auto-migrated (add a [model_providers.*] table with a key)"
            )

    if (
        selector is not None
        and selector not in CODEX_RESERVED_BUILTIN_IDS
        and selector not in provider_ids
    ):
        issues.append(
            f'model_provider = "{selector}" but [model_providers.{selector}] table is '
            "missing: Codex 0.149 has no provider-scoped slot for the key (top-level "
            "tokens are ignored and the route falls back to the built-in "
            "openai/auth.json) — add the table (base_url + experimental_bearer_token) "
            "or fix the selector"
        )

    if not provider_ids:
        has_key = _table_has_own_key(top) or "OPENAI_API_KEY" in top
        if (
            not has_key
            and selector not in CODEX_KEYLESS_BUILTIN_IDS
            and (selector is None or selector in CODEX_RESERVED_BUILTIN_IDS)
        ):
            issues.append(
                "empty third-party card: no [model_providers.*] table and no own key "
                "(Codex 0.149 switch will refuse)"
            )

    for header, path, body in provider_tables:
        issues += _table_shape_issues(header, path[1], _body_map(body), proxy_oauth, provider_type)
    for pid, entry in parsed_tables.items():
        if pid in section_ids or not isinstance(entry, dict):
            continue
        issues += _table_shape_issues(
            f"[model_providers.{pid}] (inline)", pid, entry, proxy_oauth, provider_type
        )
    return issues


def header_order_issues(text):
    issues = []
    sections = parse_sections(text)
    seen = {}
    for header, path, i, _ in sections:
        if path is None:
            continue
        if path in seen:
            issues.append(f"duplicate table header {header} (line {i + 1})")
        seen.setdefault(path, i)
    for header, path, i, _ in sections:
        if path is None:
            continue
        for anc in [path[:k] for k in range(1, len(path))]:
            for h2, p2, j, _ in sections:
                if p2 == anc and j > i:
                    issues.append(
                        f"{header} (line {i + 1}): parent [{' . '.join(anc)}] appears after child (line {j + 1})"
                    )
    for header, path, i, body in sections:
        if path is None:
            continue
        # Empty container parents ([mcp_servers], [plugins], ...) may legally have
        # children spread across the file in CC Switch's layout; only flag
        # interleaving when the parent table carries actual key/value content.
        if not _body_map(body):
            continue
        for hc, pc, k, _ in sections:
            if pc and len(pc) == len(path) + 1 and pc[:-1] == path and k > i:
                for hb, pb, j, _ in sections:
                    if i < j < k and not (pb and pb[:len(path)] == path):
                        issues.append(f"{hb} (line {j + 1}) interleaved between {header} and {hc}")
    return issues


def live_only_issues(text):
    issues = []
    for header, path, i, _ in parse_sections(text):
        if header and header.startswith(LIVE_ONLY_HEADERS):
            issues.append(f"{header} (line {i + 1}): live-only section in provider config")
    return issues


def find_header_issues(text, is_provider_config=False, is_official=False, provider_type=None):
    issues = []
    issues += marker_issues(text)
    issues += mcp_semantic_issues(text)
    issues += top_level_key_issues(text)
    issues += header_order_issues(text)
    if is_provider_config:
        issues += codex_obsolete_key_issues(text)
        issues += live_only_issues(text)
        issues += codex_provider_global_key_issues(text)
        issues += codex_0149_issues(text, is_official=is_official, provider_type=provider_type)
    return issues


def _join_sections(sections):
    out = []
    for idx, (header, path, _, body) in enumerate(sections):
        if idx > 0:
            out.append("")
        if header is not None:
            out.append(header)
        out.extend(body)
    return "\n".join(out).rstrip("\n") + "\n"


def repair_header_order(text):
    """Minimal header-order repair: only move sections that actually violate
    parent/child ordering. Legal layouts (e.g. CC Switch's empty container
    headers like [mcp_servers] with children spread across the file) stay
    untouched."""
    moved = []
    original = text
    text = text.rstrip("\n") + "\n"
    while True:
        sections = parse_sections(text)
        action = None
        # 1) unrelated section interleaved between a non-empty parent and its child
        for idx_p, (header, path, i, body) in enumerate(sections):
            if path is None or not _body_map(body):
                continue
            for idx_c, (hc, pc, k, _) in enumerate(sections):
                if pc and len(pc) == len(path) + 1 and pc[:-1] == path and idx_c > idx_p:
                    for idx_b, (hb, pb, j, _) in enumerate(sections):
                        if idx_p < idx_b < idx_c and not (pb and pb[:len(path)] == path):
                            action = ("after", sections[idx_b], sections[idx_c])
                            break
                    if action:
                        break
            if action:
                break
        # 2) parent table appearing after its child
        if not action:
            for idx_c, (header, path, i, _) in enumerate(sections):
                if path is None:
                    continue
                for anc in [path[:n] for n in range(1, len(path))]:
                    for idx_p, (h2, p2, j, _) in enumerate(sections):
                        if p2 == anc and idx_p > idx_c:
                            action = ("before", sections[idx_p], sections[idx_c])
                            break
                    if action:
                        break
                if action:
                    break
        if not action:
            break
        kind, sec, anchor = action
        rest = [s for s in sections if s is not sec]
        ref_idx = next(n for n, s in enumerate(rest) if s is anchor)
        if kind == "after":
            rest.insert(ref_idx + 1, sec)
        else:
            rest.insert(ref_idx, sec)
        moved.append(sec[0])
        text = _join_sections(rest)

    # Also move misplaced top-level keys (e.g. `notify =`) out of table bodies
    # back into the preamble (before any [table] header).
    sections = parse_sections(text)
    preamble = next((s for s in sections if s[0] is None), None)
    if preamble is None:
        preamble = [None, None, 0, []]
        sections.insert(0, preamble)
    key_moved = []
    for s in sections:
        if s[0] is None:
            continue
        keep = []
        for line in s[3]:
            stripped = line.strip()
            if stripped and not stripped.startswith("#") and "=" in stripped:
                k = stripped.partition("=")[0].strip()
                if k in TOP_LEVEL_ONLY_KEYS:
                    preamble[3].append(line)
                    key_moved.append(k)
                    continue
            keep.append(line)
        s[3] = keep
    if key_moved:
        text = _join_sections(sections)
        moved.extend(key_moved)

    if not moved:
        return original, []
    return text, moved


def strip_live_only_sections(text):
    kept = []
    removed = []
    for header, path, i, body in parse_sections(text):
        if header and header.startswith(LIVE_ONLY_HEADERS):
            removed.append(header)
        else:
            kept.append([header, path, i, body])
    if not removed:
        return text, []
    return _join_sections(kept), removed


def _first_free_provider_id(preferred, existing_ids):
    """First free `<preferred>` / `<preferred>-2` / ... id (never overwrites a
    user-authored provider table)."""
    candidate = preferred
    suffix = 2
    while candidate in existing_ids:
        candidate = f"{preferred}-{suffix}"
        suffix += 1
    return candidate


def _set_top_level_key(body, key, raw_value):
    """Replace or insert a top-level `key = raw_value` line."""
    out = []
    replaced = False
    for line in body:
        s = line.strip()
        if s and not s.startswith("#") and "=" in s and s.partition("=")[0].strip() == key:
            out.append(f"{key} = {raw_value}")
            replaced = True
        else:
            out.append(line)
    if replaced:
        return out, True
    insert_at = 0
    for idx, line in enumerate(out):
        s = line.strip()
        if s and not s.startswith("#") and "=" in s and s.partition("=")[0].strip() == "model":
            insert_at = idx + 1
            break
    out.insert(insert_at, f"{key} = {raw_value}")
    return out, True


def _drop_top_level_keys(body, keys):
    return [line for line in body if not _is_top_key_line(line, keys)]


def _insert_inline_provider_member(body, provider_id, table_lines):
    """Insert `<id> = { ... }` into a single-line inline `model_providers` value.

    Returns (body, ok). Multi-line inline tables (or lines carrying trailing
    comments) return ok=False so the caller reports them instead of writing
    broken TOML.
    """
    for idx, line in enumerate(body):
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        key, _, value = line.partition("=")
        if key.strip() != "model_providers":
            continue
        value = value.strip()
        if (
            not value.startswith("{")
            or not value.endswith("}")
            or value.count("{") != value.count("}")
        ):
            return body, False
        inner = value[1:-1].strip().rstrip(",").strip()
        member = f"{provider_id} = {{ " + ", ".join(table_lines) + " }"
        new_value = "{ " + (inner + ", " if inner else "") + member + " }"
        new_body = list(body)
        new_body[idx] = line[: line.index("=") + 1] + " " + new_value
        return new_body, True
    return body, False


def repair_mcp_type(text):
    """Clean Codex-invalid keys from `[mcp_servers.<name>]` sections.

    `type`, `timeout` and `autoApprove` are removed. Legacy `toolCallTimeoutMs`
    is removed too, and — like CCS 4.0.60+ — a positive numeric value becomes
    native `tool_timeout_sec` in seconds (milliseconds / 1000.0, sub-second
    precision kept) unless the entry already carries its own `tool_timeout_sec`,
    which always wins. Zero, negative and non-numeric values are dropped.
    Sub-tables such as `[mcp_servers.<name>.env]` are left untouched.
    """
    sections = parse_sections(text)
    removed = []
    converted = []
    changed = False
    out = []
    for header, path, i, body in sections:
        if path and path[0] == "mcp_servers" and len(path) == 2:
            has_native_timeout = any(
                (s := line.strip())
                and not s.startswith("#")
                and "=" in s
                and s.partition("=")[0].strip() == "tool_timeout_sec"
                for line in body
            )
            new_body = []
            for line in body:
                s = line.strip()
                key = s.partition("=")[0].strip() if s and not s.startswith("#") and "=" in s else ""
                if key == CODEX_TIMEOUT_MS_KEY:
                    changed = True
                    seconds = None
                    if not has_native_timeout:
                        seconds = _codex_timeout_ms_to_seconds(s.partition("=")[2])
                    if seconds is None:
                        removed.append(f"{header}: {s}")
                    else:
                        indent = line[: len(line) - len(line.lstrip())]
                        new_body.append(f"{indent}tool_timeout_sec = {seconds!r}")
                        converted.append(f"{header}: {s} -> tool_timeout_sec = {seconds!r}")
                    continue
                if key in CODEX_INVALID_MCP_KEYS:
                    changed = True
                    removed.append(f"{header}: {s}")
                    continue
                new_body.append(line)
            out.append([header, path, i, new_body])
        else:
            out.append([header, path, i, body])
    if not changed:
        return text, []
    messages = []
    if removed:
        messages.append(
            f"removed {len(removed)} Codex-invalid MCP key line(s): " + "; ".join(removed[:10])
        )
    if converted:
        messages.append(
            f"converted {len(converted)} toolCallTimeoutMs line(s) to tool_timeout_sec: "
            + "; ".join(converted[:10])
        )
    return _join_sections(out), messages


def repair_codex_obsolete_keys(text):
    """Remove top-level settings Codex 0.167 no longer recognizes."""
    sections = parse_sections(text)
    removed = []
    changed = False
    for section in sections:
        if section[0] is not None:
            continue
        kept = []
        for line in section[3]:
            stripped = line.strip()
            key = (
                stripped.partition("=")[0].strip()
                if stripped and not stripped.startswith("#") and "=" in stripped
                else ""
            )
            if key in CODEX_OBSOLETE_TOP_LEVEL_KEYS:
                removed.append(key)
                changed = True
                continue
            kept.append(line)
        section[3] = kept
    if not changed:
        return text, []
    repaired = _join_sections(sections)
    tomllib.loads(repaired)
    return repaired, [
        "removed obsolete Codex 0.167 setting(s): " + ", ".join(removed)
    ]


def repair_codex_0149(text, provider_type=None):
    """Migrate Codex CLI 0.149-rejected or mis-routed shapes in a provider config.

    - Renames legacy reserved tables ([model_providers.openai|ollama|lmstudio])
      and follows the rename with `model_provider` when that table is the
      active route and carries its own key (upstream migrator parity).
    - Backfills missing `name` (except amazon-bedrock-runtime).
    - Migrates a top-level openai_base_url reroute (selector absent or
      `openai`) into the same shape CC Switch 3.20.3 writes: `model_provider =
      <id>` plus a provider table with `wire_api = "responses"`, `base_url`
      and the bearer token. A user-authored `cc-switch` table is never
      overwritten (the next free `cc-switch-N` id is used); single-line inline
      `model_providers = { ... }` declarations are extended in place.
    - Sets requires_openai_auth=false on the active provider table of a
      proxy-managed OAuth card (xai_oauth / github_copilot), matching CCS 3.20.2.

    Keyless shapes and multi-line inline tables are only reported.
    """
    sections = parse_sections(text)
    top_idx = next((n for n, s in enumerate(sections) if s[0] is None), None)
    top = _body_map(sections[top_idx][3]) if top_idx is not None else {}
    proxy_oauth = (provider_type or "").strip().lower() in CODEX_PROXY_MANAGED_OAUTH_TYPES
    active_pid = _active_provider_id(top)
    inline_present = (
        "model_providers" in top and top["model_providers"].lstrip().startswith("{")
    )
    original_section_ids = {
        p[1] for _, p, _, _ in sections
        if p and p[0] == "model_providers" and len(p) >= 2
    }
    parsed_ids = set(_parsed_model_providers(text))
    inline_ids = parsed_ids - original_section_ids
    known_ids = set(original_section_ids) | inline_ids
    changes = []
    notes = []
    new_sections = []
    follow_rename_pid = None

    for header, path, i, body in sections:
        if path is None:
            new_sections.append([None, None, i, list(body)])
            continue
        if path[0] != "model_providers" or len(path) < 2:
            new_sections.append([header, path, i, body])
            continue
        pid = path[1]
        new_header = header
        new_path = path
        m = _body_map(body)
        if pid in CODEX_LEGACY_RESERVED_IDS:
            new_pid = _first_free_provider_id(f"cc-switch-{pid}", known_ids)
            known_ids.add(new_pid)
            new_header = f"[model_providers.{new_pid}]"
            new_path = ("model_providers", new_pid)
            changes.append(f"renamed {header} -> {new_header}")
            is_active_route = active_pid == pid or (active_pid is None and pid == "openai")
            if is_active_route and _table_has_own_key(m):
                follow_rename_pid = new_pid
        if "name" not in m and new_path[1] != CODEX_RESERVED_BEDROCK_ID:
            body = list(body) + [f"name = {json.dumps(new_path[1], ensure_ascii=False)}"]
            changes.append(f"backfilled name for {new_header}")
        if (
            proxy_oauth
            and m.get("requires_openai_auth") == "true"
            and (active_pid is None or pid == active_pid)
        ):
            body, flag_changed = _rewrite_key_value(body, "requires_openai_auth", "false")
            if flag_changed:
                changes.append(
                    f"set requires_openai_auth=false for proxy-managed OAuth card "
                    f"(provider_type={provider_type}) in {new_header}"
                )
        new_sections.append([new_header, new_path, i, body])

    top_body = list(new_sections[top_idx][3]) if top_idx is not None else []
    selector_after = follow_rename_pid or active_pid
    if follow_rename_pid:
        top_body, _ = _set_top_level_key(top_body, "model_provider", f'"{follow_rename_pid}"')
        changes.append(f"model_provider follows renamed table -> {follow_rename_pid}")

    if "openai_base_url" in top and (selector_after is None or selector_after == "openai"):
        token = top.get("experimental_bearer_token")
        if not token:
            base_value = _parsed_toml(text).get("openai_base_url")
            if _is_local_router_url(base_value):
                notes.append(
                    "recognized CC Switch 4.0.28 local-route contract: built-in "
                    "openai is intentionally redirected to the local router; "
                    "kept unchanged (auth.json remains the login)"
                )
            else:
                notes.append(
                    "top-level openai_base_url has no own key; not auto-migrated "
                    "(add a key or a [model_providers.*] table)"
                )
        else:
            new_id = _first_free_provider_id("cc-switch", known_ids)
            parsed_top = _parsed_toml(text)
            parsed_base = parsed_top.get("openai_base_url")
            parsed_token = parsed_top.get("experimental_bearer_token")
            if isinstance(parsed_base, str) and isinstance(parsed_token, str):
                base_line = "base_url = " + json.dumps(parsed_base, ensure_ascii=False)
                token_line = "experimental_bearer_token = " + json.dumps(
                    parsed_token, ensure_ascii=False
                )
            else:
                base_line = f"base_url = {top['openai_base_url']}"
                token_line = f"experimental_bearer_token = {token}"
            new_table_lines = [
                'name = "Custom"',
                base_line,
                'wire_api = "responses"',
                token_line,
            ]
            if inline_present:
                top_body, ok = _insert_inline_provider_member(top_body, new_id, new_table_lines)
                if not ok:
                    notes.append(
                        "top-level openai_base_url reroute uses a multi-line inline "
                        "model_providers table; not auto-migrated (rewrite it as "
                        "[model_providers.<id>] tables)"
                    )
                else:
                    top_body = _drop_top_level_keys(
                        top_body, {"openai_base_url", "experimental_bearer_token"}
                    )
                    top_body, _ = _set_top_level_key(
                        top_body, "model_provider", f'"{new_id}"'
                    )
                    changes.append(
                        "migrated top-level openai_base_url + experimental_bearer_token "
                        f"-> inline model_providers.{new_id} "
                        f"(model_provider={new_id}, wire_api=responses)"
                    )
            else:
                top_body = _drop_top_level_keys(
                    top_body, {"openai_base_url", "experimental_bearer_token"}
                )
                top_body, _ = _set_top_level_key(top_body, "model_provider", f'"{new_id}"')
                new_sections.append([
                    f"[model_providers.{new_id}]",
                    ("model_providers", new_id),
                    0,
                    new_table_lines,
                ])
                changes.append(
                    "migrated top-level openai_base_url + experimental_bearer_token "
                    f"-> [model_providers.{new_id}] "
                    f"(model_provider={new_id}, wire_api=responses)"
                )
    elif "openai_base_url" in top:
        notes.append(
            f"top-level openai_base_url left unchanged: model_provider="
            f"{selector_after or '(unset)'} routes through its own table "
            "(the key only reroutes the built-in openai provider)"
        )

    if top_idx is None:
        if top_body:
            new_sections.insert(0, [None, None, 0, top_body])
    else:
        new_sections[top_idx][3] = top_body

    if not changes:
        return text, notes
    return _join_sections(new_sections), changes + notes


def restore_codex_provider_key(settings_obj):
    """Restore `auth.OPENAI_API_KEY` from the provider text's bearer token.

    Returns (changed, message). Only the recoverable CC Switch #7434 shape is
    handled: the auth key is empty/missing while the active route still carries
    an `experimental_bearer_token` (or `api_key`)."""
    cfg = settings_obj.get("config")
    token = codex_provider_token_from_config(cfg) if isinstance(cfg, str) else None
    if not token:
        return False, (
            "no recoverable bearer token in the provider text; re-enter the key "
            "in the CC Switch UI"
        )
    auth = settings_obj.get("auth")
    if not isinstance(auth, dict):
        auth = {}
    key = auth.get("OPENAI_API_KEY")
    if isinstance(key, str) and key.strip():
        return False, "auth.OPENAI_API_KEY is already set"
    auth["OPENAI_API_KEY"] = token
    settings_obj["auth"] = auth
    return True, (
        "restored auth.OPENAI_API_KEY from the provider table's "
        "experimental_bearer_token (CC Switch #7434)"
    )


def toml_to_map(text):
    out = {}
    for header, path, _, body in parse_sections(text):
        if path is None:
            out[()] = _body_map(body)
        else:
            out[path] = _body_map(body)
    return out


def is_idempotent(provider_text, snippet_text):
    pm = toml_to_map(provider_text)
    sm = toml_to_map(snippet_text)
    conflicts = []
    for path, keys in sm.items():
        target = pm.get(path, {})
        for k, v in keys.items():
            if k in target and target[k] != v:
                label = ".".join(path) if path else "<top>"
                conflicts.append(f"{label}.{k}: provider={target[k]} snippet={v}")
    return (not conflicts), conflicts


def _is_top_key_line(line, top_keys):
    s = line.strip()
    if not s or s.startswith("#") or "=" not in s:
        return False
    return s.partition("=")[0].strip() in top_keys


def strip_snippet_from_config(provider_text, snippet_text):
    sections = parse_sections(provider_text)
    sm = toml_to_map(snippet_text)
    snippet_tables = {p for p in sm if p}
    top_keys = set(sm.get((), {}))
    kept = []
    for header, path, i, body in sections:
        if path is None:
            body = [line for line in body if not _is_top_key_line(line, top_keys)]
            kept.append([None, None, i, body])
        elif path in snippet_tables:
            continue
        else:
            kept.append([header, path, i, body])
    return _join_sections(kept)


def extract_common_config_from_provider(text):
    sections = parse_sections(text)
    drop_top = {"model", "model_provider", "base_url", "wire_api",
                "experimental_bearer_token", "model_catalog_json"}
    kept = []
    for header, path, i, body in sections:
        if path is None:
            body = [line for line in body if not _is_top_key_line(line, drop_top)]
            body = [
                line for line in body
                if not (line.strip().startswith("web_search")
                        and '"disabled"' in line)
            ]
            kept.append([None, None, i, body])
        elif path[0] in ("model_providers", "mcp_servers", "mcp"):
            continue
        elif path[0] == "hooks" and len(path) > 1 and path[1] == "state":
            continue
        else:
            kept.append([header, path, i, body])
    return _join_sections(kept)


def _pair_instructions_markers(text):
    if "model_instructions_file" not in text:
        return text
    if "instructions: begin" not in text:
        text = text.replace(
            'model_instructions_file = "',
            '# >>> codex-deepseek-routing-suite instructions: begin >>>\nmodel_instructions_file = "',
            1,
        )
    if "instructions: end" not in text:
        idx = text.find("model_instructions_file")
        if idx != -1:
            end = text.find("\n", idx)
            if end == -1:
                end = len(text)
            text = text[:end + 1] + "# >>> codex-deepseek-routing-suite instructions: end <<<\n" + text[end + 1:]
    return text


_DshYamlLoader = None


def dsh_yaml_loader():
    """A loader whose implicit scalars match YAML 1.2 core, like DSH's own.

    PyYAML's stock loaders apply YAML 1.1, where unquoted `off`/`on`/`yes`/`no`
    are booleans. DSH parses `cordis.patch.yml` with
    `yaml.JSON_SCHEMA.extend(JsExpr)`, so there `off` is the *string* `off`.
    Auditing with a 1.1 loader would therefore report the very files that are
    correct, which is the false-positive class this function exists to kill.
    """
    global _DshYamlLoader
    if _DshYamlLoader is not None:
        return _DshYamlLoader
    base = yaml.SafeLoader

    class DshCoreLoader(base):
        pass

    resolvers = {}
    for first, entries in base.yaml_implicit_resolvers.items():
        kept = [
            (tag, regexp)
            for tag, regexp in entries
            if tag != "tag:yaml.org,2002:bool"
        ]
        if kept:
            resolvers[first] = kept
    core_bool = re.compile(r"^(?:true|True|TRUE|false|False|FALSE)$")
    for first in "tTfF":
        resolvers.setdefault(first, []).append(("tag:yaml.org,2002:bool", core_bool))
    DshCoreLoader.yaml_implicit_resolvers = resolvers
    _DshYamlLoader = DshCoreLoader
    return DshCoreLoader


def dsh_yaml_problem(text):
    """Parse a profile patch the way DSH does, or say why nothing can be judged.

    Returns `(data, None)` on success and `(None, reason)` otherwise. Every
    later layer depends on this one: a file that does not parse has no field
    schema to check, so the audit must stop instead of reporting text guesses.
    """
    if yaml is None:
        return None, (
            "reasoningEfforts was not audited: PyYAML is missing "
            "(pip install pyyaml), and guessing from the raw text is what "
            "produced the old false positives"
        )
    try:
        data = yaml.load(text, Loader=dsh_yaml_loader())  # noqa: S506 - SafeLoader base
    except yaml.YAMLError as exc:
        detail = str(exc).splitlines()[0].strip() if str(exc) else ""
        return None, f"reasoningEfforts was not audited: YAML does not parse ({detail})"
    return data, None


def _dsh_efforts_issues(where, efforts, present):
    """Layer 2 (field schema) then layer 3 (model semantics) for one value.

    Layer 2 mirrors `llm-pi-ai`: `false`, or a map keyed by a thinking level
    with `string | null` values. Layer 3 mirrors `resolveModelReasoning`, which
    additionally refuses an empty map, an `off`-only map, an empty string wire
    value, and a valueless entry for any level but `off`.
    """
    levels = "/".join(DSH_REASONING_EFFORT_LEVELS)
    if efforts is False:
        return []
    if efforts is None:
        if not present:
            return []
        return [
            f"{where} reasoningEfforts is empty; declare the offered levels, set it "
            "to false for a non-reasoning model, or omit it to keep the catalog's "
            "capability"
        ]
    if not isinstance(efforts, dict):
        return [
            f"{where} reasoningEfforts is {type(efforts).__name__}, not false and not a "
            f"map of {levels}"
        ]
    if not efforts:
        return [
            f"{where} reasoningEfforts is an empty map; DSH refuses it — declare a "
            "thinking level or set reasoningEfforts to false"
        ]
    issues = []
    for key, value in efforts.items():
        if key is False or key == "false":
            issues.append(
                f"{where} reasoningEfforts key 'false' (a YAML 1.1 parser rewrote an "
                "unquoted `off` into a boolean); DSH refuses the whole provider block "
                "— rewrite it as 'off' (#9785)"
            )
            continue
        if not isinstance(key, str) or key not in DSH_REASONING_EFFORT_LEVELS:
            issues.append(
                f"{where} reasoningEfforts level {key!r} is not one of {levels}; DSH "
                "refuses the block (#9785)"
            )
            continue
        if value is None:
            if key == "off":
                continue
            issues.append(
                f"{where} reasoningEfforts.{key} has no value to send; only 'off' may "
                "leave it empty"
            )
            continue
        if not isinstance(value, str):
            issues.append(
                f"{where} reasoningEfforts.{key} is {type(value).__name__}, not a "
                "string or null; DSH refuses the block (#9785)"
            )
            continue
        if not value:
            issues.append(
                f"{where} reasoningEfforts.{key} is an empty string; DSH refuses the block"
            )
            continue
    beyond_off = any(
        isinstance(level, str) and level != "off" for level in efforts
    )
    if not issues and not beyond_off:
        issues.append(
            f"{where} reasoningEfforts offers no level beyond 'off'; declare a thinking "
            "level or set reasoningEfforts to false"
        )
    return issues


def dsh_reasoning_effort_issues(text, provider_id=None):
    """Report `reasoningEfforts` maps DSH's `llm-pi-ai` would refuse.

    Three layers, in the order DSH applies them, so a message names the layer
    that failed instead of blaming the syntax for a semantic problem:

    1. YAML: parse with DSH's schema family. Unparseable text is one issue.
    2. Field schema: `false`, or a level-keyed map of `string | null`.
    3. Model semantics: `resolveModelReasoning`'s extra refusals.

    Both `models` and `modelOverrides` are covered, on every profile.
    """
    if not text:
        return []
    data, problem = dsh_yaml_problem(text)
    if problem:
        issues = [problem]
    else:
        issues = []
        if not isinstance(data, list):
            issues.append(
                "the patch layer is not a YAML array of entries; DSH expects a list"
            )
            data = []
        for entry in data:
            if not isinstance(entry, dict):
                continue
            config = entry.get("config")
            if not isinstance(config, dict):
                continue
            providers = config.get("providers")
            if not isinstance(providers, dict):
                continue
            for route, profile in providers.items():
                if not isinstance(profile, dict):
                    continue
                models = profile.get("models")
                if isinstance(models, dict):
                    pairs = list(models.items())
                elif isinstance(models, list):
                    pairs = [
                        (m.get("id", "?"), m) for m in models if isinstance(m, dict)
                    ]
                else:
                    pairs = []
                for model_id, model in pairs:
                    if not isinstance(model, dict):
                        continue
                    issues += _dsh_efforts_issues(
                        f"provider {route}/models[{model_id}]",
                        model.get("reasoningEfforts"),
                        "reasoningEfforts" in model,
                    )
                overrides = profile.get("modelOverrides")
                if isinstance(overrides, dict):
                    for model_id, model in overrides.items():
                        if not isinstance(model, dict):
                            continue
                        issues += _dsh_efforts_issues(
                            f"provider {route}/modelOverrides[{model_id}]",
                            model.get("reasoningEfforts"),
                            "reasoningEfforts" in model,
                        )
    if provider_id:
        issues = [f"dsh provider[{provider_id}]: {iss}" for iss in issues]
    return issues


def collect_dsh_issues(dsh_dir):
    """Audit every DSH profile patch file for invalid reasoningEfforts (#9785).

    An unreadable profile is reported rather than skipped: silently dropping it
    is the same failure mode as an unreadable database row.
    """
    issues = []
    for path in dsh_profile_paths(dsh_dir):
        if not path.exists():
            continue
        profile = path.parent.name
        try:
            text = path.read_text(encoding="utf-8-sig")
        except Exception as exc:
            issues.append(
                f"dsh[{profile}]: cannot read {path.name} "
                f"({type(exc).__name__}); this profile was not audited"
            )
            continue
        for iss in dsh_reasoning_effort_issues(text):
            issues.append(f"dsh[{profile}]: {iss}")
    return issues


def collect_unreadable_entries(db_path):
    """Rows CC Switch 4.0.37+ keeps but cannot read (`settings_config` / `server_config`).

    CCS 4.0.37 (#9767) stopped treating an unreadable provider or MCP row as an
    empty config: the row is listed as-is, cannot be edited or enabled, is
    skipped by failover, and rejects the edit. Before that the same row would
    quietly overwrite defaults on the next save, so this helper surfaces it
    instead of swallowing the parse error.
    """
    entries = []
    con = None
    try:
        con = connect_readonly(db_path)
        cur = con.cursor()
        try:
            rows = cur.execute(
                "SELECT id, app_type, name, settings_config FROM providers ORDER BY app_type, name"
            ).fetchall()
        except sqlite3.OperationalError:
            rows = []
        for r in rows:
            raw = r["settings_config"]
            if not raw or not str(raw).strip():
                continue
            try:
                obj = json.loads(raw)
            except Exception as exc:
                entries.append(
                    (
                        "providers",
                        f"{r['app_type']}/{r['name']}",
                        r["id"],
                        f"{type(exc).__name__}: {exc}",
                    )
                )
                continue
            if not isinstance(obj, dict):
                entries.append(
                    (
                        "providers",
                        f"{r['app_type']}/{r['name']}",
                        r["id"],
                        f"top-level JSON value is {type(obj).__name__}, not an object",
                    )
                )
        try:
            rows = cur.execute(
                "SELECT name, server_config FROM mcp_servers ORDER BY name"
            ).fetchall()
        except sqlite3.OperationalError:
            rows = []
        for r in rows:
            raw = r["server_config"]
            if not raw or not str(raw).strip():
                continue
            try:
                obj = json.loads(raw)
            except Exception as exc:
                entries.append(
                    ("mcp_servers", r["name"], r["name"], f"{type(exc).__name__}: {exc}")
                )
                continue
            if not isinstance(obj, dict):
                entries.append(
                    (
                        "mcp_servers",
                        r["name"],
                        r["name"],
                        f"top-level JSON value is {type(obj).__name__}, not an object",
                    )
                )
    finally:
        if con:
            con.close()
    return entries


# Issue kinds, so a report can say what actually blocks a write. `error` means
# the config is structurally broken and a write must stop; `warning` means the
# state is worth knowing but CCS tolerates it. Before 1.8.1 both were printed
# through the same channel and the exit code depended on the caller, so a
# warning in `check --strict` failed the run while the same line in `doctor`
# exited 0.
ISSUE_ERROR = "error"
ISSUE_WARNING = "warning"

# Substrings that mark an issue as cosmetic or expected rather than blocking.
_WARNING_MARKERS = (
    "flow/unsupported",
    "is not one of",
    "key 'false'",
    "not a string or null",
    "has no value to send",
    "is an empty string",
    "offers no level beyond",
    "is an empty map",
    "top-level JSON value is",
    "unreadable settings_config",
    "unreadable server_config",
    "was not audited",
    "cannot read ",
)


def issue_severity(text):
    """Classify one issue line as [`ISSUE_ERROR`] or [`ISSUE_WARNING`].

    Unreadable rows and DSH reasoning-effort problems are reported as warnings
    because CC Switch itself tolerates them: the row is kept, the provider is
    skipped in failover, and the rest of the database still works. Structural
    damage to a config that CCS rewrites — header order, live-only sections
    inside a provider, marker pairs — is an error, because the next CCS write
    propagates it.
    """
    lowered = str(text).lower()
    for marker in _WARNING_MARKERS:
        if marker.lower() in lowered:
            return ISSUE_WARNING
    return ISSUE_ERROR


def split_issues(issues):
    """Partition `issues` into `(errors, warnings)`."""
    errors = []
    warnings = []
    for issue in issues:
        if issue_severity(issue) == ISSUE_ERROR:
            errors.append(issue)
        else:
            warnings.append(issue)
    return errors, warnings


def report_issues(issues, limit=80):
    """Print issues grouped by severity; returns `(errors, warnings)`."""
    errors, warnings = split_issues(issues)
    for label, group in (("error", errors), ("warning", warnings)):
        for issue in group[:limit]:
            print(f"  [{label}] {issue}")
        if len(group) > limit:
            print(f"  [{label}] ... and {len(group) - limit} more")
    return errors, warnings


def _mcp_definition(raw):
    """Comparable form of one stored MCP server definition.

    Only the fields that decide *what actually starts* are kept: the command,
    its arguments, a remote url, and the working directory. Deliberately not
    compared:

    - `type`: CC Switch 4.0 strips it when writing the Codex config, so the
      panel keeps `stdio` while the provider card and the live file have none.
    - `startup_timeout_sec` / `tool_timeout_sec`: the same number appears as
      `120`, `120.0` and `"120"` depending on which side wrote it.
    - `env` / `headers`: the provider card stores TOML literals, so a value of
      `chrome,iab` is written as `"'chrome,iab'"`. Comparing them reports a
      difference on every card that has an env block.

    The live Codex file is rewritten by Codex itself (runtime paths, bundled
    versions), so it is compared by server *name* only, never by definition.
    """
    try:
        obj = json.loads(raw) if isinstance(raw, str) else (raw or {})
    except Exception:
        return None
    if not isinstance(obj, dict):
        return None
    body = obj.get("config") if isinstance(obj.get("config"), dict) else obj
    definition = {}
    for key in ("command", "url", "cwd"):
        value = body.get(key)
        if isinstance(value, str) and value.strip():
            definition[key] = value.strip()
    args = body.get("args")
    if isinstance(args, list):
        definition["args"] = [str(a) for a in args]
    return definition


def _describe_mcp(definition):
    """Short human form: the command line, or the url, or `<empty>`."""
    if not definition:
        return "<no command or url>"
    if definition.get("url"):
        return definition["url"]
    parts = [definition.get("command") or "?"] + list(definition.get("args") or [])
    line = " ".join(parts)
    if definition.get("cwd"):
        line += f"  (cwd {definition['cwd']})"
    return line


def _codex_mcp_definitions(text):
    """`{server: definition}` for the `[mcp_servers.*]` sections of Codex TOML.

    parse_sections yields (header, path, index, body_lines), so the body is a
    list of raw lines, not a string.
    """
    definitions = {}
    if not isinstance(text, str):
        return definitions
    for header, path, _index, lines in parse_sections(text):
        if not path or len(path) < 2 or path[0] != "mcp_servers":
            continue
        name = path[1]
        if len(path) > 2:
            # [mcp_servers.x.env] and friends do not change what starts.
            continue
        entry = {}
        for raw in lines:
            stripped = raw.strip()
            if not stripped or stripped.startswith("#"):
                continue
            key, sep, value = stripped.partition("=")
            if not sep:
                continue
            key = key.strip().strip('"')
            value = value.strip()
            if key == "args" and value.startswith("["):
                entry["args"] = [
                    part.strip().strip('"').strip("'")
                    for part in value.strip("[]").split(",")
                    if part.strip()
                ]
            elif key in ("command", "url", "cwd"):
                entry[key] = value.strip('"').strip("'")
        definitions[name] = entry
    return definitions


def _mcp_definition_diffs(provider, panel, live_names, live_available=True):
    """Differences between the provider card, the panel and the live config.

    Provider-vs-panel is compared by definition, because both are CCS-owned
    and a drift there means the card would install something else than what
    the panel shows. The live file is Codex-owned and gets rewritten with
    runtime paths, so there only its server *names* are compared.
    """
    lines = []
    for name in sorted(set(provider) | set(panel) | set(live_names)):
        if name in CODEX_UNMANAGED_MCP_SERVERS:
            # Codex-managed: it rewrites its own entry on upgrade, so neither a
            # stale card copy nor a card/live difference means anything.
            continue
        if name in provider and name not in panel:
            lines.append(f"{name}: in the provider card but not enabled in the panel")
            continue
        if name in panel and name not in provider:
            lines.append(f"{name}: enabled in the panel but missing from the provider card")
            continue
        if live_available and name in provider and name not in live_names:
            lines.append(f"{name}: enabled in the panel but absent from the live config")
            continue
        if provider.get(name) != panel.get(name):
            lines.append(
                f"{name}: provider card runs `{_describe_mcp(provider[name])}`, "
                f"panel has `{_describe_mcp(panel[name])}`"
            )
    return lines


def collect_structural_issues(
    cc_home, db_path, targets=("providers", "config", "common", "keys", "mcp-type")
):
    issues = []
    con = None
    try:
        con = connect_readonly(db_path)
        cur = con.cursor()
        if "providers" in targets or "keys" in targets:
            try:
                rows = cur.execute(
                    "SELECT id, app_type, name, category, meta, settings_config FROM providers"
                ).fetchall()
            except sqlite3.OperationalError:
                # Older/trimmed schemas may lack `meta`; fall back without it.
                rows = cur.execute(
                    "SELECT id, app_type, name, category, settings_config FROM providers"
                ).fetchall()
            for r in rows:
                try:
                    obj = json.loads(r["settings_config"] or "{}")
                except Exception as exc:
                    issues.append(
                        f"provider[{r['name']}] unreadable settings_config "
                        f"({type(exc).__name__}): CC Switch 4.0.37+ keeps it as an "
                        "unreadable entry — it cannot be edited or enabled, and "
                        "failover skips it"
                    )
                    continue
                if not isinstance(obj, dict):
                    issues.append(
                        f"provider[{r['name']}] settings_config top-level JSON value is "
                        f"{type(obj).__name__}, not an object: CC Switch keeps such a row "
                        "as an unreadable entry, so it cannot be edited or enabled"
                    )
                    continue
                try:
                    meta = json.loads(r["meta"] or "{}")
                except Exception:
                    meta = {}
                if not isinstance(meta, dict):
                    meta = {}
                if "keys" in targets and r["app_type"] == "codex":
                    for iss in codex_key_issues(obj, r["category"], meta.get("provider_type")):
                        issues.append(f"provider[{r['name']}] key: {iss}")
                cfg = obj.get("config")
                if "providers" in targets and isinstance(cfg, str) and cfg.strip():
                    for iss in find_header_issues(
                        cfg,
                        is_provider_config=(r["app_type"] == "codex"),
                        is_official=(r["category"] == "official"),
                        provider_type=meta.get("provider_type"),
                    ):
                        issues.append(f"provider[{r['name']}]: {iss}")
                if (
                    "mcp-type" in targets
                    and r["app_type"] == "codex"
                    and isinstance(cfg, str)
                    and cfg.strip()
                    # CCS >= 4.0 strips `type` when writing the Codex config,
                    # so card-level leftovers are inert there; the live config
                    # below is still audited on every schema.
                    and not schema_at_least(db_path, 20)
                ):
                    for iss in codex_mcp_type_issues(cfg):
                        issues.append(f"provider[{r['name']}]: {iss}")
            if "providers" in targets:
                try:
                    mcp_rows = cur.execute(
                        "SELECT name, server_config FROM mcp_servers ORDER BY name"
                    ).fetchall()
                except sqlite3.OperationalError:
                    mcp_rows = []
                for r in mcp_rows:
                    raw = r["server_config"]
                    if not raw or not str(raw).strip():
                        continue
                    try:
                        obj = json.loads(raw)
                    except Exception as exc:
                        issues.append(
                            f"mcp_servers[{r['name']}] unreadable server_config "
                            f"({type(exc).__name__}): CC Switch 4.0.37+ keeps it as an "
                            "unreadable entry — it cannot be edited or enabled"
                        )
                        continue
                    if not isinstance(obj, dict):
                        issues.append(
                            f"mcp_servers[{r['name']}] server_config top-level JSON value "
                            f"is {type(obj).__name__}, not an object"
                        )
        if "common" in targets and not common_config_removed(db_path):
            for app in ("codex", "claude", "gemini"):
                row = cur.execute(
                    "SELECT value FROM settings WHERE key=?",
                    (f"common_config_{app}",),
                ).fetchone()
                if row and row["value"]:
                    for iss in find_header_issues(row["value"], is_provider_config=False):
                        issues.append(f"common_config_{app}: {iss}")
    finally:
        if con:
            con.close()
    if "config" in targets:
        cfg = codex_config_path()
        if cfg.exists():
            try:
                text = read_text(cfg).lstrip("\ufeff")
            except Exception:
                text = ""
            for iss in find_header_issues(text, is_provider_config=False):
                issues.append(f"config.toml: {iss}")
            for iss in codex_obsolete_key_issues(text):
                issues.append(f"config.toml: {iss}")
            for iss in codex_catalog_pointer_issues(text, cfg):
                issues.append(f"config.toml: {iss}")
            if "mcp-type" in targets:
                for iss in codex_mcp_type_issues(text):
                    issues.append(f"config.toml: {iss}")
    return issues


# Preflight targets per mutating command. A command that leaves this map out ran
# no audit at all before 1.8.1 while SKILL.md promised every write was checked,
# so the mapping is explicit here rather than defaulted at each call site.
PREFLIGHT_TARGETS = {
    "mcp-upsert": ("providers", "config", "common", "mcp-type"),
    "prompt-set": ("providers", "config", "common"),
    "skill-upsert": ("providers", "config", "common"),
    "set-flags": ("providers", "config", "common"),
    "provider-block": ("providers", "config", "common"),
    "provider-env": ("providers", "config", "common"),
    "provider-set-key": ("providers", "config", "keys", "common"),
    "dsh-provider-set": ("providers", "config", "common"),
    "dsh-provider-remove": ("providers", "config", "common"),
    "repair": ("providers", "config", "common"),
}


def run_preflight(args, cc_home, db_path, targets=None, command=None, advisory=False):
    """Audit the live config before a write, and stop on anything structural.

    `targets` is normally taken from [`PREFLIGHT_TARGETS`] by command name, so
    a new subcommand cannot accidentally pass `()` and claim to have audited
    nothing. `--force` downgrades a stop into a printed warning instead of
    skipping the audit, so the operator still sees what was ignored.

    `advisory=True` prints the same findings but never stops. Only `repair`
    uses it: repair is the command that fixes structural damage, so refusing
    to run it while damage exists would be a deadlock.
    """
    if targets is None:
        name = command or getattr(args, "command", None)
        targets = PREFLIGHT_TARGETS.get(name, ("providers", "config", "common"))
    issues = collect_structural_issues(cc_home, db_path, targets)
    if not issues:
        return issues
    errors, warnings = split_issues(issues)
    forced = getattr(args, "force", False)
    print(
        f"[PREFLIGHT] {len(issues)} finding(s) in {', '.join(targets)}: "
        f"{len(errors)} error(s), {len(warnings)} warning(s)"
    )
    report_issues(issues, limit=50)
    if not errors:
        print("[PREFLIGHT] no blocking error; warnings do not stop the write")
        return issues
    if forced:
        print("[PREFLIGHT-FORCED] continuing despite the errors because --force was given")
        return issues
    if advisory:
        print(
            "[PREFLIGHT-ADVISORY] continuing: repair is the command that fixes these "
            "findings, so it never blocks on them"
        )
        return issues
    print("[PREFLIGHT] refusing to write; run 'repair' or pass --force to override")
    raise SystemExit(2)


def db_sidecars(db_path):
    """Companion files SQLite keeps next to a database (`-wal`, `-shm`, `-journal`)."""
    base = Path(db_path)
    return [Path(str(base) + suffix) for suffix in ("-wal", "-shm", "-journal")]


def db_journal_mode(db_path):
    """`PRAGMA journal_mode` of a database (None when it cannot be read)."""
    try:
        con = sqlite3.connect(f"file:{Path(db_path).as_posix()}?mode=ro", uri=True, timeout=5)
    except sqlite3.Error:
        return None
    try:
        return con.execute("PRAGMA journal_mode").fetchone()[0]
    except sqlite3.Error:
        return None
    finally:
        con.close()


def copy_db_snapshot(src, dst):
    """Copy a live SQLite database without losing anything buffered in the WAL.

    CC Switch 4.0.40 moved the main database to WAL (`PRAGMA journal_mode =
    WAL` + `synchronous = NORMAL`). A plain file copy of `cc-switch.db` then
    captures only the last checkpoint: every commit still sitting in
    `cc-switch.db-wal` is missing, so the copy silently reports an older
    `user_version` and lacks recently added columns. CC Switch avoids the same
    trap by using the SQLite online-backup API (`rusqlite::backup::Backup`) in
    `src-tauri/src/database/backup.rs` — it never calls `fs::copy`. Python's
    stdlib exposes the same API as `sqlite3.Connection.backup()`.
    """
    src = Path(src)
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + ".tmp")
    for leftover in (tmp, *db_sidecars(tmp)):
        if leftover.exists():
            leftover.unlink()
    source = None
    try:
        source = sqlite3.connect(
            f"file:{src.as_posix()}?mode=ro", uri=True, timeout=10
        )
        target = sqlite3.connect(str(tmp))
        try:
            source.backup(target)
        finally:
            target.close()
    except sqlite3.Error:
        # Unreadable database (or a SQLite too old for the backup API): fall
        # back to a byte copy plus its sidecars, which at least keeps the WAL
        # contents instead of dropping them.
        if source is not None:
            source.close()
            source = None
        for leftover in (tmp, *db_sidecars(tmp)):
            if leftover.exists():
                leftover.unlink()
        shutil.copy2(src, tmp)
        for suffix in ("-wal", "-shm"):
            sidecar = Path(str(src) + suffix)
            if sidecar.exists():
                shutil.copy2(sidecar, Path(str(tmp) + suffix))
    finally:
        if source is not None:
            source.close()
    if dst.exists():
        dst.unlink()
    tmp.replace(dst)
    return dst


def backup_db(cc_home, db_path, slug):
    backups = cc_home / "backups"
    backups.mkdir(parents=True, exist_ok=True)
    dst = backups / f"db_backup_{time.strftime('%Y%m%d-%H%M%S')}-{slug}.db"
    copy_db_snapshot(db_path, dst)
    return dst


def backup_file(path, slug):
    dst = Path(str(path) + f".bak-{time.strftime('%Y%m%d-%H%M%S')}-{slug}")
    shutil.copy2(path, dst)
    return dst


def get_snippet(con, app_type):
    row = con.execute(
        "SELECT value FROM settings WHERE key=?",
        (f"common_config_{app_type}",),
    ).fetchone()
    return row["value"] if row else ""


def set_snippet(con, app_type, value):
    con.execute(
        "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
        (f"common_config_{app_type}", value),
    )


def _validate_snippet(app_type, content):
    if app_type == "codex":
        tomllib.loads(content)
    else:
        json.loads(content)


def set_common_config_enabled(con, provider_id, enabled):
    row = con.execute("SELECT meta FROM providers WHERE id=?", (provider_id,)).fetchone()
    if not row:
        raise SystemExit(f"provider not found: {provider_id}")
    try:
        meta = json.loads(row["meta"]) if row["meta"] else {}
    except Exception:
        meta = {}
    meta["common_config_enabled"] = enabled
    con.execute(
        "UPDATE providers SET meta=? WHERE id=?",
        (json.dumps(meta, ensure_ascii=False), provider_id),
    )


def _sync_and_enable_current(con, cc_home, app_type):
    provider_id = resolve_provider_id(con, cc_home, app_type, None)
    row = con.execute("SELECT settings_config FROM providers WHERE id=?", (provider_id,)).fetchone()
    obj = json.loads(row["settings_config"])
    cfg = obj.get("config", "")
    snippet = get_snippet(con, app_type)
    ok, conflicts = is_idempotent(cfg, snippet)
    if not ok:
        print("[SKIP] sync-and-enable refused; idempotence conflicts:")
        for c in conflicts[:20]:
            print("  -", c)
        return
    obj["config"] = strip_snippet_from_config(cfg, snippet)
    con.execute(
        "UPDATE providers SET settings_config=? WHERE id=?",
        (json.dumps(obj, ensure_ascii=False), provider_id),
    )
    set_common_config_enabled(con, provider_id, True)
    con.commit()
    print(f"[SYNC] provider {provider_id} config stripped of snippet keys and commonConfigEnabled=true")


def _maybe_sync_and_enable(args, con, cc_home, app_type):
    if getattr(args, "sync_and_enable", False):
        _sync_and_enable_current(con, cc_home, app_type)
        return
    if sys.stdin.isatty():
        try:
            ans = input("是否同步当前配置并打勾？[y/N] ").strip().lower()
        except EOFError:
            return
        if ans in ("y", "yes"):
            _sync_and_enable_current(con, cc_home, app_type)


def edit_snippet_key(app_type, content, key, value, remove):
    if app_type == "codex":
        parts = key.split(".")
        sections = parse_sections(content)
        if len(parts) == 1:
            return _rebuild_from_lines(sections, key, value, remove, parts)
        else:
            sec_name = "[" + ".".join(parts[:-1]) + "]"
            target_key = parts[-1]
            sections = parse_sections(content)
            found_sec = False
            changed = False
            out = []
            for idx, (header, path, i, body) in enumerate(sections):
                if idx > 0:
                    out.append("")
                if header is not None:
                    out.append(header)
                if header == sec_name:
                    found_sec = True
                    new_body = []
                    for line in body:
                        if _is_top_key_line(line, {target_key}):
                            changed = True
                            if not remove:
                                new_body.append(f"{target_key} = {value}")
                            continue
                        new_body.append(line)
                    if not remove and not any(_is_top_key_line(l, {target_key}) for l in new_body):
                        new_body.append(f"{target_key} = {value}")
                        changed = True
                    out.extend(new_body)
                else:
                    out.extend(body)
            if not found_sec and not remove:
                out.append("")
                out.append(sec_name)
                out.append(f"{target_key} = {value}")
                changed = True
            return "\n".join(out).rstrip("\n") + "\n"
    else:
        obj = json.loads(content)
        node = obj
        parts = key.split(".")
        for p in parts[:-1]:
            node = node.setdefault(p, {})
        if remove:
            node.pop(parts[-1], None)
        else:
            node[parts[-1]] = json.loads(value)
        return json.dumps(obj, ensure_ascii=False, indent=2)


def _rebuild_from_lines(sections, key, value, remove, parts):
    if not any(s[0] is None for s in sections) and not remove:
        out = [f"{key} = {value}"]
        for idx, (header, path, i, body) in enumerate(sections):
            out.append("")
            if header is not None:
                out.append(header)
            out.extend(body)
        return "\n".join(out).rstrip("\n") + "\n"
    out = []
    changed = False
    for idx, (header, path, i, body) in enumerate(sections):
        if idx > 0:
            out.append("")
        if header is not None:
            out.append(header)
        if path is None:
            new_body = []
            for line in body:
                if _is_top_key_line(line, {key}):
                    changed = True
                    if not remove:
                        new_body.append(f"{key} = {value}")
                    continue
                new_body.append(line)
            if not remove and not any(_is_top_key_line(l, {key}) for l in new_body):
                new_body.append(f"{key} = {value}")
                changed = True
            out.extend(new_body)
        else:
            out.extend(body)
    return "\n".join(out).rstrip("\n") + "\n"


def _compare_db(cur_db, snap_db):
    import difflib

    def dump(db, tables):
        if not Path(db).exists():
            return {t: [] for t in tables}
        c = sqlite3.connect(str(db))
        c.row_factory = sqlite3.Row
        out = {}
        for t in tables:
            try:
                out[t] = [dict(r) for r in c.execute(f"SELECT * FROM {t}")]
            except Exception:
                out[t] = []
        c.close()
        return out

    # A backup made by a plain file copy of a WAL database misses everything
    # still in `-wal`, so it can look like a rollback. Report the schema
    # versions side by side instead of presenting those rows as real changes.
    cur_version = db_schema_version(cur_db)
    snap_version = db_schema_version(snap_db)
    print(f"== schema user_version: backup={snap_version} current={cur_version} ==")
    if cur_version and snap_version and cur_version > snap_version:
        print(
            "  [warn] the backup predates the current schema; a copy taken with a "
            "plain file copy of a WAL database drops everything still in -wal. "
            "Re-take it with 'snapshot' (v1.8.0+) before trusting this diff"
        )

    tables = ("providers", "settings", "mcp_servers", "skills", "prompts")
    a = dump(snap_db, tables)
    b = dump(cur_db, tables)
    for t in tables:
        if a[t] == b[t]:
            continue
        key_of = lambda r: str(r.get("id") or r.get("key") or r.get("name") or r.get("app_type"))
        am = {key_of(r): r for r in a[t]}
        bm = {key_of(r): r for r in b[t]}
        print(f"== {t}: {len(am)} -> {len(bm)} ==")
        for k in sorted(set(am) | set(bm)):
            if am.get(k) != bm.get(k):
                print(f"  row {k}: changed")
    cfg_a = Path(str(snap_db.parent / "config.toml"))
    cfg_b = codex_config_path()
    if cfg_a.exists() and cfg_b.exists():
        d = list(difflib.unified_diff(
            read_text(cfg_a).lstrip("\ufeff").splitlines(),
            read_text(cfg_b).lstrip("\ufeff").splitlines(),
            "snapshot", "current", lineterm="",
        ))
        print("== config.toml ==")
        print("\n".join(d) if d else "  (unchanged)")
    state_a = snap_db.parent / "live-state.json"
    state_b = device_state_path()
    if state_a.exists() and state_b.exists():
        d = list(difflib.unified_diff(
            state_a.read_text(encoding="utf-8-sig").splitlines(),
            state_b.read_text(encoding="utf-8-sig").splitlines(),
            "snapshot", "current", lineterm="",
        ))
        print("== live-state.json ==")
        print("\n".join(d) if d else "  (unchanged)")


def cmd_snapshot(args):
    cc_home, db_path = resolve_paths(args)
    snap = cc_home / "snapshots" / time.strftime("%Y%m%d-%H%M%S")
    snap.mkdir(parents=True, exist_ok=True)
    copy_db_snapshot(db_path, snap / "cc-switch.db")
    cfg = codex_config_path()
    if cfg.exists():
        shutil.copy2(cfg, snap / "config.toml")
    st = cc_home / "settings.json"
    if st.exists():
        shutil.copy2(st, snap / "settings.json")
    state = device_state_path()
    if state.exists():
        shutil.copy2(state, snap / "live-state.json")
    print(snap)


def cmd_diff(args):
    cc_home, db_path = resolve_paths(args)
    snap = Path(args.snapshot)
    if not (snap / "cc-switch.db").exists():
        raise SystemExit(f"snapshot db not found: {snap / 'cc-switch.db'}")
    _compare_db(db_path, snap / "cc-switch.db")


def cmd_repair(args):
    cc_home, db_path = resolve_paths(args)
    apply = args.apply
    mode = args.mode
    target = args.target
    if target == "provider":
        _reject_structured_provider_edit(getattr(args, "app_type", None))
    run_preflight(args, cc_home, db_path, command="repair", advisory=True)
    if mode == "codex-catalog-path" and target != "config.toml":
        raise SystemExit("--mode codex-catalog-path only applies to --target config.toml")
    if mode == "live-only" and target == "config.toml":
        raise SystemExit(
            "refusing: --mode live-only on --target config.toml would strip the live "
            "Codex config's own sections ([plugins], [marketplaces], [projects], "
            "[desktop], [features], [memories], [windows], [sandbox_workspace_write], "
            "[shell_environment_policy], [hooks.state]) and destroy user content.\n"
            "  live-only sections are only wrong inside *provider* configs, so use:\n"
            "    repair --target provider --provider-id <id> --mode live-only\n"
            "  (--mode both on --target provider also covers it.)"
        )

    if target == "config.toml":
        path = codex_config_path()
        text = read_text(path) if path.exists() else ""
        new_text = text
        moved = []
        removed = []
        c149 = []
        mcp_type = []
        catalog_pointer = []
        obsolete = []
        if mode in ("header-order", "both"):
            new_text, moved = repair_header_order(new_text)
        if mode == "live-only":
            new_text, removed = strip_live_only_sections(new_text)
        if mode in ("codex-0149", "both"):
            new_text, c149 = repair_codex_0149(new_text)
        if mode == "mcp-type":
            new_text, mcp_type = repair_mcp_type(new_text)
        if mode == "codex-catalog-path":
            new_text, catalog_pointer = repair_codex_catalog_pointer(new_text, path)
        if mode == "codex-0167":
            new_text, obsolete = repair_codex_obsolete_keys(new_text)
        if mode == "codex-key":
            print("  codex-key: only applies to --target provider (the key lives in the provider row)")
        changed = new_text != text
        print(f"[{'APPLY' if apply else 'DRY-RUN'}] config.toml changed={changed}")
        if moved:
            print("  moved:", ", ".join(moved[:30]))
        if removed:
            print("  removed:", ", ".join(removed[:30]))
        if c149:
            print("  codex-0149:", "; ".join(c149[:30]))
        if mcp_type:
            print("  mcp-type:", "; ".join(mcp_type[:10]))
        if catalog_pointer:
            print("  codex-catalog-path:", "; ".join(catalog_pointer[:10]))
        if obsolete:
            print("  codex-0167:", "; ".join(obsolete[:10]))
        if changed and apply:
            backup_file(path, "repair")
            _atomic_write_text(path, new_text)
            print("  backup + applied")
        return

    con = connect(db_path)
    try:
        if target == "provider":
            provider_id = args.provider_id or resolve_provider_id(
                con, cc_home, args.app_type, None
            )
            row = con.execute(
                "SELECT settings_config, meta, category FROM providers WHERE id=?", (provider_id,)
            ).fetchone()
            if not row:
                raise SystemExit(f"provider not found: {provider_id}")
            app_row = con.execute(
                "SELECT app_type FROM providers WHERE id=?", (provider_id,)
            ).fetchone()
            _reject_structured_provider_edit(app_row["app_type"] if app_row else None)
            obj = json.loads(row["settings_config"])
            try:
                pmeta = json.loads(row["meta"] or "{}")
            except Exception:
                pmeta = {}
            cfg = obj.get("config", "")
            new_cfg = cfg
            moved = []
            removed = []
            c149 = []
            key_msg = None
            key_changed = False
            mcp_type = []
            obsolete = []
            if mode in ("header-order", "both"):
                new_cfg, moved = repair_header_order(new_cfg)
            if mode in ("live-only", "both"):
                new_cfg, removed = strip_live_only_sections(new_cfg)
            if mode in ("codex-0149", "both"):
                new_cfg, c149 = repair_codex_0149(new_cfg, provider_type=pmeta.get("provider_type"))
            if mode == "mcp-type":
                new_cfg, mcp_type = repair_mcp_type(new_cfg)
            if mode == "codex-key":
                if row["category"] == "official" or (
                    (pmeta.get("provider_type") or "").strip().lower()
                    in CODEX_PROXY_MANAGED_OAUTH_TYPES
                ):
                    key_msg = (
                        "skipped: official / proxy-managed OAuth cards are keyless by design"
                    )
                else:
                    key_changed, key_msg = restore_codex_provider_key(obj)
            if mode == "codex-0167":
                new_cfg, obsolete = repair_codex_obsolete_keys(new_cfg)
            changed = new_cfg != cfg or key_changed
            print(f"[{'APPLY' if apply else 'DRY-RUN'}] provider {provider_id} changed={changed}")
            if moved:
                print("  moved:", ", ".join(moved[:30]))
            if removed:
                print("  removed:", ", ".join(removed[:30]))
            if c149:
                print("  codex-0149:", "; ".join(c149[:30]))
            if key_msg:
                print("  codex-key:", key_msg)
            if mcp_type:
                print("  mcp-type:", "; ".join(mcp_type[:10]))
            if obsolete:
                print("  codex-0167:", "; ".join(obsolete[:10]))
            if changed and apply:
                backup_db(cc_home, db_path, "repair-provider")
                obj["config"] = new_cfg
                con.execute(
                    "UPDATE providers SET settings_config=? WHERE id=?",
                    (json.dumps(obj, ensure_ascii=False), provider_id),
                )
                con.commit()
                print("  backup + applied")
        elif target == "common":
            if common_config_removed(db_path):
                raise SystemExit(COMMON_CONFIG_REMOVED_MSG)
            app_type = args.app_type
            value = get_snippet(con, app_type)
            new_value = value
            moved = []
            removed = []
            if mode in ("header-order", "both"):
                new_value, moved = repair_header_order(new_value)
            if mode == "live-only":
                new_value, removed = strip_live_only_sections(new_value)
            new_value = _pair_instructions_markers(new_value)
            changed = new_value != value
            print(f"[{'APPLY' if apply else 'DRY-RUN'}] common_config_{app_type} changed={changed}")
            if moved:
                print("  moved:", ", ".join(moved[:30]))
            if removed:
                print("  removed:", ", ".join(removed[:30]))
            if changed and apply:
                backup_db(cc_home, db_path, "repair-common")
                set_snippet(con, app_type, new_value)
                con.commit()
                print("  backup + applied")
        else:
            raise SystemExit("--target must be config.toml | provider | common")
    finally:
        con.close()


def cmd_common_config(args):
    cc_home, db_path = resolve_paths(args)
    if common_config_removed(db_path):
        raise SystemExit(COMMON_CONFIG_REMOVED_MSG)
    app_type = args.app_type
    sub = args.cc_cmd
    if app_type not in COMMON_CONFIG_APP_TYPES:
        print(f"[SKIP] app_type '{app_type}' does not use common config; ignored")
        return
    if sub in ("set", "set-key", "remove-key", "extract"):
        run_preflight(args, cc_home, db_path)
    con = connect(db_path)
    try:
        if sub == "get":
            print(get_snippet(con, app_type) or "(empty)")
        elif sub == "check":
            value = get_snippet(con, app_type)
            if not value.strip():
                print(f"[OK] common_config_{app_type} is empty")
                return
            issues = find_header_issues(value)
            if issues:
                for iss in issues:
                    print("  -", iss)
                raise SystemExit(2)
            print(f"[OK] common_config_{app_type} structurally clean")
        elif sub == "set":
            content = read_text(args.content_file) if args.content_file else args.content
            _validate_snippet(app_type, content)
            if not args.apply:
                print(f"[DRY-RUN] would update common_config_{app_type}")
                return
            backup_db(cc_home, db_path, f"common-{app_type}-set")
            set_snippet(con, app_type, content)
            con.commit()
            print(f"[SET] common_config_{app_type} updated ({len(content)} chars)")
            _maybe_sync_and_enable(args, con, cc_home, app_type)
        elif sub == "extract":
            if app_type != "codex":
                raise SystemExit("extract is only supported for codex")
            provider_id = args.provider_id or resolve_provider_id(con, cc_home, app_type, None)
            row = con.execute(
                "SELECT settings_config FROM providers WHERE id=?", (provider_id,)
            ).fetchone()
            obj = json.loads(row["settings_config"])
            cfg = obj.get("config", "")
            extracted = extract_common_config_from_provider(cfg)
            _validate_snippet("codex", extracted)
            ok, conflicts = is_idempotent(cfg, extracted)
            if not ok:
                raise SystemExit("extract conflicts with provider config: " + "; ".join(conflicts[:20]))
            if not args.apply:
                print(f"[DRY-RUN] would extract common_config_codex from provider {provider_id} and enable it")
                return
            backup_db(cc_home, db_path, f"common-{app_type}-extract")
            set_snippet(con, app_type, extracted)
            set_common_config_enabled(con, provider_id, True)
            con.commit()
            print(f"[EXTRACT] common_config_codex updated; provider {provider_id} commonConfigEnabled=true")
        elif sub in ("set-key", "remove-key"):
            value = get_snippet(con, app_type)
            new_value = edit_snippet_key(
                app_type, value, args.key,
                getattr(args, "value", None), sub == "remove-key",
            )
            _validate_snippet(app_type, new_value)
            if not args.apply:
                print(f"[DRY-RUN] would {sub} key '{args.key}' in common_config_{app_type}")
                return
            backup_db(cc_home, db_path, f"common-{app_type}-{sub}")
            set_snippet(con, app_type, new_value)
            con.commit()
            print(f"[{sub.upper()}] common_config_{app_type} key '{args.key}' updated")
            _maybe_sync_and_enable(args, con, cc_home, app_type)
        elif sub == "status":
            for r in con.execute(
                "SELECT id, app_type, name, is_current, meta FROM providers "
                "WHERE app_type=? ORDER BY name",
                (app_type,),
            ):
                try:
                    meta = json.loads(r["meta"]) if r["meta"] else {}
                except Exception:
                    meta = {}
                flag = meta.get("common_config_enabled")
                state = {True: "enabled", False: "disabled", None: "auto"}[flag]
                print(f"  {r['app_type']}/{r['name']}: common_config_enabled={state}")
        elif sub == "enable":
            provider_id = args.provider_id or resolve_provider_id(con, cc_home, app_type, None)
            row = con.execute(
                "SELECT settings_config FROM providers WHERE id=?", (provider_id,)
            ).fetchone()
            cfg = json.loads(row["settings_config"]).get("config", "")
            snippet = get_snippet(con, app_type)
            ok, conflicts = is_idempotent(cfg, snippet)
            if not ok:
                print("[REFUSED] idempotence check failed; conflicts:")
                for c in conflicts[:30]:
                    print("  -", c)
                print(f"suggest: repair --target provider --provider-id {provider_id} --mode live-only")
                raise SystemExit(2)
            if not args.apply:
                print(f"[DRY-RUN] would enable commonConfigEnabled for {provider_id}")
                return
            backup_db(cc_home, db_path, f"common-{app_type}-enable")
            set_common_config_enabled(con, provider_id, True)
            con.commit()
            print(f"[ENABLE] provider {provider_id} commonConfigEnabled=true")
        elif sub == "disable":
            provider_id = args.provider_id or resolve_provider_id(con, cc_home, app_type, None)
            if not args.apply:
                print(f"[DRY-RUN] would disable commonConfigEnabled for {provider_id}")
                return
            backup_db(cc_home, db_path, f"common-{app_type}-disable")
            set_common_config_enabled(con, provider_id, False)
            con.commit()
            print(f"[DISABLE] provider {provider_id} commonConfigEnabled=false")
    finally:
        con.close()


def build_parser():
    p = argparse.ArgumentParser(description="CCS DB operations (portable, UTF-8 safe)")
    p.add_argument("--cc-home", help="CC Switch home dir (default: CC_SWITCH_HOME or ~/.cc-switch)")
    p.add_argument("--db", help="sqlite db path (default: <cc-home>/cc-switch.db)")
    p.add_argument(
        "--force",
        action="store_true",
        help=(
            "continue despite findings: preflight issues become warnings "
            "instead of a stop, and an unreadable row may be overwritten"
        ),
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    def add_bool_flags(sp):
        for flag in (
            "enable_codex", "enable_claude", "enable_gemini", "enable_opencode",
            "enable_hermes", "enable_grokbuild", "enable_mcode", "enable_pi",
            "enable_agy", "enable_kimi", "enable_omp", "enable_dsh",
            "enable_copilot", "enable_workbuddy", "enable_codebuddy", "enable_zcode",
            "enable_qoder",
        ):
            sp.add_argument(f"--{flag.replace('_', '-')}", dest=flag, action="store_true", default=False)

    m = sub.add_parser("mcp-upsert")
    m.add_argument("--name", required=True)
    m.add_argument("--config", help="server_config JSON string")
    m.add_argument("--config-file", help="UTF-8 file containing server_config JSON")
    m.add_argument("--description", default="")
    m.add_argument("--description-file")
    m.add_argument("--tags", default="[]")
    m.add_argument("--tags-file")
    add_bool_flags(m)
    m.set_defaults(func=cmd_mcp_upsert)

    s = sub.add_parser("prompt-set")
    s.add_argument("--app-type", required=True, choices=APP_TYPES)
    s.add_argument("--name", default="全局")
    s.add_argument("--content", default="")
    s.add_argument("--content-file")
    s.set_defaults(func=cmd_prompt_set)

    k = sub.add_parser("skill-upsert")
    k.add_argument("--name", required=True)
    k.add_argument("--directory")
    k.add_argument("--description")
    k.add_argument("--description-file")
    k.add_argument("--content-hash")
    k.add_argument(
        "--repo-host",
        help="repository site this skill came from (CCS 4.0.34+, e.g. github.com, "
             "gitlab.com, codeberg.org); NULL reads as github.com",
    )
    k.add_argument(
        "--preserve-flags",
        action="store_true",
        help="keep every existing enabled_* value when refreshing an existing skill",
    )
    add_bool_flags(k)
    k.set_defaults(func=cmd_skill_upsert)

    b = sub.add_parser("provider-block")
    b.add_argument("--provider-id")
    b.add_argument("--app-type", choices=APP_TYPES)
    b.add_argument("--section", required=True, help="exact TOML section header, e.g. [mcp_servers.foo]")
    b.add_argument("--block", default="")
    b.add_argument("--block-file", help="UTF-8 file containing the TOML block")
    b.add_argument("--insert-before", help="insert before this exact section header")
    b.add_argument("--replace", action="store_true", help="replace existing section")
    b.add_argument("--check-semantics", action="store_true",
                   help="validate the resulting config for MCP/marker/header issues")
    b.set_defaults(func=cmd_provider_block)

    e = sub.add_parser("provider-env")
    e.add_argument("--provider-id")
    e.add_argument("--app-type", choices=APP_TYPES)
    e.add_argument("--set", action="append", metavar="KEY=VALUE", help="set env var (repeatable)")
    e.add_argument("--remove", action="append", metavar="KEY", help="remove env var (repeatable)")
    e.set_defaults(func=cmd_provider_env)

    pk = sub.add_parser("provider-set-key", help="set/remove a top-level or dotted key in a provider's config TOML")
    pk.add_argument("--provider-id")
    pk.add_argument("--app-type", choices=APP_TYPES, default="codex")
    pk.add_argument("--key", required=True, help="key path, e.g. model_reasoning_summary or desktop.localeOverride")
    pk.add_argument("--value", default="", help="TOML literal value, e.g. \"none\" or true")
    pk.add_argument("--remove", action="store_true", help="remove the key instead of setting it")
    pk.set_defaults(func=cmd_provider_set_key)

    dg = sub.add_parser("dsh-provider-get", help="read one DeepSeek Harness provider as JSON")
    dg.add_argument("--provider-id", required=True)
    dg.add_argument("--dsh-home")
    dg.set_defaults(func=cmd_dsh_provider_get)

    ds = sub.add_parser(
        "dsh-provider-set",
        help="upsert one DSH provider across profiles, credentials and the database",
    )
    ds.add_argument("--provider-id", required=True)
    ds.add_argument("--config")
    ds.add_argument("--config-file")
    ds.add_argument("--dsh-home")
    ds.add_argument("--apply", action="store_true", help="write changes (with automatic DB backup)")
    ds.set_defaults(func=cmd_dsh_provider_set)

    dr = sub.add_parser(
        "dsh-provider-remove",
        help="remove one DSH provider from profiles, credentials and the database",
    )
    dr.add_argument("--provider-id", required=True)
    dr.add_argument("--dsh-home")
    dr.add_argument("--apply", action="store_true", help="write changes (with automatic DB backup)")
    dr.set_defaults(func=cmd_dsh_provider_remove)

    f = sub.add_parser("set-flags", description="Toggle enabled_* flags for an existing mcp_servers/skills row without touching other fields")
    f.add_argument("--table", required=True, choices=("mcp_servers", "skills"))
    f.add_argument("--name", required=True)
    for key in (
        "codex", "claude", "gemini", "opencode", "hermes", "grokbuild", "mcode", "pi",
        "agy", "kimi", "omp", "dsh", "copilot", "workbuddy", "codebuddy", "zcode",
        "qoder",
    ):
        f.add_argument(f"--{key}", type=int, choices=(0, 1), default=None, help="1 = enable, 0 = disable")
    f.set_defaults(func=cmd_set_flags)

    c = sub.add_parser("check")
    c.add_argument("--strict", action="store_true", help="also run structural safety checks")
    c.add_argument("--dsh-home", help="DeepSeek Harness home to audit (default: resolved)")
    c.set_defaults(func=cmd_check)

    d = sub.add_parser("doctor")
    d.add_argument("--audit", action="store_true", help="run three-way consistency audit")
    d.add_argument("--compare-backup", metavar="DB", help="diff current DB against a backup DB")
    d.add_argument("--dsh-home", help="DeepSeek Harness home to report (default: resolved)")
    d.set_defaults(func=cmd_doctor)

    sn = sub.add_parser(
        "snapshot",
        help="save point-in-time snapshot (DB + config.toml + settings + live-state)",
    )
    sn.set_defaults(func=cmd_snapshot)

    df = sub.add_parser("diff", help="show changes since a snapshot")
    df.add_argument("snapshot", help="snapshot directory")
    df.set_defaults(func=cmd_diff)

    rp = sub.add_parser("repair", help="fix header order / live-only sections (dry-run by default)")
    rp.add_argument("--target", required=True, choices=("config.toml", "provider", "common"))
    rp.add_argument(
        "--mode",
        choices=(
            "header-order", "live-only", "both", "codex-0149", "codex-key",
            "mcp-type", "codex-catalog-path", "codex-0167",
        ),
        default="both",
        help="live-only is provider-target only: on --target config.toml it is refused, "
             "because the live config legitimately owns those sections and stripping them "
             "destroys [plugins]/[marketplaces]/[projects]. codex-key restores "
             "auth.OPENAI_API_KEY (provider target only); mcp-type strips "
             "type/timeout/autoApprove lines that Codex rejects and rewrites legacy "
             "toolCallTimeoutMs as native tool_timeout_sec (CCS 4.0.60+); codex-catalog-path makes "
             "the CCS-owned live catalog pointer absolute for native Codex config dirs; "
             "codex-0167 removes settings such as disable_response_storage that Codex 0.167 rejects",
    )
    rp.add_argument("--apply", action="store_true", help="write changes (with automatic backup)")
    rp.add_argument("--provider-id")
    rp.add_argument("--app-type", choices=APP_TYPES, default="codex")
    rp.set_defaults(func=cmd_repair)

    cc = sub.add_parser("common-config", help="maintain the common-config snippet")
    cc_sub = cc.add_subparsers(dest="cc_cmd", required=True)
    cc_parent = argparse.ArgumentParser(add_help=False)
    cc_parent.add_argument("--app-type", choices=APP_TYPES, default="codex")
    cc_parent.add_argument("--provider-id", help="explicit provider id (enable/disable/extract)")
    cc_parent.add_argument("--apply", action="store_true", help="write changes (with automatic backup)")
    cc_parent.add_argument("--sync-and-enable", action="store_true",
                           help="after set*, also sync current provider config and enable the flag")
    cc_parent.add_argument("--content", default="")
    cc_parent.add_argument("--content-file")
    cc_parent.add_argument("--key", default="")
    cc_parent.add_argument("--value", default="")
    for name in ("get", "check", "set", "extract", "set-key", "remove-key",
                 "status", "enable", "disable"):
        cc_sub.add_parser(name, parents=[cc_parent])
    cc.set_defaults(func=cmd_common_config)
    return p


def main():
    args = build_parser().parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
