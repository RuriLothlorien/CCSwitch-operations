# v1.12.0 增量更新

对齐 CC Switch **4.0.60–4.0.62**（4.0.48–4.0.62 仍是数据库 schema v31，无迁移）：补上 Codex MCP `toolCallTimeoutMs` 的审计与修复，并把这三个版本的行为变化写进文档。

## 变更

- **Codex MCP `toolCallTimeoutMs`（4.0.60）**：`check --strict` 现在把 `[mcp_servers.*]` 里的 `toolCallTimeoutMs` 报为 Codex 不接受的键；`repair --mode mcp-type`（`--target provider` 或 `config.toml`）按 CCS 4.0.60 的规则处理——正数换算为原生 `tool_timeout_sec`（毫秒 / 1000.0，保留小数秒）；已有原生 `tool_timeout_sec` 优先；0、负数和非数字直接丢弃；始终移除 `toolCallTimeoutMs`，子表（如 `.env`）不动。
- **版本基线**：文档更新为 **CC Switch 4.0.62 / Codex 0.177**、schema v31；`references/migration.md` 增加 4.0.60 / 4.0.61 / 4.0.62 版本摘要与按主题明细（既有历史原样保留）。
- **行为要点**：
  - 4.0.60：Codex / Claude Desktop / Antigravity 桌面版切换或保存后提供「重启应用」按钮（可关提示）；Codex 严格 Responses 大请求压缩；Antigravity 用量设置保存官方供应商会开自动查询（默认关，间隔改回 0 关闭）；Gemini 4 Argon 停用，预设改 `gemini-4-carbon`。
  - 4.0.61：Claude Code 聚合可按 haiku/sonnet/opus/fable 档位绑定成员 provider+model（`live-state.json` 的 `stack.roleBindings`）；Antigravity 路由/聚合模式下禁止切换账号，直连切换会切到对应官方卡并清网关；聚合切回直连后旧 Codex 会话 404 的处置步骤；Skills 页「文件缺失」记录可批量移除，skills.sh 结果上限 200。
  - 4.0.62：保存正在使用的 Codex 卡保留已选的 `/model` 与思考强度（官方卡保全部模型字段，第三方卡只保 `*reasoning_effort` 字段；切走/云同步/进出代理仍清空）；官方卡可存合法的 `[model_providers.custom] supports_websockets = false`；Gemini Native 上游 Codex 目录改为 `supports_search_tool: true`；用量输出速度扣首字等待（历史重算）；OpenCode Go/Zen 新地址；Opus/Sonnet 5.6 需 Claude Code ≥ 2.1.354。
- 新增单测覆盖 `toolCallTimeoutMs` 的检出、换算、原生优先、非法值丢弃、子表保留与 live `config.toml` 修复；其余行为代码无改动。

## 升级 / 安装（Update / Install）

解压 zip 后整体替换技能目录（`~/.cc-switch/skills/CCSwitch-operations`）即可，或通过 CC Switch 的更新 / 一键导入重新安装。本版无新增依赖、无数据库变更；如已有被旧版 CCS 写入 `toolCallTimeoutMs` 的 Codex 配置，升级本技能后运行 `check --strict` 并按提示执行 `repair --mode mcp-type`。

## v1.12.0 Incremental (English)

Aligns with CC Switch **4.0.60–4.0.62** (4.0.48–4.0.62 remain database schema v31, no new migrations): adds auditing and repair for the Codex MCP `toolCallTimeoutMs` field and documents the behaviour changes from those three releases.

### Changes

- **Codex MCP `toolCallTimeoutMs` (4.0.60)**: `check --strict` now reports `toolCallTimeoutMs` inside `[mcp_servers.*]` as a key Codex rejects. `repair --mode mcp-type` (provider or live `config.toml` target) follows CCS 4.0.60: a positive number is converted to native `tool_timeout_sec` (milliseconds / 1000.0, keeping sub-second precision); an existing `tool_timeout_sec` wins; zero, negative and non-numeric values are dropped; the old key is always removed and sub-tables (such as `.env`) are left untouched.
- **Version baseline**: documentation updated to **CC Switch 4.0.62 / Codex 0.177**, schema v31; `references/migration.md` gains 4.0.60 / 4.0.61 / 4.0.62 release digests and by-topic details (existing history untouched).
- **Behaviour highlights**: 4.0.60 adds the desktop-app "restart app" button for Codex / Claude Desktop / Antigravity desktop builds, compacting of large Codex requests to strict Responses upstreams, an Antigravity usage auto-query toggle (default off; set the interval back to 0), and replaces the retired Gemini 4 Argon preset with `gemini-4-carbon`. 4.0.61 adds Claude Code stack per-tier model bindings (`stack.roleBindings` in `live-state.json`), blocks Antigravity account switching in route/stack mode (direct mode also switches to the matching official card and clears the gateway), and lets the Skills page bulk-remove missing records (skills.sh results up to 200). 4.0.62 keeps the `/model` and effort chosen in Codex when saving the current card (official cards keep all model fields; third-party cards only `*reasoning_effort` fields; switch-away / cloud sync / proxy clears them again), allows an official card to store `[model_providers.custom] supports_websockets = false`, sets `supports_search_tool: true` in the Gemini Native Codex catalog, excludes time-to-first-token from usage output speed when the router is off (historical rows recalculated), and moves OpenCode Go/Zen presets to new base URLs (Opus/Sonnet 5.6 needs Claude Code ≥ 2.1.354).
- New tests cover detection, conversion, native precedence, invalid-value dropping, sub-table preservation and live `config.toml` repair; no other behaviour changed.

### Update / Install

Unzip the asset and replace the skill directory (`~/.cc-switch/skills/CCSwitch-operations`), or update / one-click import through CC Switch. No new dependency and no database change; after upgrading, run `check --strict` and follow the hint to run `repair --mode mcp-type` if an older CCS wrote `toolCallTimeoutMs` into a Codex config.
