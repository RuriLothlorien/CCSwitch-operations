# v1.11.0 增量更新

对齐 **CC Switch 4.0.54–4.0.59**：受管应用仍是 **19 个**，数据库 schema 仍是 **v31**（自 4.0.48 起就没有再迁移）。本版更新文档里已过时的旧结论，并把 Antigravity 技能目录的形态检查加进 `doctor`。

## 需要立刻知道的变更

- **【P0】Antigravity 的 skills 必须是真实目录副本（4.0.58+）**：`agy` 1.5.29+ 读链接前会先解析，并拒绝指向 `~/.gemini/config/skills` 之外的条目（报 `Matches hardcoded system protection boundary rule`），Windows 上还跳过 NTFS reparse point——表现为「列表看得到、打开失败」。CCS 现在无视 `skillSyncMethod`，对所有平台一律按 copy 同步 Antigravity，并在启动时把旧版自己建的链接（仅已启用到 agy 的 skill）换成真实目录副本。**不要再手工把 skill 软链进 `~/.gemini/config/skills`**；`doctor` 在该目录存在时会打印 `agy_skills:` 行，列出条目数、链接数与来源，并告警仍为链接的条目及其目标。目录按 `agyConfigDir`（末尾为 `antigravity-cli`/`antigravity`/`config` 时回退到上级）或 `~/.gemini` 解析为 `<agy 根>/config/skills`。
- **【P0】DeepSeek 直连的 Codex 模型目录改用官方脚本 v1.7.0（4.0.58+）**：`base_url` 在 `deepseek.com` 且为原生 Responses 的卡，`deepseek-flash` 恢复为 `supports_search_tool: true` + `tool_mode: "code_mode_only"`（按需加载 MCP 工具恢复，新指令模板，上下文 1048576）；`deepseek-v4-pro` 仍为 `supports_search_tool: false`。文档里「DeepSeek 模板必须保持 false 来规避工具不可见」的旧结论只适用于 4.0.58 之前的 CCS 或非官方主机/中转。切走再切回即重建目录，**不要手改**生成的 `cc-switch-model-catalog.json`。
- **【P1】Antigravity 第三方网关生效时自动补官方卡（4.0.54+）**：有第三方 agy 卡但没有可见官方卡时，CCS 自动补一张未绑定账号的官方卡「Antigravity」，切过去即清网关、回到 Google 登录。网关生效期间额度不查 Google：5 分钟内复用缓存结果，否则提示切回官方卡。
- **【P1】`providers.meta.peakPricing`（4.0.59）**：DeepSeek 峰谷计价的开关，可选布尔，缺省按上游地址判断（V4 起 Flash/Pro，按请求开始时间分档）。这是 CCS 写入的字段，本技能只读不造；帮助脚本改写 `meta` 时整份 JSON 读→改单键→写回，`peakPricing`、`commonConfigEnabled`、`stackModels`、`usage_script` 及未知键都会保留（新增回归用例锁住）。
- **【P1】v31 里还有「无版本号」的懒补列（4.0.58+）**：打开库时幂等补 `proxy_request_logs.reasoning_effort`、`proxy_request_logs.pricing_tier`、`session_log_sync.reasoning_effort_synced`，`user_version` 仍为 31——旧版 CCS 4.0.48–4.0.57 也不会拒绝。三张都是 CCS 自管用量表，本技能不读写；判断 schema 不能只看版本号。

## 其他

- **Codex 0.177 不再认 `model_supports_reasoning_summaries`（4.0.54+）**：此前 CCS 开终端时经 `-c` 传它，会让 Codex 以 `unknown configuration field` 退出；4.0.54 已停止传递。不要把这个键写进供应商卡或 live config。
- **预设换新只影响新建卡**：Kimi For Coding 的 `k3`/`k3-256k` → `k3.1-pro`/`k3.1-pro-highspeed`（4.0.57），阶跃 Step Plan 的 `step-5-preview` → `step-5`（4.0.58 后 12-18 下线，4.0.59 预设更新）；**存量卡保留旧快照**，需要手动改模型 ID。
- **4.0.54–4.0.59 的其余行为**已按主题写入 `SKILL.md`、`references/architecture.md`、`references/apps.md`、`references/migration.md` 与 `references/pitfalls.md`：Codex 登录过期改按令牌有效期、网页搜索自动关闭名单重核、Gemini Native 上游（Codex / Grok Build）、Claude Code 移除两个 Tool Search 开关、`ENABLE_TOOL_SEARCH=false` 聚合生效、中转 502/假 422 修复、含中文引号的合法 TOML 不再被改写等。
- 版本基线与 README（中/英）同步到 **4.0.59**。

## 测试

新增 3 个回归用例（合计 **131** 个，全部通过）：

1. `agy` 根目录/技能目录解析跟随 `agyConfigDir`（含 `~` 展开、子目录回退、空白值回退默认）；
2. 该目录不存在时 `doctor` 不输出 `agy_skills:`；存在时打印条目数/链接数/来源，出现 symlink 或 Windows junction 时告警并列出目标，移除链接后恢复；
3. `providers.meta` 未知键保留：`set_common_config_enabled` 与 `provider-set-key` 之后 `peakPricing`、`stackModels`、`usage_script` 等键原样保留。

## 升级 / 安装（Update / Install）

- 覆盖安装：解压 zip 后整体替换技能目录（`~/.cc-switch/skills/CCSwitch-operations`）即可，无需其它步骤；已有技能可通过 CC Switch 的更新或一键导入重新安装。
- 升级后建议跑一次 `python scripts/ccs_db.py doctor`：用过 Antigravity 的话看 `agy_skills:` 行；若仍显示链接条目，启动一次 CCS 4.0.58+ 让它自动换成真实目录副本，或手动把链接替换成目录副本。
- 可选依赖不变：`pip install pyyaml`（只有 DSH 思考档位审计需要）；Python 3.11+ 推荐。

## v1.11.0 Incremental (English)

Aligned with **CC Switch 4.0.54–4.0.59**: still **19** managed apps and still database schema **v31** (unchanged since 4.0.48). This release corrects outdated guidance and adds an Antigravity skills-directory form check to `doctor`.

- **【P0】Antigravity skills must be real directory copies (4.0.58+)**: `agy` 1.5.29+ resolves a link first and refuses any entry pointing outside `~/.gemini/config/skills` ("Matches hardcoded system protection boundary rule"); on Windows it skips NTFS reparse points as well, so the skill lists but cannot be opened. CC Switch now ignores `skillSyncMethod` and always copies Antigravity skills on every platform, and at startup replaces links it once created (only skills enabled for agy) with real directory copies. Do not hand-link a skill into the agy skills directory. When that directory exists, `doctor` prints `agy_skills:` with the entry count, link count and source, and warns about every entry that is still link-like (listing its target). The directory is `<agy root>/config/skills`, where the root is `agyConfigDir` (a trailing `antigravity-cli` / `antigravity` / `config` steps back to its parent) or `~/.gemini`.
- **【P0】DeepSeek direct Codex catalogs follow the official script v1.7.0 (4.0.58+)**: for a native Responses card whose base URL is on `deepseek.com`, `deepseek-flash` regains `supports_search_tool: true` + `tool_mode: "code_mode_only"` (on-demand MCP tool loading restored, new instruction template, 1,048,576 context) while `deepseek-v4-pro` keeps `supports_search_tool: false`. The older advice "keep DeepSeek's catalog at false so tools are not hidden" now applies only to pre-4.0.58 CCS or non-official hosts/relays. Switch away and back to rebuild the catalog; never hand-edit the generated `cc-switch-model-catalog.json`.
- **【P1】Antigravity official card is auto-added (4.0.54+)**: when a third-party agy card is active and no official card is visible, CCS creates an unbound official card "Antigravity"; switching to it clears the gateway and returns to Google login. While the gateway is active, quota is not queried from Google: the last result is reused for 5 minutes, otherwise CCS tells you to switch back to the official card.
- **【P1】`providers.meta.peakPricing` (4.0.59)**: the DeepSeek peak/off-peak pricing toggle, an optional boolean; absent means decide by upstream address (V4-and-later Flash/Pro, priced by request start time). It is CCS-written and this skill only reads it. When the helper updates `meta` it reads the whole JSON, sets its own key and writes it back, so `peakPricing`, `commonConfigEnabled`, `stackModels`, `usage_script` and unknown keys survive — now covered by a regression test.
- **【P1】v31 also contains "versionless" lazily added columns (4.0.58+)**: opening the database idempotently adds `proxy_request_logs.reasoning_effort`, `proxy_request_logs.pricing_tier` and `session_log_sync.reasoning_effort_synced` while `user_version` stays 31, so older CCS 4.0.48–4.0.57 still opens it. All three are CCS-internal usage tables this helper never writes; never judge the schema version by `user_version` alone.

### Other

- **Codex 0.177 no longer accepts `model_supports_reasoning_summaries` (4.0.54+)**: CCS used to pass it via `-c` when opening a terminal, making Codex exit with `unknown configuration field`; 4.0.54 stopped passing it. Do not add it to a provider card or live config.
- **Preset changes only affect new cards**: Kimi For Coding `k3`/`k3-256k` → `k3.1-pro`/`k3.1-pro-highspeed` (4.0.57), Step Plan `step-5-preview` → `step-5` (retired 12-18, preset updated in 4.0.59). Existing cards keep their snapshot — edit the model ID by hand.
- Remaining 4.0.54–4.0.59 behaviour is documented by topic in `SKILL.md`, `references/architecture.md`, `references/apps.md`, `references/migration.md` and `references/pitfalls.md`: Codex login expiry by token lifetime, the web-search-disable list re-check, Gemini Native upstreams for Codex / Grok Build, Claude Code's two Tool Search toggles removed, `ENABLE_TOOL_SEARCH=false` honoured in aggregation, 502 instead of a fake 422, valid TOML with Chinese curly quotes preserved, and more.
- Version baseline and both READMEs now state **4.0.59**.

### Tests

Three new regression cases (**131** total, all passing): `agy` root/skills directory resolution through `agyConfigDir` (`~` expansion, sub-directory step-back, blank fallback); `doctor` prints no `agy_skills:` line when the directory is absent, prints counts and source when present, warns on a symlink or Windows junction with its target, and clears the warning once removed; `providers.meta` unknown keys (`peakPricing`, `stackModels`, `usage_script`, ...) survive `set_common_config_enabled` and `provider-set-key`.

### Update / Install

Unzip the release asset and replace the skill directory (`~/.cc-switch/skills/CCSwitch-operations`); no other step is needed. Existing installs can also update via CC Switch or re-import. After upgrading, run `python scripts/ccs_db.py doctor` once — if you use Antigravity and `agy_skills:` still reports linked entries, start CCS 4.0.58+ once so it turns them into real directory copies (or replace the links with folder copies yourself). Optional dependency unchanged: `pip install pyyaml` (only the DSH reasoning-effort audit needs it); Python 3.11+ recommended.
