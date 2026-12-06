# v1.9.0 增量更新

对齐 **CC Switch 4.0.45–4.0.48**：受管应用 **19 个**，数据库 schema **v31**。同时修掉一个会让审计静默失效的 BOM 兼容问题。

## 需要立刻知道的变更

- **【P0】Antigravity（agy）供应商卡已改成「切换式」**（4.0.45 起，本技能此前仍按旧的「终端启动式」描述）。选中的第三方卡现在把 Enterprise Gateway 写进 `~/.gemini/config/config.json` 的 `gateway`（`url` / `apiKey` / `wireProtocol` / `customHeaders` / `modelOptions` / `enabled`）连同 `models`，`agy` CLI 与 Antigravity 桌面版都读这份文件——**直接在别处运行 `agy` 也会用这张卡**；官方卡清掉网关块、回到 agy 自己的 Google 登录。桌面版只在启动时读取，切换后要重启。只有 `gateway.enabled` 为 true **且** `gateway.apiKey` 非空才算第三方卡生效。4.0.46 起 Antigravity 还支持路由 / 故障转移 / 聚合（schema v30 为此重建了 `proxy_config` 并加了 `agy` 行）。
- **【P0】新增第 19 个受管应用 Qoder CLI（`qoder`，4.0.48，schema v31）**：`mcp-upsert` / `skill-upsert` / `set-flags` / `prompt-set` 现在都支持 `qoder`，缺列时会明确提示需要 4.0.48+。国际版与国内版是**同一个受管应用**：目录按设置 `qoderEdition` 取 `QODER_CONFIG_DIR`/`~/.qoder` 或 `QODERCN_CONFIG_DIR`/`~/.qoder-cn`，没选过时按界面语言（中文即国内版）；`doctor` 会打印解析到的版本与目录。
- **【P1】带 UTF-8 BOM 的配置不再让审计静默失效**：此前若干读取用裸 `utf-8`，BOM 会让 `[mcp_servers.x]` 解析成 `[None]`、MCP 定义变成 `{}`、`type` 检查从 1 条变成 0 条，`tomllib` 还会直接报错。现在全部按 `utf-8-sig` 读（4.0.48 也修了 CCS 自己的同类问题，#10295）。**不要去删 live 配置里的 BOM 来"绕开"它。**

## 其他

- Qoder 的供应商文件是 JSONC（必须保留注释），`type` / `protocol` / `authType` / `baseUrl` 与供应商 id 会被整体校验，因此 `provider-block` / `provider-env` / `provider-set-key` 拒绝编辑 qoder，与 CodeBuddy / ZCode 一致。
- 文档补齐 4.0.45–4.0.48 全部相关行为：Antigravity 网关与 `/agy` 路由、云同步加密（4.0.47 的 `encryptionKey`，AES-256-GCM，**密钥只存在本地、不随云同步**，忘了无法找回）、Qoder 双版本、BOM、以及 `proxy_config` 的 v30 重建。
- 版本基线刷新：SKILL.md / README（中英）/ references 全部改为 CC Switch 4.0.48 / Codex 0.169 / schema v31，历史库区间补上 v29（4.0.44）与 v30（4.0.45–4.0.47）。

## 测试

新增 5 个回归用例（合计 **122** 个）：Qoder 的标志/提示词/MCP/Skills 全链路、缺列时的版本提示、qoder 供应商编辑拒绝、版本判定（设置优先、其次界面语言）、BOM 前缀配置仍能报出 `type` 问题。

## 升级 / 安装

- 覆盖安装：解压后整体替换技能目录（`~/.cc-switch/skills/CCSwitch-operations`）即可，无需其它步骤。
- 如果你在 4.0.45 之前手工改过 Antigravity 的 `~/.gemini/config/config.json`，请改走 CCS 卡片——本技能不碰该文件（它含 Key，且 CCS 按整份文档校验）。
- 可选依赖不变：`pip install pyyaml`（只有 DSH 思考档位审计需要）。

## v1.9.0 Incremental (English)

Aligned with **CC Switch 4.0.45–4.0.48**: **19** managed apps, database schema **v31**. Also fixes a BOM-tolerance gap that could make audits silently pass.

- **[P0] Antigravity (agy) provider cards are switch-based since 4.0.45**, and this skill previously still described the old launch-time behavior. The selected third-party card now writes the Enterprise Gateway into `~/.gemini/config/config.json` (`gateway.url` / `apiKey` / `wireProtocol` / `customHeaders` / `modelOptions` / `enabled`) together with `models`, and both the `agy` CLI and the Antigravity desktop app read that file — **a directly launched `agy` uses the card too**. The official card clears the gateway block and returns agy to its own Google login, and the desktop app only reads the file at startup, so restart it after a switch. A card only counts as third-party live when `gateway.enabled` is true **and** `gateway.apiKey` is non-empty. Since 4.0.46 Antigravity also supports route / failover / aggregation (schema v30 rebuilt `proxy_config` with an `agy` row for exactly that).
- **[P0] Qoder CLI is the 19th managed app** (`qoder`, 4.0.48, schema v31). `mcp-upsert` / `skill-upsert` / `set-flags` / `prompt-set` accept `qoder`, and a missing column now says 4.0.48+ is required. Its global and cn editions are treated as one app: the data dir comes from the `qoderEdition` setting (`QODER_CONFIG_DIR`/`~/.qoder` or `QODERCN_CONFIG_DIR`/`~/.qoder-cn`) and falls back to the UI language, where a Chinese UI means the cn edition; `doctor` prints the resolved edition and directory.
- **[P1] A UTF-8 BOM no longer disables audits silently.** Several reads used plain `utf-8`, so a BOM turned `[mcp_servers.x]` into `[None]`, emptied the parsed MCP definitions, cut `type` findings from 1 to 0, and made `tomllib` fail outright. Every CCS-owned text file is now read as `utf-8-sig` (4.0.48 fixed the same class of bug inside CCS itself, #10295). Do not strip the BOM from a live config to "work around" it.
- Qoder providers live in JSONC that must keep its comments, and `type` / `protocol` / `authType` / `baseUrl` plus the provider id are validated as a whole document, so `provider-block` / `provider-env` / `provider-set-key` refuse qoder the same way they refuse CodeBuddy and ZCode.
- The docs now cover all of 4.0.45–4.0.48: the Antigravity gateway and `/agy` routing, cloud-sync encryption (4.0.47 `encryptionKey`, AES-256-GCM, **stored only on the local device and never carried by cloud sync**, unrecoverable if forgotten), the two Qoder editions, BOM handling, and the v30 `proxy_config` rebuild.
- Version baselines refreshed: SKILL.md, both READMEs and every reference now say CC Switch 4.0.48 / Codex 0.169 / schema v31, with v29 (4.0.44) and v30 (4.0.45–4.0.47) added to the historical ranges.

Tests: 5 new regression cases (**122** total) covering the Qoder flag/prompt/MCP/Skills chain, the version hint on an old schema, qoder provider-edit refusal, edition resolution (setting first, then UI language), and a BOM-prefixed config that still reports its `type` problem.

## Update / Install

- Replace the skill directory in place (`~/.cc-switch/skills/CCSwitch-operations`); no other step is needed.
- If you edited `~/.gemini/config/config.json` by hand before 4.0.45, go through the CCS card instead — this skill does not touch that file (it carries the key and CCS validates it as one document).
- Optional dependency unchanged: `pip install pyyaml` (only the DSH thinking-level audit uses it).
