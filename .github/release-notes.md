# v1.8.0 增量更新

## 安全与兼容性

- **兼容基线升级**：对齐 CC Switch **4.0.44** / Codex 0.169 / 数据库 **schema v29**（4.0.41 的 v27→v28 加 `enabled_codebuddy`，4.0.44 的 v28→v29 加 `enabled_zcode`；两列都有 `DEFAULT 0`，老行无需回填）。受管应用从 16 个扩到 **18 个**。
- **【安全】WAL 数据库不再用文件拷贝备份**：4.0.40 起 CCS 主库是 `journal_mode=wal`。此前 `snapshot` 与自动备份用 `shutil.copy2` 拷主文件，拿到的只是最后一次 checkpoint 的状态——实测副本读到 `user_version=27`、skills 24 列，而真实库是 v29、26 列，恢复它会直接丢列丢数据。现在 `snapshot`、`repair` 自动备份、`doctor --compare-backup` 全部走 `sqlite3.Connection.backup()`（与 CCS 自身 `rusqlite::backup::Backup` 同一机制）；备份失败时才回退到"主库 + `-wal`/`-shm` 一起拷"。
- **`doctor` 新增 WAL 报告**：打印 `db journal_mode: wal  sidecars=cc-switch.db-wal, cc-switch.db-shm`，一眼能看出当前库是不是 WAL、旁路文件在不在。
- **`diff` 先报 schema 版本**：`ccs_db.py diff <snapshot 目录>` 现在开头打印 `== schema user_version: backup=29 current=29 ==`；当备份比当前库旧时会明确告警「该备份早于当前 schema，用普通文件拷贝取的 WAL 快照会丢掉还在 -wal 里的内容，请用 v1.8.0+ 的 `snapshot` 重取后再信任这次对比」。
- **skills 源目录跟随设置**：此前 `doctor` 与 `skill-upsert` 都硬编码 `<cc-home>/skills`，而 CCS 4.0 的 `skillStorageLocation=unified` 会把源放到 `~/.agents/skills`——此时技能会读错目录、报错路径。现在两者统一按 `settings.json` 的 `skillStorageLocation` 解析，`doctor` 输出 `skills_dir: … exists=… source=settings.json:<值>`（未设置时为 `source=default`，未知值会回退 `cc_switch` 并在 source 里注明）。
- **新增应用 CodeBuddy（4.0.41+ / schema v28）**：`mcp-upsert` / `skill-upsert` / `prompt-set` / `set-flags` 全部支持 `codebuddy`；供应商编辑被明确拒绝并指向 `<CODEBUDDY_CONFIG_DIR>/models.json`，说明该文件必须严格 JSON（带注释或尾逗号会被 CodeBuddy 整份忽略）。
- **新增应用 ZCode（4.0.44+ / schema v29）**：同样全链路支持 `zcode`；供应商编辑被拒绝并指向 `<ZCODE_HOME>/v2/provider_config.json`（`config.modelConfigRules` + `providerOrder`），说明 CCS 永不写 `v2/config.json` 的 provider 字段。
- **缺列提示补全**：`set-flags` 在旧库上现在会提示 `enabled_codebuddy needs 4.0.41+ (schema v28)` 与 `enabled_zcode needs 4.0.44+ (schema v29)`，不再只说"列不存在"。
- **测试**：新增 8 个用例（CodeBuddy/ZCode 全链路与版本提示、两者供应商编辑拒绝、WAL 快照必须保住未 checkpoint 的提交、`doctor` 的 journal 模式与旁路报告、`diff` 的 schema 版本告警、`skillStorageLocation` 四种取值、unified 目录下的 `skill-upsert`），共 **97 个用例**。

## 文档

- 补齐 **4.0.39–4.0.44** 六版行为变化：4.0.39 的备份总大小上限 `backup_max_total_mb` 与插件页不再建空目录、4.0.40 的 WAL 与 Host 头校验/插件页加入 agy、4.0.41 的 CodeBuddy 与 v28、4.0.42 的 Copilot Auto 选模型、4.0.43 的 OpenCode 2 与 OpenClaw 块注释修复、4.0.44 的 ZCode 与 v29 及"Antigravity 账号交给 agy 自己"。
- 插件页矩阵从 6 个应用改为 **7 个**（4.0.40 起含 Antigravity），并注明市场仍只有 Claude Code / Codex / Grok Build 能管。
- 新增一排排障条目：WAL 库用普通拷贝备份会退回旧 schema、`unified` 模式下读错 skills 目录、CodeBuddy `models.json` 加注释导致整份被忽略、在 `~/.zcode/v2/config.json` 改供应商无效。
- 版本基线统一刷到 4.0.44 / Codex 0.169 / schema v29（`SKILL.md`、`README.md`、`README.en.md`、`references/*`）。

## 更新安装方法

### Codex
1. 退出 Codex。
2. 用 zip 解压出的 `CCSwitch-operations/` 替换 `~/.codex/skills/CCSwitch-operations/`。
3. 重新打开 Codex 并新开会话。

### DeepSeek Harness / 其他 SKILL.md agent
用 zip 解压出的 `CCSwitch-operations/` 替换对应 agent skills 目录下的同名文件夹。若 CC Switch 已创建链接，则刷新其技能同步并重启应用或新开会话。技能在列表中的调用名是 `ccswitch-operations`。

### CC Switch
在 CC Switch 中从 zip 导入/安装（zip 顶层为 `CCSwitch-operations/`，根目录含 `SKILL.md`），或使用 README 中的 `ccswitch://` 深链加入仓库后安装。

---

## v1.8.0 Incremental (English)

- **Compatibility baseline**: now targets CC Switch **4.0.44**, Codex 0.169 and database **schema v29** (4.0.41's v27→v28 adds `enabled_codebuddy`, 4.0.44's v28→v29 adds `enabled_zcode`; both carry `DEFAULT 0`, so existing rows need no backfill). The managed set grows from 16 apps to **18**.
- **[Safety] WAL databases are no longer backed up with a file copy**: since 4.0.40 the CC Switch main database runs as `journal_mode=wal`. `snapshot` and the automatic pre-repair backups used `shutil.copy2` on the main file, which only captures the last checkpoint — measured, the copy reported `user_version=27` with 24 skills columns while the live database was v29 with 26, so restoring it silently loses columns and data. `snapshot`, the automatic repair backups and `doctor --compare-backup` now all go through `sqlite3.Connection.backup()` (the same mechanism as CC Switch's own `rusqlite::backup::Backup`); only if that fails does it fall back to copying the main file together with `-wal`/`-shm`.
- **`doctor` reports WAL state**: it prints `db journal_mode: wal  sidecars=cc-switch.db-wal, cc-switch.db-shm`, so you can see at a glance whether the database is in WAL mode and whether the sidecars are present.
- **`diff` prints the schema version first**: `ccs_db.py diff <snapshot dir>` now starts with `== schema user_version: backup=29 current=29 ==` and warns loudly when the backup predates the current schema — a plain file copy of a WAL database drops whatever is still in `-wal`, so re-take it with `snapshot` (v1.8.0+) before trusting the diff.
- **The skills source directory follows the setting**: `doctor` and `skill-upsert` used to hard-code `<cc-home>/skills`, but with `skillStorageLocation=unified` CC Switch keeps the source in `~/.agents/skills`, where the skill would look in the wrong place. Both now resolve `skillStorageLocation` from `settings.json`; `doctor` prints `skills_dir: … exists=… source=settings.json:<value>` (`source=default` when unset, and an unknown value falls back to `cc_switch` with a note in the source label).
- **New app CodeBuddy (4.0.41+ / schema v28)**: `mcp-upsert`, `skill-upsert`, `prompt-set` and `set-flags` all accept `codebuddy`; provider edits are refused with a pointer to `<CODEBUDDY_CONFIG_DIR>/models.json` and a warning that the file must stay strict JSON, because CodeBuddy ignores the whole file when it contains comments or trailing commas.
- **New app ZCode (4.0.44+ / schema v29)**: the same end-to-end support for `zcode`; provider edits are refused with a pointer to `<ZCODE_HOME>/v2/provider_config.json` (`config.modelConfigRules` plus `providerOrder`) and a note that CC Switch never writes provider fields into `v2/config.json`.
- **Complete missing-column messages**: on older schemas `set-flags` now reports `enabled_codebuddy needs 4.0.41+ (schema v28)` and `enabled_zcode needs 4.0.44+ (schema v29)` instead of only saying the column is absent.
- **Tests**: 8 new cases (CodeBuddy/ZCode across every subcommand plus the version hints, provider-edit refusal for both, WAL snapshots preserving un-checkpointed commits, the doctor journal-mode and sidecar report, the diff schema-version warning, all four `skillStorageLocation` values, and `skill-upsert` against the unified directory) for a total of **97 tests**.

### Documentation

- Adds the full **4.0.39–4.0.44** behavior changes: 4.0.39's backup total-size cap `backup_max_total_mb` and the Plugins page no longer creating empty app directories, 4.0.40's WAL switch plus Host-header validation and Antigravity in the Plugins page, 4.0.41's CodeBuddy and v28, 4.0.42's Copilot auto model selection, 4.0.43's OpenCode 2 and the OpenClaw block-comment fix, and 4.0.44's ZCode, v29 and "Antigravity accounts belong to agy".
- The Plugins page matrix grows from 6 apps to **7** (Antigravity included since 4.0.40), noting that marketplaces remain limited to Claude Code, Codex and Grok Build.
- Four new troubleshooting rows: a plain-copy backup of a WAL database reverts to an older schema, the wrong skills directory under `unified`, CodeBuddy ignoring `models.json` because of comments, and editing providers in `~/.zcode/v2/config.json` having no effect.
- Version baselines bumped to 4.0.44 / Codex 0.169 / schema v29 across `SKILL.md`, `README.md`, `README.en.md` and `references/*`.

### Update / Install

1. Quit the target agent.
2. Replace its existing `CCSwitch-operations/` skill folder with the one from this zip.
3. Restart the agent or start a new session. The skill is exposed as `ccswitch-operations`.
