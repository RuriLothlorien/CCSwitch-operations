# 十九大受管应用矩阵（CCS 4.0.62）

> **从 4.0.49 起每个应用都能在「设置 → 应用配置」里单独指定配置目录**，该设置**优先于应用自己的环境变量**（只展开开头 `~`，其余按字面路径）。本技能 v1.10.0 起所有路径解析都跟随该设置，`doctor` 会打印 `config dir overrides:` 一行列出所有已设置的目录。下面矩阵里写的环境变量 / 默认路径是**未设置覆盖时**的取值。

路径均使用可移植写法：`~` 在 Windows 上等同于 `%USERPROFILE%`；macOS/Linux 为 `$HOME`。

| 应用 | 模式 | 主要配置 | skills 目录 | prompts | MCP | 本地代理/故障转移 |
| --- | --- | --- | --- | --- | --- | --- |
| codex | 切换（直连/路由/聚合） | `~/.codex/config.toml` | `~/.codex/skills` | DB(prompts) | config.toml + mcp_servers + provider config 三处一致 | 支持；聚合无故障转移 |
| claude | 切换（直连/路由/聚合） | `~/.claude/settings.json` | `~/.claude/skills` | DB(prompts) | settings.json + provider env | 支持；聚合无故障转移 |
| claude-desktop | 切换（直连/路由/聚合，4.0.13+） | 1P `<roaming-app-data>\Claude\claude_desktop_config.json`；3P `<local-app-data>\Claude-3p\...` | 不走 CCS skill 同步（3P 手动 manifest） | DB(prompts) | 手动 JSON | 路由/聚合支持，无故障转移 |
| gemini | 切换（直连/路由） | `~/.gemini/` | `~/.gemini/skills` | DB(prompts) | provider config | 支持 |
| grokbuild | 切换（直连/路由） | `~/.grok/` | `~/.grok/skills` | DB(prompts) | provider config | 支持 |
| opencode | 累加 | `~/.config/opencode/` | `~/.config/opencode/skills` | DB(prompts) | provider config；MCP 在 `opencode.json` 的 `mcp` 下：**v2 原生写法是 `mcp.servers.<name>`**（`mcp.timeout` 是共享默认值，不是服务器），v1 是扁平的 `mcp.<name>`；同名时原生条目优先（4.0.53） | 无 |
| openclaw | 累加 | `~/.openclaw/openclaw.json` | `~/.openclaw/skills` | DB(prompts) | provider config | 无 |
| hermes | 累加 | hermes 配置目录 | hermes 配置目录/skills | DB(prompts) | provider config | 无 |
| pi | 累加 | `~/.pi/agent/models.json` | `~/.pi/agent/skills` | AGENTS.md / SYSTEM.md / APPEND_SYSTEM.md | `~/.pi/agent/mcp.json`（CCS 4.0+，`enabled_pi`；只写连接字段） | 无 |
| mcode | 累加 | `~/.minimax/config.yaml`（`custom_provider`） | `~/.minimax/skills` | `~/.minimax/AGENTS.md`（单条 ≤32 KiB） | `~/.minimax/mcp.json` | 无 |
| kimi | 累加 | `~/.kimi-code/config.toml`（`KIMI_CODE_HOME` 可覆盖） | `~/.kimi-code/skills` | `~/.kimi-code/AGENTS.md` | `~/.kimi-code/mcp.json`（stdio/HTTP/SSE，`enabled_kimi`） | 无 |
| agy | 切换（4.0.45 起；4.0.46 起支持路由/故障转移/聚合） | 第三方卡写 `~/.gemini/config/config.json` 的 `gateway`（url/apiKey/wireProtocol/customHeaders/modelOptions/enabled）+ `models` + `caCertPath`；官卡清网关回 agy 自己的 Google 登录；4.0.54 起第三方卡生效且无可见官方卡时自动补一张未绑定的官方卡「Antigravity」；`~/.gemini/antigravity-cli/settings.json` 一律不写 | `~/.gemini/config/skills`（**4.0.58 起恒为真实目录副本**，`skillSyncMethod` 不适用；根目录随 `agyConfigDir` 移动 → `<agy root>/config/skills`） | `~/.gemini/config/AGENTS.md` | `~/.gemini/config/mcp_config.json`（stdio/HTTP，无 SSE，`enabled_agy`） | 支持（4.0.46+，`proxy_config` 的 `agy` 行） |
| omp | 累加 | `~/.omp/agent` 或 profile 下的 `models.yml` / `config.yml` | `<omp agent>/skills`（存在即启用） | `<omp agent>/AGENTS.md` | `<omp agent>/mcp.json`（`enabled_omp`） | 无 |
| dsh | 累加 | CCS `dshConfigDir`、`DSH_HOME` 或 `~/.dsh`；profiles 下的 `cordis.patch.yml`、`.credentials.yaml` | `<dsh-home>/skills`（`enabled_dsh`） | `<dsh-home>/AGENTS.md` | web/desktop/headless/acp profile patches（stdio/HTTP，`enabled_dsh`） | 无 |
| copilot | 累加 | `COPILOT_HOME` 或 `~/.copilot`；BYOK 供应商在 `providers.json` | `<copilot-home>/skills`（`enabled_copilot`） | `<copilot-home>/copilot-instructions.md` | `<copilot-home>/mcp-config.json`（`enabled_copilot`） | 无；卡片永不进 CCS 路由 |
| workbuddy | 累加 | **两个版本共用一个应用**（4.0.52）：`workbuddyEdition` 为 `global` 时用 `~/.workbuddy-ai`（WorkBuddy AI），`cn` 时用 `~/.workbuddy`；未设置时按界面语言（中文 → `cn`）。目录优先级为 `workbuddyAiConfigDir`/`workbuddyConfigDir` → `WORKBUDDY_CONFIG_DIR` → 版本默认目录。供应商平铺在 `models.json` | `<workbuddy-home>/skills`（`enabled_workbuddy`） | 账号目录下的 `MEMORY.md`（`user-<uid>-<scope>`） | `<workbuddy-home>/mcp.json`（`enabled_workbuddy`） | 无 |
| codebuddy | 累加（4.0.41+） | `CODEBUDDY_CONFIG_DIR` 或 `~/.codebuddy`；供应商在 `models.json`（**必须严格 JSON**，带注释或尾逗号会被整份忽略），`custom-local:` 前缀；桌面版与 CLI 共用一套 | `<codebuddy-home>/skills`（`enabled_codebuddy`） | `<codebuddy-home>/CODEBUDDY.md` | `<codebuddy-home>/.mcp.json`（回退 `mcp.json`、`.codebuddy.json`，只读一个、不合并；`enabled_codebuddy`） | 无 |
| zcode | 累加（4.0.44+） | 设置目录或 `~/.zcode`；供应商在 `v2/provider_config.json`（`config.modelConfigRules` + `providerOrder`），**CCS 不写 `v2/config.json` 的 provider 字段** | `<zcode-home>/skills`（`enabled_zcode`） | `<zcode-home>/AGENTS.md` | `<zcode-home>/cli/config.json` 顶层 `mcp.servers`（`type: stdio/sse/http`；`apps.zcode` 是唯一开关） | 无 |
| qoder | 累加（4.0.48+） | 按**版本**解析：国际版 `QODER_CONFIG_DIR` 或 `~/.qoder`，国内版 `QODERCN_CONFIG_DIR` 或 `~/.qoder-cn`（设置 `qoderEdition`，未选过按界面语言，中文即国内版）；供应商在 `<data-dir>/settings.json` 的 `providers`（JSONC 保注释），默认模型 `model.name`（`auto` = 官方自动选模） | `<data-dir>/skills`（`enabled_qoder`；`settings.json` 的 `skills.disabled` + `skillOverrides` 也能停用目录仍在的 skill） | `<data-dir>/AGENTS.md` | 同一 `settings.json` 顶层 `mcpServers`（transport 字段含 `transport`/`cwd`） | 无 |

## 模式说明

- **切换模式**（claude / codex / gemini / claude-desktop / grokbuild）：只把当前供应商写入 live 配置，切换供应商会重写对应配置文件。
- **累加模式**（opencode / openclaw / hermes / pi / mcode / kimi / omp / dsh / copilot / workbuddy）：多个供应商共存于原生配置，供应商“启用”等于其配置键存在于原生文件。
- **Antigravity CLI（4.0.45 起）**：已改成普通的全局切换应用。选中的第三方卡直接把 Enterprise Gateway 写进 `~/.gemini/config/config.json`，`agy` CLI 与 Antigravity 桌面版都读这份文件，所以**直接运行 `agy` 也会用这张卡**；官卡清掉网关块，agy 回到自己的 Google 登录。桌面版只在启动时读文件，切换后要重启。只有当 `gateway.enabled` 为 true **且** `gateway.apiKey` 非空时才算第三方卡生效。4.0.54 起：第三方网关生效且没有可见官方卡时，CCS 自动补一张未绑定本地登录的官方卡「Antigravity」（切过去即清网关）；网关期间额度只显示缓存的 5 分钟内结果，不再查 Google。4.0.61 起路由/聚合模式下拒绝切换账号（提示先退出该模式）；直连切换账号会一并切到目标账号的官方卡（必要时补建未绑定原生登录卡）并清网关，当前卡跟随实际登录账号对齐。
- **Qoder CLI**：国际版与国内版是**同一个受管应用**，各自独立的数据、账号与 skills 目录，CCS 只写设备上选中的那一个；切换版本时由设置保存重新投影，不搬配置。
- **聚合（Stack）模式**（CCS 4.0；4.0.13 起支持 claude / codex / claude-desktop）：多家供应商的模型一起出现在客户端模型选择器里，经本地路由按所选模型分发，不提供故障转移；成员和模式状态在设备本地 `~/.cc-switch/live-state.json`，Claude Code 的发布模型在 `providers.meta.stackModels`。内部状态值 `proxy` 在界面和 `doctor` 中显示为 `route`。4.0.61 起 Claude Code 聚合支持 haiku/sonnet/opus/fable 四档分别绑定成员 provider+model（`live-state.json` 的 `stack.roleBindings`），未绑定档位回退默认路由供应商的模型。

## 各应用要点

- **Pi**：CCS 绝不读写 `~/.pi/agent/auth.json`、`defaultProvider`、`defaultModel`；Skills 按“存在即启用”，CCS 不覆盖/删除同名但非它所有的 skill；CCS 4.0 起 MCP 同步到 `~/.pi/agent/mcp.json`（`enabled_pi`，只写连接字段，关同步=停用不删条目）。
- **Claude Desktop**：4.0.13 起可直接使用直连/路由/聚合三种模式；需要模型映射的卡不能直连，路由和聚合都要求 CC Switch 保持运行。Desktop 只在启动时读取配置，切换模式、路由目标或聚合成员后必须重启 Desktop。3P 的 MCP/Skills 仍不由 CCS 同步：MCP 手写 3P config，skills 走 `manifest.json`（`syncManaged:false`）+ `cc-switch-managed.json` 手动同步。
- **Codex**：官方/内置 MCP（如 `openaiDeveloperDocs`）在 `mcp_servers` 表中没有行属正常，不要补录。4.0.25+ 的 `[agents].max_threads` 是客户端全局键并跨供应商保留，应写在 live `config.toml`，不要放进 provider card。Codex 0.167+ 按 provider id 分会话组；直连模式未统一历史时，官方/第三方切换后另一组只读。路由/聚合可保留在 `openai` 桶；统一历史或暂停官方登录会使用 `custom`。`disable_response_storage` 已废弃，不可再加入卡片或 live。CCS 4.0.27+ 把自有 `model_catalog_json` 写成绝对路径，但 4.0.29 起若桌面版开了「在 WSL 中运行 Codex」（`[desktop] runCodexInWindowsSubsystemForLinux = true`），则改回裸文件名——`C:\...` 在 Linux Codex 里是相对路径，启动会报 `os error 2`（#9375）；WSL/UNC 配置目录同理。
- **Kimi Code（4.0.19+，`kimi`）**：CLI 与桌面版共享 `~/.kimi-code`；多供应商共存，默认模型和子代理引用的供应商不能移除。供应商在 DB 中是结构化 `{provider, models}`，不是本技能 provider-* 命令支持的 TOML/env 形态。
- **Antigravity（4.0.18+，`agy`）**：`~/.gemini/config` 可能和 Antigravity IDE 共用；修改 MCP/Skills/提示词前确认影响范围。SSE MCP 不支持，应该桥接到 stdio 或流式 HTTP。**4.0.45 起供应商是切换式的**：第三方卡写 `config.json` 的 `gateway` / `models` / `caCertPath`，官卡清网关；网关与 Google 登录互斥。非当前 Key 卡仍可“打开终端”：CCS 会清掉所有已导出的 `AGY_LLM_GATEWAY_*` 变量（它们会逐字段覆盖文件），并带专属 `--gemini_dir` 启动，该目录里只有 `config/config.json` 是真文件、其余都链回共享目录。卡片的 Key 保存在该文件里，provider-* 命令因此拒绝编辑 agy 供应商。**4.0.58 起同步到 agy 的 skills 恒为真实目录副本**（agy 1.5.29+ 拒绝指向 `~/.gemini/config/skills` 边界之外的链接，Windows 还跳过 NTFS reparse point）：无视 `skillSyncMethod` 一律复制，CCS 启动时会把旧版自己建的链接换成副本（用户自建外链跳过）；`doctor` 在该目录存在时打印 `agy_skills:` 行并告警仍为链接的条目。**4.0.61 起**：路由/聚合模式下切换官方账号会被拒绝（提示先退出该模式）；直连切换账号会一并选择目标账号的官方卡（没有则补建未绑定原生登录卡）并清网关，当前卡随实际登录账号对齐。
- **Oh My Pi（4.0.20+，`omp`）**：agent 目录可能是默认目录或 `OMP_PROFILE`/`PI_PROFILE` 选中的 profile，也受 `PI_CONFIG_DIR`、`PI_CODING_AGENT_DIR` 和 CCS 目录覆盖影响。供应商是 `models.yml`，可能含 anchors/tags/flow YAML；provider-* 命令必须拒绝。
- **DeepSeek Harness（4.0.22+，`dsh`）**：数据根优先使用 CCS 4.0.26+ 的 `dshConfigDir`，其次 `DSH_HOME`，最后 `~/.dsh`。Web/Desktop/已初始化的 headless/acp 共用同一供应商和 MCP 集合；每个 profile 分别写 `cordis.patch.yml`，凭据只在 `.credentials.yaml`。模型输入只写 `text`/`image`，其他模态会被过滤；headless 使用存放的 Key 时会自动恢复 credentials store，但保留用户显式配置。使用 `dsh-provider-get/set/remove`，不要直接写 YAML 或 DB。
- **GitHub Copilot CLI（4.0.29+，`copilot`）**：数据目录按 `COPILOT_HOME` → `~/.copilot` 解析，`providers.json` 可用 `COPILOT_PROVIDERS_CONFIG` 指向别处。一张 BYOK 卡＝一个供应商条目＋它自己的模型，靠卡片 id 关联；`/model` 里显示为 `<卡片id>/<模型>`。CCS 只动属于自己的条目，其他条目与顺序原样保留；写入前按 Copilot 规则校验整份文档，因为写坏会让 Copilot 完全起不来。官方登录卡不写任何文件。这些卡是累加的，**永远不经过 CCS 本地路由**，provider-* 命令必须拒绝。打开终端时 CCS 会清掉 `COPILOT_PROVIDER_*` 环境变量——只要进程环境里有 `COPILOT_PROVIDER_BASE_URL`，Copilot 就不再读 `providers.json`。
- **Tencent WorkBuddy（4.0.31+，`workbuddy`）**：数据目录按 `WORKBUDDY_CONFIG_DIR` → `~/.workbuddy` 解析。供应商被**平铺**成 `models.json` 里一条条模型（每条自带 url/apiKey，无供应商层级），用 `ccSwitchProviderId` 标记归属；菜单显示为 `名称:模型ID`，同一模型 ID 只能属于一张卡。只支持 OpenAI Chat Completions 格式。官方卡只绑定授权中心账号，不写 `models.json`；WorkBuddy 自己加的模型和连接器管理的 MCP 条目原样保留。**切换账号前必须完全退出 WorkBuddy（含托盘/菜单栏）**，否则它会把当前登录写回去。全局提示词写账号目录（`user-<uid>-<scope>`，缺省 scope 为 `personal`，已登出时为数据根）下的 `MEMORY.md`，不是 `AGENTS.md`。会话可列举但终端不能恢复；provider-* 命令必须拒绝。
- **MiniMax Code（mcode，3.20.4+）**：数据目录按 `MINIMAX_DATA_DIR` → `MAVIS_DATA_DIR` → `~/.minimax` 解析；默认模型、登录、云端功能与会话删除都归 MiniMax 自己，CCS 不参与本地代理、故障转移、托盘、通用配置与 Profiles。MCP/Skills 对 mcode 默认关闭（`enabled_mcode=0`），手动打开前 CCS 不写 `~/.minimax`；供应商是 YAML `custom_provider` 条目（本技能不支持编辑，请走 CCS 界面），本技能只管理它的提示词、Skills 与 MCP 启用标志。

## 插件页（CCS 4.0.36+；4.0.40 起含 Antigravity）

「插件」页面只覆盖下列 7 个应用，其余应用（含 CodeBuddy、ZCode、Qoder）没有插件概念，不要试图给它们写插件条目：

| 应用 | 安装/启用/更新/卸载 | 插件市场（`[marketplaces]`） |
| --- | --- | --- |
| claude | 支持 | 支持 |
| codex | 支持 | 支持 |
| grokbuild | 支持 | 支持 |
| mcode | 支持 | 不支持 |
| openclaw | 支持 | 不支持 |
| pi | 支持 | 不支持 |
| agy | 支持（4.0.40+） | 不支持 |

- **只改 `enabled`**：停用/启用插件**只改**该应用配置里 `[plugins."<插件>@<市场>"]` 的 `enabled` 布尔值，该表其余字段、同文件其它表与注释逐字节保留。插件市场写在 `[marketplaces.<市场>]` 里（含 `source_type`、`source` 等字段，本地源形如 `source = '\\?\C:\...'`）。
- **`[plugins]` 与 `[marketplaces]` 属于 live 段**：它们只应存在于 live `config.toml`，绝不能出现在供应商卡的 `settings_config.config` 里；反过来，**任何 repair 都不得把它们从 live 配置中删除**（`repair --mode live-only` 因此只允许 `--target provider`）。
- 本技能不提供插件增删命令：插件属于 CCS 界面管理的结构化数据，直接改库会与 `[plugins.*]` 的 live 状态脱节。需要核对一致性时用 `doctor --audit`。
- **4.0.39 起不再给没装的应用建空目录**（`~/.codex`、`~/.grok` 等）；只装 Codex 桌面版时改用桌面版自带 CLI 判定，不再误报「未安装」。所以「目录存在」不再等于「应用在用 CCS 管的插件」。

## 技能仓库（CCS 4.0.34+）

- 支持站点：`github.com`、`gitlab.com`、`codeberg.org`（Gitea）、自建 Gitea/Forgejo 实例；**只支持 https**，地址必须是可直接下载压缩包的仓库。
- 归属记录：`skill_repos.host`（v27，默认 `github.com`）与 `skills.repo_host`（v27，可空，**`NULL` 按 `github.com` 读**）；同一个 `owner/name` 只能登记在一个站点下。
- 非公开仓库（4.0.36+）：访问令牌存在**系统凭据管理器**，不写数据库、不随云同步；本技能不读、不写、不搬运该令牌。
- 手工刷新 repo 技能时用 `skill-upsert --repo-host <host>` 写入归属，避免默认成 `github.com` 把条目指错站点。
