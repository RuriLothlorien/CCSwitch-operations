# CC Switch 架构速查

## 数据库 `<cc-home>/cc-switch.db`（CCS 4.0.48–4.0.62 = schema v31；4.0.45–4.0.47 = v30；4.0.44 = v29；4.0.41–4.0.43 = v28；4.0.34–4.0.40 = v27；4.0.31–4.0.33 = v26；4.0.29–4.0.30 = v25；4.0.22–4.0.28 = v24；4.0.20–4.0.21 = v23；4.0.19 = v22；4.0.18 = v21；4.0.16–4.0.17 = v20；CCS 3.20.4 = v19；3.20.1–3.20.3 = v18；3.20.0 = v17）

> **4.0.40 起主库为 WAL 模式**（`journal_mode=wal`，另有 `cc-switch.db-wal` / `-shm`）。直接 `copy` 主库会丢掉还在 `-wal` 里的提交：实测字节拷贝读到 `user_version=27`、skills 24 列，而实际库是 v31、27 列。备份一律走 `snapshot` / 自动 repair 备份（内部 `sqlite3.Connection.backup()`，与 CCS 自己的 `rusqlite::backup::Backup` 一致）。
>
> **4.0.58 起 v31 还含“无版本号”的懒补列**：每次打开库幂等补 `proxy_request_logs.reasoning_effort`、`proxy_request_logs.pricing_tier`、`session_log_sync.reasoning_effort_synced`，`user_version` 仍为 31（4.0.48–4.0.62 均仍是 v31，也不会拒绝）。三张都是 CCS 自管用量表，本技能不读写；判断 schema 不能只看版本号。实测本地库已有这三列。

`cc-home` 解析顺序：`CC_SWITCH_HOME` 环境变量 → `~/.cc-switch`。

### 手工维护的表

| 表 | 作用 | 关键列 |
| --- | --- | --- |
| providers | 各应用下的供应商 | app_type(19 个应用), settings_config(JSON：`config` TOML / `env` / `modelCatalog`；mcode `name/kind/enabled/api/options/models`；kimi `provider/models`；agy `env` + `gateway`；qoder `provider`；omp `models.yml` 卡片；dsh `api/options/models` 卡片；copilot `{provider, models, reasoningEffort}`；workbuddy 模型条目；codebuddy `custom-local:` 模型条目；zcode `config.modelConfigRules` + `providerOrder`), provider_type, is_current, meta |
| prompts | 全局提示词 | app_type(codex/claude/claude-desktop/gemini/grokbuild/opencode/openclaw/hermes/pi/mcode/kimi/agy/omp/dsh/copilot/workbuddy/codebuddy/zcode/qoder；Claude Desktop 不支持), name(`全局`), content, enabled |
| skills | skill 管理 | id(`local:<name>`), name, directory, repo_owner/repo_name/repo_branch/readme_url, **repo_host（v27，`NULL` 按 `github.com` 读）**, enabled_codex/claude/gemini/opencode/hermes/grokbuild/mcode/agy/kimi/dsh/copilot/workbuddy/codebuddy/zcode/qoder, installed_at, content_hash；Pi/OMP 按存在判定，v24 新增 `enabled_dsh`、v25 `enabled_copilot`、v26 `enabled_workbuddy`、v27 `repo_host`、v28 `enabled_codebuddy`、v29 `enabled_zcode`、v31 `enabled_qoder` |
| mcp_servers | MCP 面板 | id(slug), name, server_config(JSON), description, tags, enabled_codex/claude/gemini/opencode/hermes/grokbuild/mcode/pi/agy/kimi/omp/dsh/copilot/workbuddy/codebuddy/zcode/qoder（v31 `enabled_qoder`、v23 `enabled_omp`、v24 `enabled_dsh`、v25 `enabled_copilot`、v26 `enabled_workbuddy`、v28 `enabled_codebuddy`、v29 `enabled_zcode`、v31 `enabled_qoder`）。只放用户自建/CCS 管理的服务器 |
| settings | 通用配置 | key(common_config_codex/common_config_claude/claude_desktop_gateway_token/official_providers_seeded/...), value |

> `providers.meta` 是 CCS 写入的 camelCase JSON（`commonConfigEnabled`、`stackModels`、`provider_type`、`usage_script`、`billingMultiplier`、`peakPricing` 等）。4.0.59 新增可选布尔 `peakPricing`（DeepSeek 峰谷计价开关；缺省=按上游地址判断；V4 起 Flash/Pro 按请求开始时间分档；CCS 写入，本技能只读不造）。任何改写 meta 的代码都必须整份 JSON 读→改单键→写回，保留未知键。

### CCS 自管表（不要手改）

`model_pricing`、`profiles`、`provider_endpoints`、`provider_health`、`proxy_config`、`proxy_live_backup`、`proxy_request_logs`（4.0.58 `reasoning_effort`/`pricing_tier`）、`session_log_sync`（v18 字节游标/尾部指纹；v24 `parser_state`；4.0.58 `reasoning_effort_synced`）、`session_usage_dedup`（v17）、`skill_repos`（v27 新增 `host`，默认 `github.com`，可为 `gitlab.com`/`codeberg.org`/自建 Gitea/Forgejo；只支持公开或非公开 https 仓库，且同一个 `owner/name` 只能落在一个站点）、`stream_check_logs`、`usage_daily_rollups` —— 用量、代理、故障转移、Profile、repo skill 安装都在这里，改坏会被 CCS 回写或导致面板异常。非公开仓库的访问令牌存在系统凭据管理器里（不写库、不随云同步），不要尝试从数据库读取或搬运。

## settings.json（`<cc-home>/settings.json`）

- `currentProviderCodex` / `currentProviderClaude` / `currentProviderClaudeDesktop`（启用 Gemini 后还有 `currentProviderGemini`）——`ccs_db.py` 从这里 + `providers.is_current` 动态解析供应商 ID。
- `skillSyncMethod`: `auto`（默认，优先 symlink、失败回退 copy）/ `symlink` / `copy`；`skillStorageLocation`: `cc_switch`（默认，源在 `<cc-home>/skills`）/ `unified`。**4.0.58 起 `skillSyncMethod` 对 Antigravity 不再生效**：agy skills 恒按真实目录复制（见下文 Skills 目录与 Antigravity 条目）。
- 其他：`visibleApps`、`enableLocalProxy`、`enableFailoverToggle`、`preserveCodexOfficialAuthOnSwitch`、`codexQuotaProtection`、`codexProxyWithoutOfficialLogin`、`unifyCodexSessionHistory`、`unifyCodexMigrateExisting`、`codexStackClassicTools`、`enableClaudePluginIntegration`、`preferredTerminal` 等。4.0.15 会在读取到截断/BOM/尾部损坏时先备份 `settings.json.broken-<time>.bak`，再尽力保留可解析字段；`doctor` 对无法解析的文件给出告警。
- `codexQuotaProtection` 在 4.0.28 改为默认开启一次：若 `localMigrations.codexQuotaProtectionDefaultOnV1` 不存在，运行时使用 `enabled=true`，即使旧 `settings.json` 仍写着 false；下一次保存才把迁移标记和值写入磁盘。`doctor` 显示运行时有效值。
- `dshConfigDir`：DeepSeek Harness 主目录覆盖（4.0.26+，也可填 WSL/UNC 路径）。解析顺序是 CCS 设置 → `DSH_HOME` → `~/.dsh`；本技能的 `--dsh-home` 是对全部三者的显式覆盖。
- `privacyFilter`（4.0.30+，默认关闭）：仅在**路由/聚合**转发前替换邮箱、手机号、身份证、银行卡、IPv4（回环除外）与 API Key/Token/私钥，直连与工具结果（默认）不处理；占位符不可逆，会让按原文定位的编辑对不上。
- 4.0.32 新增「自动下载更新」与「IP 检测」均为 UI/设备级设置，不进备份，也不影响技能写入。
- 4.0.36 起新增插件页（最初 6 个应用，4.0.40 加入 Antigravity 共 7 个），对 Codex 只改 `[plugins."<plugin>@<marketplace>"]` 的 `enabled`，配置里其余内容与注释不动；插件市场 `[marketplaces.*]` 由该页维护，属 live 段落，**不得**被当成“混入供应商卡的多余段落”清理。

## 生效链路

- **Codex config.toml** ← CCS 从当前 codex provider 的 `settings_config.config` 文本生成。直接改 config.toml 后，必须同步改 provider 的 config 文本，否则 CCS 下次切换供应商会回写覆盖。
- **Claude Code settings.json** ← claude provider 的 `settings_config.env`；共享设置直接保存在 live `settings.json`，4.0 已不再从 `common_config_claude` 合并。
- **Kimi Code**：数据目录是 `KIMI_CODE_HOME` 或 `~/.kimi-code`；供应商和模型都在 `config.toml`，DB 卡片保存结构化 `{provider, models}`。MCP → `mcp.json`，Skills → `skills/`，Prompt → `AGENTS.md`。供应商为累加模式，不走本地代理或聚合。
- **Antigravity CLI**：共享定制目录是 `~/.gemini/config`（MCP `mcp_config.json`、Skills `skills/`、Prompt `AGENTS.md`）。4.0.45 起供应商是**切换式**的：第三方卡的 `gateway` 直接写进 `~/.gemini/config/config.json`（企业网关 url/apiKey/wireProtocol/customHeaders/modelOptions/enabled + 该卡 `models` + 可选 `caCertPath`），`agy` CLI 与 Antigravity 桌面版都读它；官卡清网关回 agy 自己的 Google 登录（两者互斥）；桌面版只在启动时读，切换后要重启。非当前 Key 卡的「打开终端」：先清掉导出的 `AGY_LLM_GATEWAY_*` 再带独立的 `--gemini_dir` 启动，其中只有 `config/config.json` 是真文件，其余链回共享 config。4.0.54 起：第三方网关生效且没有可见官方卡时 CCS 自动补一张未绑定账号的「Antigravity」官方卡；网关生效期间额度不查 Google（5 分钟内复用上次结果，否则提示切回官方卡）。4.0.61 起路由/聚合模式下拒绝切换 Antigravity 账号（提示先退出该模式）；直连切换会一并切到目标账号的官方卡（没有匹配的未绑定官方卡时补建原生登录卡）并清网关，当前卡跟随实际登录账号对齐。agy 根目录 = 设置 `agyConfigDir`（末尾为 `antigravity-cli`/`antigravity`/`config` 时回退到其上级）或 `~/.gemini`。
- **Oh My Pi**：agent 目录默认 `~/.omp/agent`，命名 profile 为 `~/.omp/profiles/<name>/agent`；CCS 读写 `models.yml`/`models.yaml`、`mcp.json`、Skills、`AGENTS.md`。YAML 可含 anchors/tags/flow 写法时必须由原生编辑器处理，不能做通用 provider 文本替换。
- **DeepSeek Harness**：数据根按 `settings.json:dshConfigDir` → `DSH_HOME` → `~/.dsh` 解析；供应商/MCP 写入 web、desktop 和已存在的 headless/acp profile 的 `cordis.patch.yml`，API Key 引用指向 `.credentials.yaml`。模型输入只允许 `text`/`image`，其他值会被过滤，避免整张供应商卡失效。已存在的 headless profile 在凭据存放于 `.credentials.yaml` 时会补 `credentials: disabled:false` 条目；用户显式配置优先。`dsh-provider-*` 以事务方式同步 DB、所有 profile 和凭据；home 级 `llm-pi-ai` 覆盖会阻止写入。
- **Claude Desktop 3P**：`<local-app-data>\Claude-3p\claude_desktop_config.json`（MCP/偏好）+ `configLibrary\...157210.json`（网关/模型/toolSearchEnabled）。CCS 4.0.13 起自动维护直连/路由/聚合所需的配置，但 Claude Desktop 仍不在 CCS 的 MCP 同步矩阵中；3P Skills 继续按 manifest 手动同步。
- **Claude Desktop 1P**：`<roaming-app-data>\Claude\claude_desktop_config.json`。
- **模型目录**：`~/.codex/cc-switch-model-catalog.json`（CCS 从供应商模板生成，切换时重建）。3.20 的目录支持逐模型思考档位；`model_catalog_json` 指针只在缺失或已是 CCS 自有文件名时才被认领。**DeepSeek 直连（4.0.58 起）**：`base_url` 在 `deepseek.com` 且上游格式为原生 Responses 的卡，CCS 改用内置的 DeepSeek 官方 Codex 配置脚本 v1.7.0 目录——`deepseek-flash` 为 `supports_search_tool: true` + `tool_mode: "code_mode_only"`（按需加载 MCP 工具恢复）、新指令模板、上下文 1048576；`deepseek-v4-pro` 仍 `supports_search_tool: false`。旧结论「DeepSeek 模板需保持 `supports_search_tool:false`」只适用于 4.0.58 之前的 CCS，或非 `deepseek.com` 的主机/中转（它们仍套经典模板，工具仍被延迟隐藏）。目录由 CCS 生成，不要手改；切走再切回即重建。**Gemini Native 上游（4.0.62 起）**的 Codex 目录改设 `supports_search_tool: true`（代理把 `tool_search`/`tool_search_call`/`tool_search_output` 转成标准 function 声明；Anthropic 上游仍为 `false`）。
- **Codex 3.20.1+ config-only 切换**：第三方密钥写进 `[model_providers.*]` 表的 `experimental_bearer_token`（属正常形态），`auth.json` 仅存官方 ChatGPT 登录；“非接管切换时保留官方登录”关闭时切换第三方会删除 `auth.json`（3.20.2 只修了接管路径，3.20.3 直切行为不变）。
- **Codex 缺 `model_provider` 的接管路由（3.20.3）**：接管把缺失的选择器视为内置 `openai`，先把代理地址写进顶层 `openai_base_url`，再由 `prepare` 的规范化步骤改写为 `[model_providers.cc-switch(-N)]`：`model_provider` 指向该表，表内为 `name` + `base_url` + `wire_api = "responses"` + `PROXY_MANAGED` bearer；用户已占用的 `cc-switch` 表名不会被覆盖（顺延 `cc-switch-2`…）。直切仍按 provider 卡的 `settings_config.config` 原样落盘。
- **统一 Codex 会话历史注入**：开启 `unifyCodexSessionHistory` 时，官方卡的 live 配置会注入 `[model_providers.custom]`（`name="OpenAI"`、`requires_openai_auth=true`、`supports_websockets=true`、`wire_api="responses"`）；只有形态完全匹配时才会被剥离，第三方/用户自定义的同名 `custom` 表原样保留。4.0.62 起官方卡的 `supports_websockets` 还可来自卡内显式偏好（默认视为 true）；保存当前使用的 Codex 卡时，官方卡保留全部模型字段（含已选的 `/model` 与思考强度），第三方卡只保留 `*reasoning_effort` 字段——切走/云同步/进出代理仍会清空，旧版已丢的选择不恢复。
- **Codex `requires_openai_auth`（3.20.2）**：代理托管 OAuth 卡（`providers.meta.provider_type` = `xai_oauth` / `github_copilot`）的活跃表被强制为 `false`（令牌由本地代理逐请求注入）；接管写入会按 Codex 观察到的登录状态覆盖该标志（`file` 跟随 auth.json、`ephemeral` 记未登录、`keyring`/`auto` 保留原值）；**Codex OAuth 例外**——官方登录即其凭据。
- **Codex 密钥存储（3.20.1+，3.20.4 修复清空缺陷）**：DB 侧规范位置是 `providers.settings_config.auth.OPENAI_API_KEY`，live 侧是 `[model_providers.<id>].experimental_bearer_token`；3.20.4 之前编辑/切走可能把 auth 清空（#7434），已在 3.20.4 修复但旧值不恢复。本技能 `check --strict` / `doctor --audit` 报告“auth 为空但 provider 表仍有 token”的可恢复形态，`repair --target provider --mode codex-key --apply` 从 provider 表回填（官方卡与代理托管 OAuth 卡跳过）。
- **GitHub Copilot CLI（4.0.29+，`copilot`）**：累加模式，但**永不经过 CCS 本地路由/聚合**。BYOK 供应商写在 `<COPILOT_HOME>/providers.json`（`COPILOT_PROVIDERS_CONFIG` 可改路径），卡片 id 同时是供应商名和 `/model` 前缀；模型不允许引用不存在的供应商，写入前整份校验。MCP → `mcp-config.json`（`mcpServers`，选项另存 `copilot-mcp-options.json`），Skills → `skills/`，提示词 → `copilot-instructions.md`，会话 → `session-state/<id>/`。进程环境里存在 `COPILOT_PROVIDER_BASE_URL` 时 Copilot 完全忽略 `providers.json`，CCS 打开终端时会清掉 `COPILOT_PROVIDER_*`。
- **Tencent WorkBuddy（4.0.31+，`workbuddy`）**：累加模式，仅 OpenAI Chat Completions。数据目录 `WORKBUDDY_CONFIG_DIR` 或 `~/.workbuddy`；供应商被平铺成 `models.json` 的模型条目（`{models:[{id,name,vendor,url,apiKey}], availableModels:[...]}`），`ccSwitchProviderId` 标记 CCS 归属，`vendor/url/apiKey/api` 从供应商层复制到每条；模型 id 兼作查找键、上游模型名与菜单标签后半段，只能属于一张卡。MCP → `mcp.json`，Skills → `skills/`，提示词 → 账号目录 `user-<uid>-<scope>` 下的 `MEMORY.md`（桌面端设了 `CODEBUDDY_DISABLE_SYSTEM_REMINDER_MD=1`，不注入 `CODEBUDDY.md`；每次最多 4000 字）。官方卡只还原授权账号登录文件，从不写 `models.json`。**切账号前必须完全退出 WorkBuddy。**
- **MiniMax Code（3.20.4，`mcode`）**：累加模式；供应商是 `~/.minimax/config.yaml` 里的 `custom_provider` 条目（DB `settings_config` 为 JSON：`name/kind/enabled/api/options/models`）；MCP ↔ `~/.minimax/mcp.json`；Skills → `~/.minimax/skills/`；提示词 → `~/.minimax/AGENTS.md`（单条 ≤32 KiB，UTF-8 字节）。数据目录按 `MINIMAX_DATA_DIR` → `MAVIS_DATA_DIR` → `~/.minimax` 解析。CCS 不参与它的本地代理接管、故障转移、托盘、通用配置与 Profiles；默认模型、登录与会话删除也归 MiniMax 自己。
- **三种模式（4.0）**：每个支持代理的应用处于 **直连 / 路由 / 聚合（Stack）** 之一。聚合从 4.0.13 起支持 Claude Code、Codex 与 Claude Desktop：把多家供应商的模型发布进客户端模型列表，按模型经本地路由分发，无故障转移；状态在设备本地 `~/.cc-switch/live-state.json`（**不在 `CC_SWITCH_HOME` 下、不同步**），Claude Code 各家的发布模型在 `providers.meta.stackModels`。文件里的内部枚举是 `direct/proxy`，聚合由 `stack.enabled` 表示；CCS 界面和本技能 `doctor` 把 `proxy` 显示为 `route`。4.0.61 起 Claude Code 聚合可把 haiku/sonnet/opus/fable 各档分别绑定到成员 provider+model，存在同一 `live-state.json` 的 `stack.roleBindings`；未绑定档位回退到档位默认（Opus → 默认路由供应商首个模型；Haiku/Sonnet/Fable → 默认供应商自己的模型映射，无映射取首个模型）。
- **配置写入（4.0 重写，4.0.27 软链接修复）**：切供应商只替换地址/Key/模型等关键字段，其余 live 内容（顶层键、`[plugins]`/`[projects]`、`[mcp_servers.*]`、注释、标记）逐字节保留；供应商编辑器的“切换后预览”由 `editor_view` 投影生成，不再做整文 parse→stringify。配置文件是文件软链接时，4.0.27 会写链接目标并保留链接；本技能的 DSH/修复写入遵循同一规则。
- **Codex 全局键（4.0.25+）**：`[agents].max_threads` 属于客户端全局设置，保存到 live `config.toml` 并跨供应商切换保留，不属于 provider card；不要用 `provider-set-key agents.max_threads` 写入卡片。
- **Codex 模型目录指针（4.0.27）**：CCS 自有 `model_catalog_json` 在原生本地配置目录中写绝对路径，避免新版 Codex 在重读自定义权限时拒绝裸文件名；WSL/UNC 配置目录继续使用裸文件名。`check --strict` 会报告原生目录中的相对形态。
- **Codex 0.167 会话分组与路由（4.0.28）**：会话按 provider id 分桶。直连模式未统一历史时，官方（内置 `openai`）与第三方（`custom`）互相切换后，另一组只读。路由/聚合在有 ChatGPT 登录且未开统一历史时，可把第三方路由保留在 `openai` 桶：live 不写 `model_provider`，而写顶层 `openai_base_url` 指向 CCS 本地路由，凭据由路由替换。统一历史开启、暂停官方登录、无 ChatGPT 登录或供应商需要 client-only 设置时仍使用 `custom` 表。
- **暂停官方登录（4.0.28）**：`codexProxyWithoutOfficialLogin=true` 仅对路由/聚合生效，写入 `requires_openai_auth=false` 的 custom 表，官方登录仍保留在 `auth.json`；关闭或从直连切回后需要彻底重启 Codex。
- **Codex 0.167 废弃键**：`disable_response_storage` 不再被识别。CCS 4.0.28 不再投影该键，并在下次 live 写入时删除旧行；本技能 `check --strict` 检测、`repair --mode codex-0167` 清理。
- **通用配置片段（4.0 移除）**：`settings.common_config_*` 与 `providers.meta.common_config_enabled` 只是升级遗留，4.0 不再读取；共享设置应直接写在客户端 live 配置里。
- **Pi MCP（4.0）**：Pi 1.0 内置 MCP，配置在 `~/.pi/agent/mcp.json`（`enabled_pi`）；只写连接字段，关同步=停用不删条目。
- **Antigravity 网关（4.0.45）**：第三方卡写 `~/.gemini/config/config.json` 顶层 `gateway`（`url`/`apiKey`/`wireProtocol`/`customHeaders`/`modelOptions`/`enabled`）+ `models` + `caCertPath`；官卡清掉 `gateway`。CLI 与桌面版都读这份文件，桌面版仅启动时读，切换后需重启。该文件含 Key，CCS 按 0600 写并按整份文档校验。
- **`proxy_config` 重建（4.0.45 / v30）**：加 `agy` 一行以支持 Antigravity 的路由与故障转移（`/agy` 前缀）；`app_type` 的 CHECK 只认 claude/codex/gemini/grokbuild/agy。该表由 CCS 自管，不要手改。
- **云同步加密（4.0.47）**：`settings.json` 里 WebDAV/S3 子对象新增 `encryptionKey`（camelCase，AES-256-GCM，留空不加密）。密钥只存在本地、**不随云同步**，换设备读不到、忘了无法找回。
- **Codex 会话压缩（4.0.7）**：开关直接改 `config.toml`，写入 `[features] local_thread_store_compression = true`；Codex 启动时把 7 天以上没动过的会话压成同名 `.jsonl.zst`（CCS 不另存该设置；直接读 `.jsonl` 的第三方工具可能读不到压缩会话）。
- **恢复 `.db` 备份（3.20 行为变化）**：恢复后会按新库**重写所有受管应用的 live 配置（Pi 除外）**，而旧版只改数据库——恢复后仍需复核 MCP 三处一致。

## 受管应用（CCS 4.0.62 共 19 个）与 Skills 目录

见 references/apps.md 的完整矩阵。

## Skills 目录

- 源：`<cc-home>/skills/<name>`（`skillStorageLocation=cc_switch`，默认）或 `~/.agents/skills/<name>`（`skillStorageLocation=unified`）。**以 `settings.json` 为准**：`doctor` 会打印 `skills_dir: … source=settings.json:<值>`，`skill-upsert` 也从同一处读源目录；不要假定一律在 `<cc-home>/skills`。
- 各受管应用：`~/.<app>/skills/<name>`，形态由 `skillSyncMethod` 决定（`auto` 优先 symlink、失败或已有普通目录时回退 copy；`symlink` 恒为链接；`copy` 恒为复制）。**例外（4.0.58+）：Antigravity 恒为真实目录副本**——`agy` 1.5.29+ 读链接前先解析并拒绝指向 `~/.gemini/config/skills` 之外的条目（`Matches hardcoded system protection boundary rule`），Windows 上还跳过 NTFS reparse point，表现为「列表看得到、打开失败」；CCS 对 agy 无视 `skillSyncMethod` 一律 copy，并在启动时把旧版自己建的链接（仅已启用到 agy 的 skill）换成副本，用户自建外链跳过。agy skills 目录按 `<agy root>/config/skills` 解析（`agyConfigDir` 覆盖根 `~/.gemini`）；该目录存在时 `doctor` 打印 `agy_skills:` 行并列出仍为链接的条目。
- `skills.content_hash` 按完整目录计算：相对路径排序，忽略隐藏文件、`__pycache__/` 与 `*.pyc`。仅运行 Skill 生成 Python 字节码不应造成“可更新”假阳性。
- GitHub Copilot CLI：`<COPILOT_HOME>/skills/<name>`（`COPILOT_HOME` 或 `~/.copilot`）
- Tencent WorkBuddy：`<workbuddy-home>/skills/<name>`。数据目录按 **4.0.52 的版本模型**解析：`workbuddyAiConfigDir`/`workbuddyConfigDir` → `WORKBUDDY_CONFIG_DIR` → `~/.workbuddy-ai`（`workbuddyEdition=global`）或 `~/.workbuddy`（`cn`，也是未设置时的中文界面默认）。两个版本用的是**不同的数据目录**，解析错就读错文件。
- CodeBuddy（4.0.53 起界面显示为 **CodeBuddy CLI**，应用键与目录不变）：`<codebuddy-home>/skills/<name>`。数据目录按 `codebuddyConfigDir` → `CODEBUDDY_CONFIG_DIR` → `~/.codebuddy`。
- 任何应用的配置目录都可以被 4.0.49+ 的设置 `*ConfigDir` 覆盖，且**优先于该应用的环境变量**；`doctor` 的 `config dir overrides:` 行是核对真相的唯一入口。
- ZCode：`<ZCODE_HOME>/skills/<name>`（设置里的目录 → `~/.zcode`，没有 `ZCODE_HOME` 环境变量）
- Qoder CLI：`<data-dir>/skills/<name>`，data-dir 按版本取 `QODER_CONFIG_DIR`/`~/.qoder`（国际版）或 `QODERCN_CONFIG_DIR`/`~/.qoder-cn`（国内版）；版本来自设置 `qoderEdition`，未选过按界面语言（中文→国内版）。Qoder 还能用 `settings.json` 的 `skills.disabled` + `skillOverrides` 停用目录仍在的 skill，CCS 启用时会清掉该标记
- MiniMax Code：`~/.minimax/skills/<name>`（数据目录按 `MINIMAX_DATA_DIR` → `MAVIS_DATA_DIR` → `~/.minimax` 解析；Pi 式归属检查，不动非 CCS 所有的同名 skill）
- Claude Desktop 3P：`<local-app-data>\Claude-3p\local-agent-mode-sessions\skills-plugin\{org}\{account}\skills\<name>`（Junction）+ manifest.json 条目（`creatorType:"user"`, `syncManaged:false`, `enabled:true`）+ `cc-switch-managed.json`（管理标记）
