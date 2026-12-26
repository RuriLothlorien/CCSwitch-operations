# CCSwitch Operations

![License](https://img.shields.io/github/license/RuriLothlorien/CCSwitch-operations)
![Release](https://img.shields.io/github/v/release/RuriLothlorien/CCSwitch-operations)
![Python](https://img.shields.io/badge/Python-3.11%2B-blue)
![Stars](https://img.shields.io/github/stars/RuriLothlorien/CCSwitch-operations?style=social)

> [English](README.en.md) | 简体中文

可移植、可发布的 **CC Switch（CCS）** 操作技能：安全地维护全局提示词、Skills、MCP 服务器、供应商与 Codex 模型目录，覆盖 CCS 管理的十八个应用。

本包自包含：**没有安装脚本，也不依赖任何外部辅助脚本**。安装方式只有两种——把技能目录解压/复制到 agent 的 skills 目录，或在 CC Switch 中从 zip 导入。

如果这个技能对你有帮助，欢迎点个 Star ⭐。

> [!NOTE]
> **曾经的 3.20.x 手动编辑缺陷已在 CCS 4.0.4 修复（#6719 已关闭）**：3.20.0–3.20.3 的 Codex 供应商编辑页在零改动保存时可能重排 `config.toml`、剥离通用配置、写入 `type="stdio"` + 空 `command` 的坏块。4.0.4 起写入改为“只替换关键字段”，零改动保存与保存前逐字节一致。**已经写坏的条目不会自动恢复**：可在 MCP 面板把服务器关掉再打开一次重写，或用本技能的 `check --strict` / `repair` / `mcp-upsert` 修复。

> [!WARNING]
> **Codex 桌面版需要 `~/.codex/auth.json`**：CC Switch 3.20.1 起的 Codex 第三方切换是 config-only（密钥写进 `[model_providers.*]` 的 `experimental_bearer_token`），但部分 Codex 构建（尤其桌面版）以 `auth.json` 是否存在判定登录态——只写 token 并删除 `auth.json` 会让 Codex 回到默认登录页。3.20.2 只修了**接管**路径，**直切**第三方仍会删除 `auth.json`。请保留 `auth.json`，并在 CCS 设置中打开“非接管切换时保留官方登录”（`preserveCodexOfficialAuthOnSwitch=true`）。

> [!NOTE]
> **Codex 0.167+ 会话按供应商分组**：直连模式且未开启“统一 Codex 会话历史”时，官方与第三方会话位于不同组，切换后在另一组只能查看。需要双向续接时，使用路由/聚合模式，或在 CCS 设置中开启统一会话历史。`doctor` 会检查当前组合。

## 为什么需要这个技能？

CC Switch 的配置分散在数据库、`settings.json` 和多个应用的 live 配置文件里。手动维护的痛点是：位置多、容易忘，改完还要去 Codex、Claude Code、Claude Desktop、Gemini 等每个 agent 里**逐个确认**是否生效，稍不留神漏一处，下次切换供应商时配置就被覆盖、工具就失效。更麻烦的是，**AI 在自我维护时往往只顾自己的 agent 配置，不会顾及系统中安装的 CC Switch**——它自己写的 `config.toml` / `settings.json` 可能和 CCS 的管理状态冲突，下一次切换就被回写覆盖。更糟的是，**CCS 自己也可能误操作你的配置**——3.20.0–3.20.3 的 Codex 供应商编辑页曾在零改动保存时重排 `config.toml`、剥离通用配置、写入空命令 MCP 坏块（4.0.4 已修复，存量坏块仍需重同步或用本技能修复）。用户不应该费时费力地手动维护 CCS 与你的 agents 的一致性。

这个技能把“安全维护”沉淀成一套方法论和工具：

- **不用碰数据库**：`mcp-upsert`、`prompt-set`、`skill-upsert`、`provider-block`、`provider-env`、`set-flags` 覆盖日常操作，全部由工具代劳
- **按需维护，十八个 agent 都覆盖**：Codex、Claude Code、Claude Desktop、Gemini、Grok Build、OpenCode、OpenClaw、Hermes、Pi、MiniMax Code、Kimi Code、Antigravity CLI、Oh My Pi、DeepSeek Harness、GitHub Copilot CLI、腾讯 WorkBuddy、CodeBuddy、ZCode（智谱）的配置边界一次讲清；只改某一个 agent 或批量同步都可以，不用再逐个手工确认
- **先备份、后修改、再校验**：备份 → 停止 CCS → 修改 → 校验 → 重启 → 复核，照着流程走就不会漏
- **自动发现路径、跨平台**：支持 `CC_SWITCH_HOME` / `~/.cc-switch`，Windows / macOS / Linux 通用
- **中文内容安全**：UTF-8 安全读写，不再担心乱码
- **先看后改**：`doctor` / `check` 只读检查环境与配置健康度，动手前先看清现状
- **主动防御误操作**：`check --strict` / `doctor --audit` / `repair` 在写入前拦截异常、写入后校验、一键修复 CCS 造成的损坏

## 版本兼容

- 本技能基于 **CC Switch 4.0.62 / Codex 0.177**（数据库 schema v31）设计与测试。4.0.48–4.0.62 同样没有数据库版本迁移（4.0.58 起打开库会幂等补三列用量表列，不改 `user_version`；4.0.60–4.0.62 无新迁移）；4.0.30、4.0.32、4.0.33、4.0.35–4.0.40、4.0.42、4.0.43、4.0.46、4.0.47 没有数据库迁移；4.0.20 把 v22 升到 v23（MCP `enabled_omp`），4.0.22 把 v23 升到 v24（MCP/Skills `enabled_dsh` 与内部 `session_log_sync.parser_state`），4.0.29 把 v24 升到 v25（MCP/Skills `enabled_copilot`），4.0.31 把 v25 升到 v26（MCP/Skills `enabled_workbuddy`），4.0.34 把 v26 升到 v27（`skills.repo_host` 与 `skill_repos.host`），4.0.41 把 v27 升到 v28（MCP/Skills `enabled_codebuddy`），4.0.44 把 v28 升到 v29（MCP/Skills `enabled_zcode`），4.0.45 把 v29 升到 v30（重建 `proxy_config` 并加 `agy` 行，为 Antigravity 路由/故障转移准备），4.0.48 把 v30 升到 v31（MCP/Skills `enabled_qoder`）。迁移后旧版 CCS 会以“数据库版本过新”拒绝打开——升级前请保留自动备份。
- 历史库仍按列兼容读取：v17（3.20.0）、v18（3.20.1–3.20.3）、v19（3.20.4）、v20（4.0.16–4.0.17）、v21（4.0.18）、v22（4.0.19）、v23（4.0.20–4.0.21）、v24（4.0.22–4.0.28）、v25（4.0.29–4.0.30）、v26（4.0.31–4.0.33）、v27（4.0.34–4.0.40）、v28（4.0.41–4.0.43）、v29（4.0.44）、v30（4.0.45–4.0.47）；一旦升级到 v31，旧版 CCS 将无法直接打开数据库。v27 新增的两列无需回填，`NULL` 一律按 `github.com` 读取。
- CCS 4.0 行为变化：**通用配置片段功能已移除**（共享设置直接留在客户端配置文件里并跨切换保留；临时在客户端选的模型/推理强度，切走再切回会恢复为供应商设定值）；新增**聚合（Stack）模式**（Claude Code、Codex，以及 4.0.13 起的 Claude Desktop；按所选模型分发、不提供故障转移，状态在设备本地 `~/.cc-switch/live-state.json`，Claude Code 的发布模型在 `providers.meta.stackModels`）；配置写入改为“只替换关键字段”；MCP 支持 Pi（`~/.pi/agent/mcp.json`，v20 的 `enabled_pi`）；Codex 0.158+ 的 MCP `type` 字段问题已修（CCS 4.0 写入时剥离）；可选压缩 Codex 历史会话（写 `[features] local_thread_store_compression`）。
- **`common-config` 命令只适用于 CCS ≤ 3.20.4（schema ≤ v19）**；在 v20 上所有 `common-config` 子命令都会被明确拒绝并提示新做法：共享键写客户端 live 配置，供应商专属字段写卡片（`provider-block` / `provider-set-key` / `provider-env`）。
- mcode 需要 3.20.4+；Pi 需要 4.0+；Antigravity（`--enable-agy`）需要 4.0.18+；Kimi Code（`--enable-kimi`）需要 4.0.19+；Oh My Pi（`--enable-omp`）需要 4.0.20+；DeepSeek Harness（`--enable-dsh`）需要 4.0.22+；GitHub Copilot CLI（`--enable-copilot`）需要 4.0.29+（schema v25）；腾讯 WorkBuddy（`--enable-workbuddy`）需要 4.0.31+（schema v26）。DSH 的配置目录按 **CCS 设置 → `DSH_HOME` → `~/.dsh`** 解析，也可用 `--dsh-home` 显式指定；Copilot 数据目录按 `COPILOT_HOME` → `~/.copilot`、WorkBuddy 按 `WORKBUDDY_CONFIG_DIR` → `~/.workbuddy` 解析，`doctor` 会打印最终路径与来源。
- Kimi/OMP/mcode/Copilot/WorkBuddy 的结构化供应商、Agy 的启动终端供应商由 CCS 界面管理（Copilot 卡永不经过 CCS 路由；WorkBuddy 切换账号前须完全退出客户端）；DeepSeek Harness 使用专用的 `dsh-provider-get/set/remove`，会同时原子更新所有 profile、`.credentials.yaml` 和数据库，并兼容 4.0.24+ 的模型输入模态限制与 4.0.26+ 的 headless 凭据存储。
- 配置文件通过软链接维护时可以直接使用本技能：4.0.27 对齐后的写入会更新链接目标，不会把链接替换成普通文件。
- Codex 0.167 已移除 `disable_response_storage`。`check --strict` 会检测遗留行，`repair --mode codex-0167` 可从 live 配置或 provider 卡中清理；CCS 4.0.28 下次切换也会自动清掉 live 中的旧行。
- 4.0.28 的路由模式可能故意保留内置 `openai` 选择器并写 `openai_base_url` 指向 CCS 本地路由。这属于会话分组契约，不是旧的密钥误路由；本技能的 `codex-0149` 修复会识别并保持该形态。
- 3.20.x 遗留行为（Codex `model_provider` 缺省卡的接管路由、统一同步的子卡设置、代理重试/超时串写、Kimi/DeepSeek 预设等）与 4.0 的完整变化见 `references/migration.md`。
- **4.0.60–4.0.62 重点**：**Codex MCP 超时**（4.0.60）——`toolCallTimeoutMs` 不再原样写进 `[mcp_servers.*]`，正数按毫秒/1000.0 换算为原生 `tool_timeout_sec`（保留小数秒、原生优先、非法值丢弃）；本技能 v1.12.0 起 `check --strict` 能检出它，`repair --mode mcp-type` 会按同一规则换算/清理。**桌面版「重启应用」按钮**（4.0.60）：Codex / Claude Desktop / Antigravity 桌面版切换或保存生效后提示条出现重启按钮（默认有确认，设置里可恢复提示）。**Claude Code 聚合按思考档位绑定模型**（4.0.61）：haiku/sonnet/opus/fable 可分别指向成员 provider+model，状态在设备本地 `live-state.json` 的 `stack.roleBindings`。**Antigravity 切账号**（4.0.61）：路由/聚合模式下先退出再切；直连切换会同时切到目标官方卡并清网关。**Codex 保存当前卡**（4.0.62）：保留你已选的 `/model` 与思考强度（切走/云同步/进出代理仍清空），官方卡可存合法的 `[model_providers.custom] supports_websockets = false`；Gemini Native 上游的 Codex 目录改为 `supports_search_tool:true`。其他：Gemini 4 Argon 停用改用 `gemini-4-carbon`（旧卡手改）、Skills 页「文件缺失」记录可批量移除、skills.sh 上限 200、OpenCode Go/Zen 新地址、Opus/Sonnet 5.6 需 Claude Code ≥2.1.354。schema 仍为 v31。
- **4.0.54–4.0.59 重点**：**Antigravity 的 skills 要真实目录副本**（4.0.58）——agy 1.5.29+ 拒绝指向 `~/.gemini/config/skills` 之外的链接，CCS 现在无视 `skillSyncMethod` 一律复制，并在启动时把旧链接换成副本；本技能 v1.11.0 起 `doctor` 会在该目录存在时打印 `agy_skills:` 并告警仍为链接的条目。**DeepSeek 直连的 Codex 模型目录改用官方脚本 v1.7.0**（4.0.58）：`deepseek-flash` 恢复 `supports_search_tool:true` + `tool_mode:"code_mode_only"`、1M 上下文，`deepseek-v4-pro` 仍为 false，切走再切回即重建。**Antigravity 第三方网关生效且无可见官方卡时自动补一张官方卡「Antigravity」**（4.0.54），网关期间额度不查 Google（5 分钟缓存并提示切回官方卡）；**Codex 0.177 不再认 `model_supports_reasoning_summaries`**，CCS 开终端不再经 `-c` 传（4.0.54）。**DeepSeek 峰谷计价**（4.0.59）：开关是 `providers.meta.peakPricing`（CCS 写入，缺省按上游地址判断）。预设换新只影响新建卡：Kimi `k3`/`k3-256k` → `k3.1-pro`/`k3.1-pro-highspeed`（4.0.57）、阶跃 `step-5-preview` → `step-5`（4.0.59），存量卡需手动改模型 ID。
- **4.0.49–4.0.53 重点**：**每个应用都能单独指定配置目录**（4.0.49，设置里的目录**优先于该应用自己的环境变量**，只展开开头 `~`）——本技能 v1.10.0 起全部路径解析都跟随这个设置，否则会一边读旧目录一边被 CCS 写到新目录。**WorkBuddy 国际版与国内版合并为一个应用**（4.0.52），用 `workbuddyEdition` 区分 `~/.workbuddy-ai` 与 `~/.workbuddy`（未设置时按界面语言，中文即国内版）。**Codex 自管 MCP 不再被接管**（4.0.53）：`node_repl`、`computer-use` 由 Codex 自己按版本化运行时路径重写，本技能不再把它们报成漂移、也拒绝用 `mcp-upsert` 接管。**Codex 保留你自己起的 `model_provider` id**（4.0.53）：只有 CCS 自建的卡片写 `custom`，其他 id 原样写入且切走后保留那张表，否则 Codex 0.168+ 的旧会话会报 `modelProviderNotConfigured`。**`gcp` 与 Bedrock 一样是 Codex 内置供应商**（4.0.53 / Codex 0.177），本技能不再误报「缺 `[model_providers.gcp]` 表」。**OpenCode v2 的 MCP 在 `mcp.servers` 下**（4.0.53），`servers`/`timeout` 不是服务器。另：4.0.53 起每个官方账号一张卡（id 形如 `copilot-official-acct-…`，账号只在授权中心增删）、CodeBuddy 显示名改为 **CodeBuddy CLI**（应用键、目录、文件均不变）。
- **4.0.45–4.0.48 重点**：**Antigravity 供应商卡改成切换式**（4.0.45）——第三方卡把 Enterprise Gateway 写进 `~/.gemini/config/config.json`，`agy` CLI 与桌面版都读它，直接运行 `agy` 也用选中的卡；官方卡清掉网关回到 Google 登录。4.0.46 起 Antigravity 还支持路由/故障转移/聚合。**云同步支持加密**（4.0.47）：WebDAV/S3 的 `encryptionKey` 用 AES-256-GCM，密钥只存在本地、不随云同步。新增 **Qoder CLI**（4.0.48，schema v31），受管应用达到 19 个；国际版与国内版由设置 `qoderEdition` 决定（未选过按界面语言）。4.0.48 还修了带 UTF-8 BOM 的配置读取失败。
- **4.0.39–4.0.44 重点**：**数据库改用 WAL 模式**（4.0.40）——直接按文件拷贝 `cc-switch.db` 会丢掉还在 `-wal` 里的提交、副本退回旧 schema，本技能 v1.8.0 起改用 SQLite backup API 取快照；新增 **CodeBuddy**（4.0.41，schema v28）与 **ZCode**（4.0.44，schema v29）两个应用，受管应用达到 18 个；**Antigravity 账号全交给 agy 自己**（登录、续期、额度查询都在 agy 终端里）；插件页从 6 个应用扩到 7 个（加入 Antigravity）；备份新增总大小上限 `backup_max_total_mb`；skills 源目录跟随设置里的 `skillStorageLocation`（`unified` 时是 `~/.agents/skills`）。
- **v1.9.0 校验改进（不涉及 CCS 版本）**：所有 CCS 自有文本文件统一按 **UTF-8 BOM 兼容**读取，带 BOM 的配置不会再让结构性检查与 MCP 三方对比静默失效。
- **v1.8.1 校验改进（不涉及 CCS 版本）**：DeepSeek Harness 的思考档位审计改为**按真正的 YAML 规则解析**（此前靠字符串猜，会对手写的合法写法误报），并分「YAML 语法 / 字段规范 / 模型语义」三层检查，同时覆盖 `modelOverrides`；写操作遇到无法无损规范化的输入会**拒绝**而不是静默丢键，写前还会先校验候选结果。审计结论按**致命 / 告警**分开：致命才拦写入，告警只打印；`repair` 以只读建议模式运行，不会因为「有损坏」而拒绝修复。不可读的供应商/MCP 条目不再可能被覆盖或误启用；检查用的数据库连接改为**只读**打开；`doctor --audit` 的 MCP 三方对比从「只比名字」升级为**比定义**（命令、参数、URL、环境变量、启用状态）。
- **4.0.36–4.0.38 重点**：新增**插件页**（Claude Code、Codex、Grok Build、MiniMax Code、OpenClaw、Pi；前三者还能管插件市场 `[marketplaces]`，Codex 停用插件只改 `[plugins."<插件>@<市场>"]` 的 `enabled`）；技能仓库支持 **GitLab / Gitea / Forgejo** 与**非公开仓库**（令牌存系统凭据管理器、不随云同步）；**读不出来的供应商/MCP 条目会被原样保留**（不可编辑或启用、可单独删除、故障转移跳过）；**DeepSeek Harness 供应商全部消失的根因已修**（YAML 工具把思考档位 `off` 写成 `false` 导致 DSH 判定整段供应商无效，4.0.38 读写时都会纠正，`#9785`）。
- 操作前可运行 `python scripts/ccs_db.py doctor` 查看 schema、各应用当前模式（直连/路由/聚合）与关键安全告警。
- 其他版本可能略有差异，详见 `references/migration.md` 的官方版本行为变化。

## 功能特性

- 安全写入流程：备份 → 停止 CCS → 修改 → 校验 → 重启 → 复核。
- 面向中文内容安全的数据库辅助脚本（`scripts/ccs_db.py`），支持 UTF-8 文件与内联中文参数。
- 覆盖全部 18 个受管应用：codex、claude、claude-desktop、gemini、grokbuild、opencode、openclaw、hermes、pi、mcode、kimi、agy、omp、dsh、copilot、workbuddy、codebuddy、zcode。
- 跨平台：自动发现 `CC_SWITCH_HOME` / `~/.cc-switch`，文档同时给出 PowerShell 与 bash 示例。
- `doctor` 子命令输出解析到的路径、DSH/Copilot/WorkBuddy/CodeBuddy/ZCode 配置目录、数据库 schema 与 journal 模式、18 个应用及其供应商状态、MCP/Skills 标志列、skills 源目录（含来源）和当前模式；它还会提示状态文件损坏、Codex 官方登录保留开关、会话分组风险、暂停官方登录是否可用于当前模式、额度保护的最终有效状态、相对模型目录指针，以及 OMP 技能“存在即启用”的差异。

## 工作原理

CC Switch 的托管配置存放在 SQLite 数据库（`~/.cc-switch/cc-switch.db`）、`settings.json` 以及各应用的 live 配置文件中。本技能不做猜测：通过一个零依赖的 Python 辅助脚本（`scripts/ccs_db.py`）直接读写这些文件。

每次写入都遵循安全、可验证的流程：

1. **先备份**数据库与配置文件；数据库用 `snapshot`（SQLite 在线备份 API），不要直接复制文件。
2. **停止** CC Switch，避免其内存状态覆盖你的修改。
3. **通过 `ccs_db.py` 修改**（UTF-8 安全，中文内容不会被损坏）。
4. **校验** TOML/JSON 语法并扫描编码损坏。
5. **重启** CC Switch，并确认它没有回写覆盖你的更改。

### 安全性分析

- **完全本地运行**：只读写 `~/.cc-switch`（或 `CC_SWITCH_HOME`）下的数据库与配置文件；无网络请求、无遥测、无外部服务。
- **最小占用与权限**：除可选的 PyYAML（只服务于 DeepSeek Harness 的 YAML 审计）外只用 Python 标准库；不装 PyYAML 也能跑，相关审计会明确说明未执行。常规操作不需要管理员权限，不触碰系统目录。
- **写入默认安全**：备份 → 停止 CCS → 修改 → 校验 → 重启 → 复核，防止运行中的 CCS 用内存状态覆盖你的修改。
- **编码安全**：UTF-8 安全读写，中文内容不会被损坏成 `?`；`check` 会在改动前后扫描疑似乱码。
- **只读先行**：`doctor` 与 `check` 不会修改任何内容，动手前先看清环境。
- **密钥只留在本地**：通用命令不读取凭据；可选的 DSH 供应商命令只会把你提供的 Key 写入本地 `.credentials.yaml`，不回显、不上传，也不会发起网络请求。
- **透明可审计**：MIT 开源、无隐藏行为，完整源码就在本仓库；唯一可选的第三方依赖是 PyYAML，用途单一且缺失可降级。


## 仓库结构

```text
CCSwitch-operations/
├─ SKILL.md                    # 技能入口（frontmatter + 方法论）
├─ README.md                   # 中文说明（默认）
├─ README.en.md                # 英文说明
├─ LICENSE                     # MIT 许可证
├─ agents/openai.yaml          # OpenAI/Codex 的 UI 元数据
├─ assets/ccswitch-operations-banner.png  # 社交预览图（仅仓库内）
├─ references/
│  ├─ architecture.md          # 架构速查
│  ├─ apps.md                  # 十八大受管应用矩阵
│  ├─ operations.md            # 操作模板（PowerShell + bash）
│  ├─ pitfalls.md              # 已踩过的坑
│  ├─ migration.md             # 官方版本行为变化
│  ├─ examples/                # 示例 TOML/JSON/提示词
│  └─ incidents/               # 事故复盘（仅仓库内）
├─ scripts/
│  ├─ ccs_db.py                # 零依赖数据库辅助脚本（唯一运行时脚本）
│  └─ build-zip.py             # 手动打包 zip 的辅助脚本（仅仓库内）
└─ .github/workflows/release.yml  # Release 构建工作流（仅仓库内）
```

发布 zip 只包含技能运行所需内容：`SKILL.md`、`agents/`、`references/`、`scripts/ccs_db.py`、README 与 `LICENSE`。

## 安装

本技能的技术名称与调用名是 `ccswitch-operations`，由 `SKILL.md` frontmatter 提供；仓库、ZIP 顶层目录和界面展示仍使用更容易识别的 `CCSwitch-operations`。支持 `SKILL.md` 的 agent 应以 frontmatter 名称为准。

### Codex

把 `CCSwitch-operations` 文件夹复制或软链接到 `~/.codex/skills/`，然后新开一个 Codex 会话。

### Claude Code

把 `CCSwitch-operations` 文件夹复制或软链接到 `~/.claude/skills/`，然后重启 Claude Code。

### 其他 SKILL.md agent

把 `CCSwitch-operations` 文件夹放到对应 agent 的 skills 目录（例如 `~/.gemini/skills`、`~/.config/opencode/skills`、`~/.openclaw/skills`、`~/.pi/agent/skills`）。大多数 agent 从文件夹根目录的 `SKILL.md` 加载技能。

### DeepSeek Harness（DSH）

如果 CC Switch 已经创建了 `~/.dsh/skills/` 下的技能链接，不需要再通过技能中心导入；更新文件后重启 DSH 或新开会话即可。若使用目录导入，请选择包含多个 `<技能名>/SKILL.md` 的父级 `skills` 目录，不要直接选择这一个技能目录，否则根目录的 `README.md` 会被误当成缺少 frontmatter 的技能文件。

### CC Switch

使用 Release zip：在 CC Switch 中从 zip 导入/安装技能。zip 顶层为 `CCSwitch-operations/`，其根目录含 `SKILL.md`。

或用深链把它加入 CC Switch 的 Skill 仓库列表（已安装 CC Switch 时点击即可；之后在 CC Switch -> Skills -> Browse GitHub repos 中安装到你想用的应用）：

```text
ccswitch://v1/import?resource=skill&repo=RuriLothlorien/CCSwitch-operations&branch=main
```

## 使用

要求 **Python 3.11+**（自带 `tomllib`，推荐）；Python 3.8–3.10 需要先安装 [tomli](https://pypi.org/project/tomli/)。另有一个可选依赖 **PyYAML**（`pip install pyyaml`），只有 DeepSeek Harness 的 `reasoningEfforts` 审计会用到：它会按真正的 YAML 规则解析配置文件，而不是靠字符串猜。没装时相关命令会直说「这项审计没有执行」，其余功能照常工作，也不会退回猜字符串而产生误报。

```bash
# 查看环境（路径、schema、各应用供应商与当前模式：直连/路由/聚合）
python scripts/ccs_db.py doctor

# 安全校验
python scripts/ccs_db.py check
python scripts/ccs_db.py check --strict      # 结构安全（MCP 语义/标记/表头顺序/live-only/Codex 路由与密钥/MCP type）
python scripts/ccs_db.py doctor --audit      # 三处一致性审计 + 各应用模式

# 写操作会自动 preflight，审计范围按命令匹配：致命问题（表头错位、live-only 段落混进供应商卡等）
# 会拦截写入；告警（不可读条目、DSH 非法思考档位等）只打印不阻止。--force 放在子命令前可降级放行
python scripts/ccs_db.py repair --target config.toml --mode header-order   # dry-run
python scripts/ccs_db.py repair --target provider --mode codex-0149        # dry-run：迁移旧 openai_base_url 误路由
python scripts/ccs_db.py repair --target provider --mode codex-key         # dry-run：恢复被 CCS #7434 清空的 Codex 密钥
python scripts/ccs_db.py repair --target provider --mode mcp-type         # dry-run：清理 Codex 不接受的 MCP 键（含 toolCallTimeoutMs 换算）
python scripts/ccs_db.py repair --target config.toml --mode codex-catalog-path  # dry-run：修正 CCS 自有模型目录指针
python scripts/ccs_db.py repair --target config.toml --mode codex-0167  # dry-run：移除 Codex 0.167 废弃键

# 示例（完整命令见 references/operations.md）
python scripts/ccs_db.py mcp-upsert --name my-server --config-file server_config.json --enable-codex --enable-claude
python scripts/ccs_db.py mcp-upsert --name my-server --config-file server_config.json --enable-pi   # Pi 1.0（CCS 4.0+）
python scripts/ccs_db.py mcp-upsert --name my-server --config-file server_config.json --enable-agy --enable-kimi  # CCS 4.0.19+
python scripts/ccs_db.py mcp-upsert --name my-server --config-file server_config.json --enable-omp --enable-dsh    # CCS 4.0.28+
python scripts/ccs_db.py dsh-provider-get --provider-id <id>
python scripts/ccs_db.py dsh-provider-set --provider-id <id> --config-file dsh-provider.json --apply
python scripts/ccs_db.py dsh-provider-remove --provider-id <id> --apply
python scripts/ccs_db.py prompt-set --app-type codex --content-file prompt.txt
python scripts/ccs_db.py prompt-set --app-type mcode --content-file mcode-prompt.txt  # MiniMax Code（≤32 KiB）
python scripts/ccs_db.py skill-upsert --name my-skill --description "我的技能" --enable-codex
python scripts/ccs_db.py set-flags --table skills --name my-skill --mcode 1
```

设置 `CC_SWITCH_HOME` 环境变量可覆盖 CC Switch 主目录（默认 `~/.cc-switch`）。

> CCS 4.0 已移除“通用配置片段”，因此 `common-config` 子命令只在 schema ≤ v19（CCS ≤ 3.20.4）上可用；v20 上会被明确拒绝并提示把共享键写进客户端 live 配置。

## 构建 zip

如需手动打包为可分发的 zip（例如导入 CC Switch 或手动分享）：

```bash
python scripts/build-zip.py --version 1.10.0
```

输出：`dist/CCSwitch-operations-v1.10.0.zip`。

## 文档

- `references/architecture.md` — 架构速查（表结构、生效链路）
- `references/apps.md` — 十八大受管应用矩阵
- `references/operations.md` — 操作命令模板（PowerShell + bash）
- `references/pitfalls.md` — 已踩过的坑
- `references/migration.md` — 官方版本行为变化
- `references/examples/` — 示例 TOML/JSON/提示词文件

## License

MIT — 见 [LICENSE](LICENSE)。
