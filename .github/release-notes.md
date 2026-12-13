# v1.10.0 增量更新

对齐 **CC Switch 4.0.49–4.0.53**：受管应用仍是 **19 个**，数据库 schema 仍是 **v31**（这五个版本都没有迁移），变的是**行为与路径解析**。本版把技能对齐到这些新契约，并修掉三处已经会误伤的问题。

## 需要立刻知道的变更

- **【P0】每个应用可以单独指定配置目录（4.0.49+）**：设置里的 `*ConfigDir`（19 个应用各一个，另有 `qoderCnConfigDir`、`workbuddyAiConfigDir`）**优先于该应用自己的环境变量**，且只展开开头 `~`。此前本技能只认环境变量，一旦你改了设置，它会一边读旧目录、一边被 CCS 写到新目录。现在所有路径解析都跟随设置，`doctor` 新增 `config dir overrides:` 一行列出全部已设置的目录。
- **【P0】WorkBuddy 国际版与国内版合并为一个应用（4.0.52+）**：由 `workbuddyEdition` 决定 `~/.workbuddy-ai`（`global`）还是 `~/.workbuddy`（`cn`），未设置时按界面语言（中文 → 国内版）。**两个版本是两份独立数据**，解析错就读错文件。`doctor` 现在打印 `workbuddy_home: … edition=… source=… dir_source=…`。
- **【P1】Codex 自管的 MCP 不再被当成漂移（4.0.53）**：`node_repl`、`computer-use` 由 Codex 按自己的版本化运行时路径重写，CCS 与 `doctor --audit` 都故意跳过它们，`mcp-upsert` 也明确拒绝接管。用数据库快照把它们“修”回去，正是 4.0.53 要修的 Windows 反复弹 UAC 的成因。
- **【P1】`gcp` 是 Codex 内置供应商（4.0.53 / Codex 0.177）**：保留 id 恰好是 `amazon-bedrock`、`amazon-bedrock-runtime`、`gcp`、`openai`、`ollama`、`lmstudio`。此前 `model_provider = "gcp"` 的合法卡片会被误报「缺 `[model_providers.gcp]` 表」；同时 Bedrock/GCP/Ollama/LM Studio 这类**不靠 token 认证**的卡片，不再被误判成「空第三方卡」。

## 其他

- **Codex 保留你自己起的 `model_provider` id（4.0.53）**：只有 CCS 自建卡写 `custom`，其它 id 原样写入、切走后那张表也保留（Codex 0.168+ 用会话创建时的 provider 续接）。本技能的 `repair --mode codex-0149` 同样不改写非活跃表，新增回归用例锁住这个行为。
- **OpenCode v2 的 MCP 在 `mcp.servers` 下（4.0.53）**：`servers` 与 `timeout` 不是服务器条目；`apps.md` / `SKILL.md` 已按两种写法说明。
- **CodeBuddy 显示名改为 CodeBuddy CLI（4.0.53）**：应用键 `codebuddy`、`~/.codebuddy`、`models.json` 全部不变，不要去找新的 app_type。
- **每个官方账号一张卡（4.0.53）**：id 形如 `copilot-official-acct-…`，账号只在授权中心增删；不要用写卡片的方式“造”一个账号。
- 文档补齐 4.0.49–4.0.52 的相关行为：Codex 卡片可选思考字段名（4.0.49）、Antigravity 思考等级与路由 `/effort`（4.0.50）、Codex 每模型工具模式（4.0.51）、Windows 上 Antigravity 技能改为真实复制（4.0.52）。

## 测试

新增 6 个回归用例（合计 **128** 个，全部通过）：配置目录覆盖优先于环境变量且空值不遮蔽、19 个目录字段全部可解析、WorkBuddy 版本判定与目录选择、`gcp` 不再误报、Codex 自管 MCP 被跳过且拒绝接管、用户自建 `model_provider` id 不被改写。

## 升级 / 安装

- 覆盖安装：解压后整体替换技能目录（`~/.cc-switch/skills/CCSwitch-operations`）即可，无需其它步骤。
- 升级后建议先跑一次 `python scripts/ccs_db.py doctor`：若你曾在 CCS 设置里改过某个应用的配置目录，`config dir overrides:` 那行会明确列出，之后的判断都以它为准。
- 可选依赖不变：`pip install pyyaml`（只有 DSH 思考档位审计需要）。

## v1.10.0 Incremental (English)

Aligned with **CC Switch 4.0.49–4.0.53**: still **19** managed apps and still database schema **v31** (none of these five releases migrates the database) — what changed is behaviour and path resolution. This release follows those contracts and fixes three places that could already mislead you.

- **【P0】Per-app config directories (4.0.49+)**: each app's `*ConfigDir` setting (one per app, plus `qoderCnConfigDir` and `workbuddyAiConfigDir`) **wins over that app's own environment variable**, and only a leading `~` expands. The helper used to honour only the environment variable, so once you changed the setting it read the old directory while CCS wrote the new one. Every path helper now follows the setting, and `doctor` gained a `config dir overrides:` line listing each one that is set.
- **【P0】WorkBuddy editions merged (4.0.52+)**: `workbuddyEdition` picks `~/.workbuddy-ai` (`global`) or `~/.workbuddy` (`cn`), falling back to the UI language where a zh UI means the cn edition. **The two editions are separate data**, so a wrong guess reads the wrong files. `doctor` now prints `workbuddy_home: … edition=… source=… dir_source=…`.
- **【P1】Codex-managed MCP entries are no longer reported as drift (4.0.53)**: `node_repl` and `computer-use` are rewritten by Codex from its own versioned runtime paths, so CCS and `doctor --audit` deliberately skip them and `mcp-upsert` refuses to manage them. "Repairing" them from a database snapshot is exactly what produced the repeated Windows UAC prompts 4.0.53 set out to fix.
- **【P1】`gcp` is a Codex built-in (4.0.53 / Codex 0.177)**: the reserved ids are exactly `amazon-bedrock`, `amazon-bedrock-runtime`, `gcp`, `openai`, `ollama`, `lmstudio`. A legitimate `model_provider = "gcp"` card used to be reported as a missing table; cards that authenticate without a token (Bedrock, GCP, Ollama, LM Studio) are also no longer mistaken for "empty third-party cards".
- **Codex keeps a user-chosen `model_provider` id (4.0.53)**: only CCS-created cards write `custom`; other ids are written as-is and their table survives a switch-away (Codex 0.168+ resumes a session with the provider it was created with). `repair --mode codex-0149` leaves a non-active table alone too, now covered by a regression test.
- **OpenCode v2 keeps MCP under `mcp.servers` (4.0.53)**: `servers` and `timeout` are not servers; `apps.md` and `SKILL.md` describe both layouts.
- **CodeBuddy is displayed as CodeBuddy CLI (4.0.53)**: the app key `codebuddy`, `~/.codebuddy` and `models.json` are unchanged — there is no new app type.
- **One card per official account (4.0.53)**: ids look like `copilot-official-acct-…`, and accounts are added or removed only in the authorization center; never fabricate one by writing a card row.

New regression tests: **128** total, all passing (six new cases covering the directory override, all 19 directory fields, the WorkBuddy edition, `gcp`, Codex-managed MCP entries, and the preserved user-chosen provider id). Installation is unchanged: unzip over the skill directory, optionally `pip install pyyaml`, and run `doctor` once after upgrading — if you ever set a custom config directory in CCS, the `config dir overrides:` line is now the authoritative answer.
