# 官方版本行为变化

只记录 CC Switch 官方版本带来的行为变化；不包含任何用户/环境相关说明。

## 4.0（正式版 4.0.4，2026-10-06；含 4.0.5–4.0.53 修复）

- **数据库迁移 v19 → v20**：`mcp_servers` 新增 `enabled_pi`（MCP 同步到 Pi 1.0）。首次启动自动迁移并尝试备份到 `<cc-home>/backups/`；运行过 4.0 后 3.x 会以“数据库版本过新”拒绝打开。
- **配置写入重写（#6719 修复）**：供应商编辑页保存只替换地址、Key、模型等关键字段，其余内容（顶层键、`[plugins]`/`[projects]`/`[mcp_servers.*]`、注释、`# >>> … <<<` 标记）逐字节保留；零改动保存与保存前逐字节一致；不再剥离/合并通用配置；url-only 远程 MCP 不再写成空 `command`，Codex 的 `[mcp_servers.*]` 不再写 `type`。**已损坏的存量条目不会自动修**：在 MCP 面板把服务器关掉再打开重写，或用本技能 `check --strict` / `repair` / `mcp-upsert`。
- **通用配置片段功能移除**：共享设置直接留在客户端配置文件里并跨切换保留；DB 里旧的 `common_config_*` 与 `providers.meta.common_config_enabled` 成为惰性遗留（升级时会把片段合并进各供应商配置，记录在 `common_config_legacy_migrated_v1`）。临时在客户端选的模型/推理强度，切走再切回会恢复为供应商设定值。
- **三种模式：直连 / 路由 / 聚合（Stack）**：聚合把多家供应商的模型发布到同一个客户端模型列表并按所选模型分发；4.0.13 起支持 Claude Code、Codex 与 Claude Desktop，需要本地路由，**无故障转移**；状态在设备本地 `~/.cc-switch/live-state.json`（不跟随 `CC_SWITCH_HOME`、不同步），Claude Code 各家的发布模型在 `providers.meta.stackModels`。Claude Code 需 ≥2.1.243；Codex 聚合列表变化需重启（Claude Code 立即生效）；同会话换模型会重建提示词缓存，首轮更贵。Claude Desktop 只在启动时读配置，换模式、路由目标或成员后必须重启。跨供应商子 agent 在 4.0.13+ 使用 `settings.json: codexStackClassicTools`（默认 true）。
- **MCP**：可同步到 8 个应用（新增 Pi 1.0，`~/.pi/agent/mcp.json`）；只写连接字段，关同步=在目标里停用而不删条目；SSE 传输、名称含特殊字符的服务器会提示不支持。Codex 0.158+ 不接受 `[mcp_servers.*]` 里的 `type`（4.0 写入时剥离；卡片/面板里的 `type` 在 4.0 下是惰性遗留）。
- **Codex**：4.0.5 起可用 GitHub Copilot 账号（需开路由，按模型自动选择 Responses/Chat，也可在「上游格式」手选）；4.0.7 起可开关会话压缩（写 `config.toml` 的 `[features] local_thread_store_compression = true`，7 天以上会话压成 `.jsonl.zst`，第三方直接读 raw `.jsonl` 的工具可能读不到）；切换账号或模式会提示重启 Codex 后台服务。
- **其他**：Claude Code 新增「关闭 auto mode 服务端检查」快捷开关（新建第三方卡默认勾选）；Skills 支持一键全部更新；提示词 8 个应用同页管理；备份总览；预设更新只影响新建卡；移除的设置：供应商成本倍率、连通性检查高级设置、Claude 的 Teammates 与最大强度（已写入配置的变量不会被删除）。
- **4.0.9–4.0.12**：本地路由新增 WSL2 可用的「连接地址」；深链支持 `apiFormat`、Pi 供应商和受校验的 `iconUrl`，可执行/可展开值会被拒绝；应用页可安装、升级、卸载并处理多个安装；新增本地 Ollama / LM Studio / llama.cpp / vLLM 供应商，发往回环地址的请求绕过代理；后台会话扫描降为每 10 分钟、打开用量页会立即扫描。schema 始终为 v20。
- **4.0.13**：Claude Desktop 获得直连/路由/聚合模式和对应模式面板；Codex 新增自动审批模型、provider 卡内 `[agents] default_subagent_model` / `default_subagent_reasoning_effort`，聚合页可单独选择子代理模型；保存 Codex 配置时能识别双引号、单引号及带空格的 `[model_providers.*]` 表头；GPT 系列自动补全窗口封顶 272K，1M 模型预设默认声明。schema 仍为 v20。
- **4.0.14**：用量面板的币种、侧栏指标、请求日志列可配置；Skills 仓库压缩包上限提升到 512 MiB；Claude Desktop 的 1M 模型只显示一行；schema 仍为 v20。
- **4.0.15**：Windows 上 `settings.json` 改为原子替换，并可从 BOM、尾部垃圾或截断内容中恢复；损坏原文件保留为 `settings.json.broken-<time>.bak`。此前已被重置的设置不会找回。修复路由会话识别、Codex 坏工具调用历史、DeepSeek 工具历史、WebDAV/S3 慢速传输和 WSL Hermes 会话读取；schema 仍为 v20。
- **4.0.16**：托盘快捷面板；Codex 正常路由的退出/进入会保留登录，不再反复丢失 ChatGPT 登录；自定义 GPT 窗口可作用于同名官方模型，272K 限制只用于借用原厂数据的窗口；Chat 上游并行工具结果、Claude 5.5 模型 ID 和若干供应商标识问题修复。schema 仍为 v20。
- **4.0.17**：修复过期路由登录回填、Windows 路由端口继承、并发多选 MCP 写覆盖、url-only MCP 在 Hermes/OpenCode 被写成空命令，以及 TOML 字符串内部弯引号被改写。schema 仍为 v20。
- **4.0.18**：新增第 11 个应用 **Antigravity CLI（`agy`）**；schema v20→v21，MCP/Skills 增加 `enabled_agy`。供应商卡只对 CCS 启动的终端生效；MCP/Skills/Prompt 使用 `~/.gemini/config`，MCP 支持 stdio 和流式 HTTP，不支持 SSE。macOS 授权中心可管理多个 Antigravity 账号。
- **4.0.19**：新增第 12 个应用 **Kimi Code（`kimi`）**；schema v21→v22，MCP/Skills 增加 `enabled_kimi`。CLI 与桌面版共享 `~/.kimi-code`，供应商为累加模式；MCP → `mcp.json`、Skills → `skills/`、Prompt → `AGENTS.md`。Kimi 官方账号支持多账号；供应商结构是 `{provider, models}`。
- **4.0.20**：新增第 13 个应用 **Oh My Pi（`omp`）**；schema v22→v23，仅 MCP 增加 `enabled_omp`，Skills 按原生目录存在与否判定。供应商是 `models.yml`，MCP → `mcp.json`，Skills/Prompt 在 agent 目录；支持命名 profile 和目录覆盖。Skills 下载补 User-Agent，Kimi 子代理和 Antigravity 子代理用量修复。
- **4.0.21**：Claude 多官方订阅账号通过独立 `CLAUDE_CONFIG_DIR` 管理，令牌仍由 Claude Code 保存；Codex MCP 不再写入其他客户端的 `timeout` / `autoApprove`，旧 live 值需清理；Codex 路由地址改为按 `model_provider` 选中表解析。
- **4.0.22**：新增第 14 个应用 **DeepSeek Harness（`dsh`）**；schema v23→v24，MCP/Skills 增加 `enabled_dsh`，`session_log_sync` 增加内部 `parser_state`。供应商/MCP 分布在 web/desktop/headless/acp profile patch，凭据存 `.credentials.yaml`；Oh My Pi 用量开始统计；Codex `[[skills.config]]` 数组表误写修复。
- **4.0.23**：Kimi/MiniMax/OMP 供应商编辑器改为原生文件格式；Claude 路由思考档位扩展到更多 OpenAI/Gemini 模型；Antigravity/MiniMax 用量增加耗时和首字时间；供应商表单互相覆盖、轻量模式窗口、DeepSeek Harness 链接 profile 编辑等问题修复。schema 仍为 v24。
- **4.0.24**：DSH 的模型输入模态只保留 `text`/`image`，避免 `pdf` 等值让供应商配置整体失效；GPT-5.6+ 的 Sol/Terra/Luna/Astra 模型保留 `max` 思考档位；Codex Chat 供应商重新开启思考等级后能正常发送档位。无 schema 迁移。
- **4.0.25**：MCP 页面新增实际连通性测试；Codex `[agents].max_threads` 作为客户端全局设置写入 live 并跨供应商保留；本地路由拒绝带浏览器来源标记的请求。MCP 连通性不是数据库结构一致性，`doctor --audit` 不会启动未知 MCP 进程；Windows 终端优先使用已安装的 PowerShell 7。无 schema 迁移。
- **4.0.26**：DSH 新增配置目录（`dshConfigDir`，可指向 WSL/UNC），解析顺序先于 `DSH_HOME`；headless profile 使用存放的 Key 时恢复 credentials store；一键导入扩展到 Claude Desktop、MiniMax、Kimi、DSH、OMP。Codex 卡片可保留官方 Fast 档（Responses 上游下按 `service_tier=priority`）。schema 仍为 v24。
- **4.0.27**：配置文件是软链接时写真实目标，不再替换链接或在 Windows 报锁文件错误；Skill 更新哈希忽略 `__pycache__/`、`*.pyc` 和隐藏文件；原生 Codex 配置目录的 CCS 自有 `model_catalog_json` 改为绝对路径，WSL/UNC 目录保留裸文件名；DSH profile YAML 错误带上具体文件路径。无 schema 迁移。
- **4.0.28**：适配 Codex 0.167 的会话分桶。直连模式下官方与第三方会话不再是可续接的同一组，除非统一历史；路由/聚合在有 ChatGPT 登录且未统一历史时把第三方路由保留在内置 `openai` 桶（顶层 `openai_base_url` 指向本地路由，凭据由路由替换）。新增暂停官方登录（仅 route/stack）、持续迁入旧官方会话、官方额度保护一次性默认开启；`disable_response_storage` 从预设/模板/投影中移除，旧 live 行在下一次切换时清理。数据库 schema 仍为 v24，`schema.rs` 的改动只是把首次建表和内置价格写入合并到 savepoint 以加快 Windows 首次启动。
- **4.0.29**：新增第 15 个应用 **GitHub Copilot CLI（`copilot`）**；schema v24→v25，MCP/Skills 增加 `enabled_copilot`。自带 Key 的供应商写进 `<COPILOT_HOME>/providers.json`，在 `/model` 里与官方模型并列可选，**不经过 CCS 路由**；CCS 只改属于自己的条目，写入前按 Copilot 规则整份校验。MCP → `mcp-config.json`，Skills → `skills/`，提示词 → `copilot-instructions.md`。同时修 Windows 上 Codex 桌面版「在 WSL 中运行 Codex」因绝对 `model_catalog_json` 启动报 `os error 2`（#9375，改回裸文件名）；Codex 经路由连第三方原生 Responses 上游的 `call_id` 400；Anthropic 格式上游长回答被 8192 截断（默认改 32000）；Claude Code 经路由连 Mistral 的 422。新增韩语/俄语界面。
- **4.0.30**：新增**隐私过滤器**（设置→数据，默认关闭）：路由/聚合转发前把邮箱、中国大陆手机号、身份证、银行卡、IPv4（回环除外）、API Key/Token/私钥及「密码是…」类上下文替换为占位符；不动模型回复、思考、工具调用参数与图片，工具结果默认不过滤；**直连不过滤**，替换不可逆。另修有 ChatGPT 登录时第三方路由被带上只有 OpenAI 认的字段导致整条 400（#9042/#9077）、工具调用参数重复键每轮 400（#9339）。无 schema 迁移。
- **4.0.31**：新增第 16 个应用 **腾讯 WorkBuddy（`workbuddy`）**；schema v25→v26，MCP/Skills 增加 `enabled_workbuddy`。累加模式，自定义模型写进 WorkBuddy 自己的 `models.json`（菜单显示为「名称:模型ID」，只支持 OpenAI Chat Completions，同一模型 ID 不能出现两次），官方账号并进授权中心；同步 MCP（`mcp.json`）、Skills、全局提示词（账号目录下的 `MEMORY.md`）。**切换账号前必须完全退出 WorkBuddy（含托盘）**，否则它会把当前登录写回。隐私过滤器改到请求发出前最后一步（覆盖故障转移重试与 CCS 生成的压缩摘要）；`CLAUDE_CODE_SUBAGENT_MODEL_FORCE` 现在随供应商写入 `settings.json`（#9451/#9455）；启用 Skill 的符号链接失败会带系统错误码。新增德语界面。
- **4.0.32**：新增「设置→关于→自动下载更新」（默认关，每设备单独设，便携版与 Linux deb/rpm 不可用）与「设置→网络→IP 检测」（出口 IP、双检测服务一致性、国家/地区/城市/运营商；指定代理连不上时不改直连）。CCS 内部写操作崩溃后可恢复并回滚未写完的改动（数据库、设置、配置文件、MCP、提示词、价格、备份），不再需要重启才能切供应商；统一 Codex 历史或迁移后改写 `.jsonl` 保留原修改时间，旧会话不再排到 `codex resume` 最前（#3866/#9471）。Codex 换供应商续接旧会话先 200 后报「Encrypted function output content could not be decrypted」（#9476）与 Codex 经路由接 Mistral 的 422（#9507）均在同一家自动重试一次/剥离 Responses 专用字段。schema 仍为 v26。
- **4.0.33**：Claude Code 切回官方时不再"先删后用"——先把要删的地址、凭据、模型映射改写成空值（运行中的会话下一条请求就切换到官方），约 10 秒后才真正删除这些键；Skill 更新改为**先完整复制到新目录再替换**，中途失败保留原版本（#9521），不再因复制中断留下半个技能目录。schema 仍为 v26。
- **4.0.34**：**数据库迁移 v26 → v27**：`skill_repos` 新增 `host TEXT NOT NULL DEFAULT 'github.com'`，`skills` 新增 `repo_host TEXT`（可空）。老行无需回填——`host` 有列默认值，`repo_host` 为 `NULL` 时按 `github.com` 读。技能仓库从"只有 GitHub"扩展为 **GitHub / GitLab / Gitea / Forgejo**（含自建实例与 Codeberg），`owner/name` 仍按 GitHub 的写法解析；只支持公开仓库、地址必须 https；同一个 `owner/name` 只能落在一个站点。另：WorkBuddy 手动添加模型可设思考强度；S3 配置可清除；Skills 目录里有失效软链接时云同步上传不再整体失败（Windows `os error 5`，跳过并告警）。
- **4.0.35**：Codex `/goal` 完整目标展示；请求 ID 可复制；GPT-6.2 价格；Codex 卡片按 Codex 0.169.0 报版本；Codex 聚合模式 Responses-Lite 的 `reasoning.context` 缺失修复；**Skill 的托管副本不在时也能卸载**（#9669）。schema 仍为 v27。
- **4.0.36**：**新增「插件」页面**——Claude Code、Codex、Grok Build、MiniMax Code、OpenClaw、Pi 六个应用可安装/启用/更新/卸载插件，其中 Claude Code、Codex、Grok Build 还能管理插件市场（`[marketplaces]`）；对 Codex，停用插件**只改** `config.toml` 里 `[plugins."<插件>@<市场>"]` 的 `enabled`，该表其余字段和注释不动。**技能仓库支持非公开仓库**：按站点把访问令牌存进系统凭据管理器，不写数据库、不随云同步。供应商新增费用倍率 `cost_multiplier`（只对经本地路由的请求生效；`providers.cost_multiplier`/`limit_daily_usd`/`limit_monthly_usd`/`provider_type`/`in_failover_queue` 这些列在最早的表结构里就有，不是本版新增）。DeepSeek Harness 的 **home 级 `cordis.patch.yml` 里的 MCP 不读也不写**，导入对话框已明说。schema 仍为 v27。
- **4.0.37**：**读不出来的供应商/MCP 条目改为原样保留**（#9767）——不再被当作空配置、保存时也不会覆盖成默认值；这类条目不可编辑、不可启用，可以单独删除（只删 CCS 里的记录，不动各应用配置文件），故障转移会跳过它，修改这一条会被拒绝；存在这类条目时，累加式应用（如 OpenCode）的全量同步会直接报错。Claude Code 的 1M 标记改写为小写 `[1m]`。Pi 新增 Mistral AI 预设（`cc-switch-mistral`，协议 `mistral-conversations`）。技能仓库下载超时改为"连续 60 秒无数据"才中止、总上限 10 分钟。工具调用参数里以 `_` 开头的字段不再被删除。Codex 模型目录探测带上登录 shell 的 PATH。路由请求体上限 200 MiB。schema 仍为 v27。
- **4.0.38**：修复**DeepSeek Harness 第三方供应商全部消失**（#9785）：`cordis.patch.yml` 被某些 YAML 工具保存后，思考档位里的 `off` 会变成 `false`，而 DSH 只要看到一个非法档位键就判定整段供应商配置无效。CCS 现在读写时都会纠正——`false` 改回 `off`，不认识的档位去掉，值不是字符串/null 的条目去掉，清空后删除整个 `reasoningEfforts`。另一处：Codex 手选的思考等级（如 `max`/`ultra`）不再被官方模型目录覆盖。WorkBuddy 支持 `ccswitch://` 一键导入；Linux 增加 Antigravity 账号切换；技能仓库指向非 GitHub/GitLab/Gitea 站点时会报"下载到的不是压缩包"而不是"0 个技能"。schema 仍为 v27。
- **4.0.39**：API Key 新增复制按钮。**备份新增总大小上限**（`settings.json` 的 `backup_max_total_mb`，单位 MB，默认不限制、`0` 也表示不限制；超限时从最旧的备份开始删，最新一份和正在恢复的那份始终保留；每日维护清理 24 小时以上的临时文件）。插件页在只装了 Codex 桌面版时不再误报「未安装」（改用桌面版自带 CLI）；**插件页不再给没装的应用创建空目录**（`~/.codex`、`~/.grok` 等）。流式响应缓冲上限 64 MiB；Claude Code 经 Codex OAuth 使用 GPT-6.2 时可命中缓存；OpenCode Go 的 DeepSeek V4.1 Flash 预设补 `max` 档。schema 仍为 v27。
- **4.0.40**：**主数据库改用 WAL 模式**（`busy_timeout=5000`、`journal_mode=WAL`、`synchronous=NORMAL`、`temp_store=MEMORY`、`cache_size=-16000`），并加路由缓存与独立线程。**直接按文件拷贝 `cc-switch.db` 会丢掉还在 `-wal` 里的提交**——本技能 v1.8.0 起改用 SQLite backup API 取快照。Grok 官方卡可绑定 xAI 账号（写 `~/.grok/auth.json`，其余内容不动）；**插件页支持 Antigravity CLI（agy）**；用量统计新增缓存命中率列；小米 MiMo 余额与 Token Plan 查询；会话内容搜索索引格式变更（升级后首次搜索会重建）。安全加固：深链接导入 MCP 时拒绝读环境变量、执行辅助命令、工作目录指向网络共享、非 http(s) 地址；用量脚本不跟随重定向、不能发往自身路由端口、响应上限 2 MiB；SQL 导入禁用触发器与视图、≤512 MiB、超过 30 秒中止；**监听 `0.0.0.0`/`::` 时本地请求也要过 Host 检查**——用自定义主机名访问路由会 403，需在「连接地址」里填该主机名。schema 仍为 v27。
- **4.0.41**：新增第 17 个应用 **CodeBuddy（`codebuddy`）**；**schema v27→v28**，`mcp_servers` 与 `skills` 增加 `enabled_codebuddy`（同时幂等补齐 `enabled_omp`、`enabled_dsh`、`enabled_copilot`、`enabled_workbuddy` 与 `repo_host`/`host`）。累加模式，桌面版与 CLI 共用一套配置；供应商在 `models.json`（必须严格 JSON，带注释或尾逗号会被整份忽略），模型 ID 带 `custom-local:` 前缀；MCP 只读一个 user-scope 文件（`.mcp.json` → `mcp.json` → `.codebuddy.json`，不合并）；Skills → `<codebuddy>/skills`；提示词 → `CODEBUDDY.md`；有托管账号（`managedAccount`）。Copilot CLI 供应商可一键同步到 VS Code Copilot 插件（设置开关）；Grok 官方卡显示订阅等级；Claude 原生转发复用上游连接；数据库/备份/代理/深链接安全加固。**升级说明：数据库从 27 升到 28，回退旧版会打不开。**
- **4.0.42**：GitHub Copilot 支持 **Auto 自动选模型**（模型 ID `copilot-fusion-auto`，需开本地路由；Copilot Free 也可用；同一段对话尽量用同一模型，闲置超过 30 分钟、授权到期、换号或压缩成功后会重新选择）。修 4.0.41 引入的「所有卡片都显示 agy 在用」；修 Antigravity 官方卡换号后绑定被撤销。schema 仍为 v28。
- **4.0.43**：授权中心新增「自动查询额度」开关（默认开，关掉后只在点刷新时查询）；托盘可切换 Antigravity 官方账号；「应用」页支持 **OpenCode 2**（单独 npm 包 `@opencode/cli`，与 1.x 的 `opencode-ai` 并存，按实际安装位置判断版本）；用量速度只统计 2xx；修 `~/.gemini/.env` 带引号的值；**修 OpenClaw 配置含 `/* */` 块注释时被写坏**（结尾的 `/` 丢失）；删除环境变量后 shell 配置丢末尾换行；Pi 官方安装器版本点更新会再装一份 npm。schema 仍为 v28。
- **4.0.44**：新增第 18 个应用 **ZCode（`zcode`，智谱）**；**schema v28→v29**，`mcp_servers` 与 `skills` 增加 `enabled_zcode`。累加模式；目录为设置里的目录或 `~/.zcode`（没有 `ZCODE_HOME` 环境变量）；供应商在 `v2/provider_config.json`（`config.modelConfigRules` + `providerOrder`），**CCS 不写 `v2/config.json` 的 provider 字段**；MCP → `cli/config.json` 顶层 `mcp.servers`（`type: stdio/sse/http`，`enabled` 做归一化，`apps.zcode` 是唯一开关）；Skills → `<zcode>/skills`；提示词 → `AGENTS.md`。**Antigravity 账号全交给 agy 自己**（添加账号是在 CCS 打开的终端里执行 `agy` 的 `/logout`、`/login`，额度只读 agy 的 `/usage`，CCS 不再替 agy 登录/续期/查询）。Claude Desktop 新增 Command Code 预设。**账号文件读不出来时不再被空表覆盖**（改名为 `.unreadable-<时间戳>` 留在原处）。其它修复：Codex 经 Chat Completions 调 Gemini 的工具调用 400（去 `encrypted` 标记、非字符串枚举仅在发 Gemini 时改写）；Codex 清第三方 Key 残留会丢暂存的 ChatGPT 登录；删除冲突环境变量会删掉所有同名行；获取模型列表混进图片/视频/向量/重排序模型；skills.sh 装不上只在 `.claude/skills` 下的技能；托盘面板滚动条；本地路由单事件上限 64 MiB。
- **4.0.45**：**Antigravity 供应商卡从「终端启动式」改为「切换式」（重要）** —— 第三方卡直接把 Enterprise Gateway 写进 `~/.gemini/config/config.json` 顶层的 `gateway`（`url`/`apiKey`/`wireProtocol`/`customHeaders`/`modelOptions`/`enabled`）与 `models`，还可写 `caCertPath`；`agy` CLI 与 Antigravity 桌面版都读这份文件，因此**直接运行 `agy` 也会使用这张卡**。官方卡清掉网关块，agy 回到自己的 Google 登录（网关与 Google 登录互斥）；桌面版只在启动时读取，切换后要重启。只有 `gateway.enabled` 为 true **且** `gateway.apiKey` 非空才算第三方卡生效。非当前 Key 卡仍可「打开终端」：CCS 清掉所有已导出的 `AGY_LLM_GATEWAY_*` 变量（它们会逐字段覆盖文件），带专属 `--gemini_dir` 启动，该目录里只有 `config/config.json` 是真文件、其余链回共享 `~/.gemini/config`。`~/.gemini/antigravity-cli/settings.json` 仍然一律不写。schema 仍为 v29。其他：Claude Desktop 支持带完整 URL 的供应商；Skills 发现页按 commit 去重；修复 Windows 用户名含空格/括号时装不上工具、agy 查额度忽略全局代理、Windows 上 Skills 软链接改用 junction。
- **4.0.46**：**Antigravity 支持路由/故障转移/聚合模式**（本地路由 `/agy` 前缀）；Antigravity 模型可填显示名、上下文/输出上限与思考等级（发布成 `model@max` 之类的变体）；全局代理覆盖 CCS 启动的所有子进程；Codex 可按模型单独设 Fast/Lite（原「保留官方 Fast 档」开关移除）。schema 仍为 v29。
- **4.0.47**：**云同步支持加密** —— WebDAV 与 S3 设置新增 `encryptionKey`（`settings.json` 里为 camelCase，AES-256-GCM；留空表示不加密）。密钥只存在本地、**不随云同步上传**，换设备读不到、忘了也无法找回。另有用量热力图、授权中心不再自动收录登录（需点「收录当前账号」）、Skills 页拆成三个页签。schema 仍为 v29。
- **4.0.48**：新增第 19 个应用 **Qoder CLI（`qoder`）**；**schema v30→v31**，`mcp_servers` 与 `skills` 增加 `enabled_qoder`。累加模式，国际版与国内版被视为同一个应用：数据目录按版本取 `QODER_CONFIG_DIR`/`~/.qoder` 或 `QODERCN_CONFIG_DIR`/`~/.qoder-cn`，版本来自设置 `qoderEdition`（未选过按界面语言，中文即国内版），CCS 只写设备上选中的那一个。供应商在该目录 `settings.json` 的 `providers`（JSONC 保注释），默认模型是 `model.name`（`auto` = 官方自动选模），`type`/`protocol`/`authType`/`baseUrl` 按整份文档校验，所以 provider-* 命令拒绝 qoder。MCP 写同一文件顶层 `mcpServers`；Skills 在 `<data-dir>/skills`（还可用 `skills.disabled` + `skillOverrides` 停用目录仍在的 skill）；提示词为 `<data-dir>/AGENTS.md`。**同时修了带 UTF-8 BOM 的 DSH 配置读取失败（#10295）**，以及欢迎框换成引导教程、Antigravity 应用内浏览器登录、托盘列出全部应用。
- **4.0.49**：全部 19 个应用都能在「设置 → 应用配置」指定配置目录（`claudeConfigDir` … `qoderConfigDir`，另有 `qoderCnConfigDir` / `workbuddyAiConfigDir`），**设置优先于各应用自己的环境变量**，`resolve_override_path` 只展开开头 `~`；Codex Chat 供应商可选思考字段名（`thinking` / `enable_thinking` / `reasoning_split` / 不发）；Linux 新增 5 款终端；Antigravity 深链接可导入 OpenAI 网关；预设去掉 `cc-switch-` 前缀；修复 Pi 同名非 CCS 技能导致更新全失败。schema 仍为 v31。
- **4.0.50**：Antigravity 直连可调 Gemini 4 思考等级（`xhigh` 仅 Hydrogen/Neon）；路由/聚合下 `/effort` 可切换；34 个预设自动填 Gemini 4；深链接可带模型表；WorkBuddy 增 73 个预设；DSH `/compact` 用量计入统计。schema 仍为 v31。
- **4.0.51**：Codex 每个模型可选「工具模式」（Code Mode / 直接调用 / 默认）；Claude Desktop 供应商可设自定义 UA/Header/Body；额度保护修复；Antigravity 官方 Gemini API Key 401 修复；应用排序统一。schema 仍为 v31。
- **4.0.52**：**WorkBuddy AI（国际版）与 WorkBuddy（国内版）合并为同一个受管应用**，用 `workbuddyEdition` 选 `~/.workbuddy-ai` 或 `~/.workbuddy`（未设置按界面语言，中文即国内版）；额度条增加时间进度线；Codex 聚合的子 agent 可用官方模型；Claude 官方套餐改名（Max 20x → Ultra）；Gemini CLI 个人账号停止服务；**Windows 上 Antigravity 技能改为复制真实目录（会跳过 junction）**；深链接支持 `fableModel`。schema 仍为 v31。
- **4.0.53**：**每个官方账号一张卡**（id 形如 `copilot-official-acct-88c5131af0e77158`，账号只在授权中心增删）；上游流式开关（Claude Code/Desktop/Codex/Grok Build，仅路由/聚合）；MCP 页提示本地未纳管的 MCP；**Codex 保留用户自建 `model_provider`**（只有 CCS 自建卡写 `custom`，其它 id 原样写入且切走后保留该表）；跟上 Codex 0.177（`gcp` 与 Bedrock 一样当作内置供应商）；**Codex 自管 MCP（`node_repl`、`computer-use`）不再被数据库快照接管**；CodeBuddy 显示名改为 **CodeBuddy CLI**；**OpenCode v2 的 MCP 修正到 `mcp.servers`**；数据目录权限改 0700。schema 仍为 v31。
- **升级须知**：升级前建议手动再备份一次；Codex 模型目录/会话分组的修复要等下一次写入；已有 MCP 配置重新同步一次；运行过 4.0.29 后数据库为 v25、运行过 4.0.31 后为 v26、运行过 4.0.34 后为 v27、运行过 4.0.41 后为 v28、运行过 4.0.44 后为 v29、运行过 4.0.45 后为 v30、运行过 4.0.48 后为 v31（4.0.49–4.0.53 均未再迁移，仍是 v31），旧版 CCS 会拒绝打开。支持 Agy/Kimi 完整标志需 v1.4.0+；支持 OMP/DSH 与 schema v24 需 v1.5.0+；对齐 4.0.24–4.0.27 的软链接、DSH 和哈希语义需 v1.5.1+；对齐 4.0.28 / Codex 0.167 的会话诊断、本地路由识别和废弃键修复需 v1.5.2+；DSH 技能名兼容和保留启用标志的哈希刷新需 v1.5.3+；Copilot/WorkBuddy（schema v26）与 WSL catalog 指针需 v1.6.0+；对齐 4.0.33–4.0.38（schema v27、`repo_host`、不可读条目、DSH 思考档位规范化、live-only 护栏）需 v1.7.0+；对齐 4.0.39–4.0.44（schema v28/v29、WAL 安全备份、skills 源目录跟随 `skillStorageLocation`、CodeBuddy/ZCode）需 v1.8.0+；v1.8.1 不引入新的 CCS 版本要求，只收紧校验：DSH 思考档位审计改用 PyYAML 真正解析（分 YAML 语法/字段规范/模型语义三层，覆盖 `modelOverrides`）、写入拒绝无法无损规范化的输入、审计结论分致命/告警、不可读条目的覆盖与启用被拦、检查改用只读连接、`doctor --audit` 的 MCP 三方对比改比定义。

## 3.20.4（2026-09-22）

- **数据库迁移 v18 → v19**：`mcp_servers` 与 `skills` 各新增 `enabled_mcode`（默认 0）。首次启动自动迁移；CCS 会尝试自动备份到 `<cc-home>/backups/`，但备份失败只记日志、不中止升级。运行过本版后 3.20.3 及更早版本会以“数据库版本过新”拒绝打开，降级需恢复升级前备份。
- **第十个受管应用：MiniMax Code（app_type `mcode`）**：累加模式；供应商写入 `~/.minimax/config.yaml` 的 `custom_provider`（DB 里 `settings_config` 是 `name/kind/enabled/api/options/models` 的 JSON）；MCP ↔ `~/.minimax/mcp.json`；Skills → `~/.minimax/skills/`（Pi 式归属检查，不动非 CCS 所有的同名 skill）；提示词 → `~/.minimax/AGENTS.md`（单条 ≤32 KiB UTF-8 字节；停用最后一个提示词会清空文件；切换前会把 live 外部修改写回当前提示词）。数据目录：`MINIMAX_DATA_DIR` → `MAVIS_DATA_DIR` → `~/.minimax`（设置里不可覆盖）。默认模型、登录、云端功能、会话删除归 MiniMax 自己；无本地代理接管、故障转移、托盘、通用配置与 Profiles。存量 MCP/Skills 对 mcode 默认关闭，手动开启前 CCS 不写 `~/.minimax`。
- **Codex 经 Chat 网关的修复**：Codex 0.154+ 的 `additional_tools` 不再生成 `content: null` 的 system 消息（#7454）；`detail: "original"` 截图不再让会话此后每轮 400（#7476）；无描述工具不再发 `"description": null`（#7319/#7378）。升级后相关请求有一次前缀缓存未命中，之后稳定。
- **Codex 密钥不再被清空，但已丢的不恢复**：编辑或切走供应商不再用 live 的空 auth 覆盖已保存的 API Key（#7434）；之前被清空的密钥需重填，用量脚本若被重置也要重配。本技能 `check --strict` / `doctor --audit` 会报告“auth 为空但 provider 表仍有 token”的可恢复形态，`repair --target provider --mode codex-key --apply` 可回填。
- **已删除 ChatGPT 账号的绑定**：绑定旧账号的 Codex 卡不再卡死切换/编辑，但需手动重绑；重绑前无法开启接管，若上次退出时接管开着，启动恢复会关闭 Codex 接管（`~/.codex/auth.json` 不动）（#7395）。
- **Claude Code**：GitHub Copilot 下 auto mode 恢复（#5404）；`/effort` 的 `xhigh`、映射到 Grok 4.6 模型的推理强度、GPT-5.6/GPT-6 Astra 的 `max` 按所选档位发送（#7318/#7531）。
- **Skills 安装**：skills.sh 的 id 与目录名不一致、超过 1 万个文件的仓库修复（#6381/#7489）。
- **提示词读回**：打开提示词列表时，会用 live 文件（`CLAUDE.md`/`AGENTS.md` 等）的外部修改覆盖 DB 中“启用中”的内容；非启用模板不受影响，Pi 不在此列（#7194）。
- **「隐藏 AI 署名」**：现在要求 `attribution.sessionUrl = false` 才算开启；旧格式 `{commit:"", pr:""}` 升级后显示未勾选，需重新勾选一次（不自动改写）（#7053）。
- **预设/定价**：国内 Codex 预设按厂商 Responses 文档对齐（Kimi For Coding → K2.8 Preview、1M 窗口；DeepSeek 默认 `deepseek-flash`）；MiniMax 国内站与百灵迁到新官方域名；AICodeWith 的 Codex 端点改为 `/v1`（存量卡需手改）；DeepSeek V4 Pro 撤回调价、恢复高峰档；`Ling-2.6-1T` 按纯文本处理。
- **其他**（不影响本技能操作方式）：Claude Desktop 第三方配置支持 Linux、请求日志显示每秒输出 token 数、OpenCode 供应商表单批量添加模型、Windows 任务栏与关于页版本探测修复。
- **#6719 仍未修复**：编辑页零改动保存破坏 Codex 配置的缺陷不在 3.20.4 修复列表内，警告覆盖 3.20.0–3.20.4。

## 3.20.3（2026-09-11）

- **无数据库迁移**：schema 保持 v18；Codex 的字节游标复用 `session_log_sync.last_byte_offset`。升级后首轮会重新解析一次 rollout（只耗 CPU，按行偏移跳过已导入事件，不会重复计数）。
- **Codex 缺 `model_provider` 的卡接管时改走本地代理**：缺失的选择器现在视为内置 `openai` 供应商，代理地址先写 `openai_base_url`，再由共享规范化步骤改写为 `[model_providers.cc-switch(-N)]`（`model_provider` 指向该表、`name`、`base_url`、`wire_api = "responses"`、`PROXY_MANAGED` bearer）——与其他第三方接管同形。旧行为把地址写到 Codex 不读的顶层 `base_url`，请求会静默直连 `api.openai.com`。直切（非接管）仍按卡片原样；该规范化对切换、接管备份与恢复的每次 live 写入都生效。
- **统一供应商同步保留子卡设置**：此前同步会把子卡的 `meta`（用量脚本、通用配置 opt-out、端点自动选择）清空并把排序位置归零；3.20.3 起保留。**被旧版清掉的设置不会自动恢复**，需要重填一次——通用配置勾选可用 `common-config status` 复核后重新 `enable`。
- **每应用代理重试/超时串写停止**：此前退出时会把 Claude 的代理重试/超时抄给 Codex、Gemini、Grok Build；3.20.3 止住串写，但**已被覆盖的旧值不会恢复**，需逐应用到代理设置复核。
- **Chat 上游转换修复**：commentary 与紧随的工具调用合并进同一条 assistant 消息（#7280），修掉 Codex 长任务在一句进度汇报后停止；同一根因的 DeepSeek 无限复读也一并修复。升级后 Chat 上游卡会经历一次前缀缓存未命中（请求字节变了，之后逐轮稳定）。
- **Claude Code 空 Thought 块修复**（#7227）：GLM、Qwen、DeepSeek 等每个 chunk 带空 `reasoning_content` 占位的上游不再刷屏。
- **Claude Desktop 探针 `max_tokens` 1–15 夹到 16**（#7287）：Responses 上游下不再误报“模型不可用”。
- **预设/目录/定价**：Kimi 开放平台与 Kimi For Coding 两条 Codex 预设由 `openai_chat` 改为 `openai_responses`（存量卡仍是 Chat 路由，可改“上游格式”或重新导入；注意开放平台 Tier 0 限 3 次/分钟）；千问AI平台改名并升到 Qwen 3.8（含 Pi 的 QwenCloud Token Plan 协议切换）；MiniMax 默认 M3；火山豆包显示名更新；千帆/腾讯 Token Plan 的 DeepSeek 行显式声明纯文本；DeepSeek 官方目录 `deepseek-flash` 支持视觉输入（切换供应商时重建 catalog，切走再切回生效）；DeepSeek V4 家族定价按 V4.1 Flash 档修正（历史费用不重算）。
- **Claude Code 新增“禁用 Artifact 工具”快捷开关**：写 `settings_config.config.env.CLAUDE_CODE_DISABLE_ARTIFACT = "1"`，避免严格校验工具 schema 的网关对每个请求返回 400。
- **#6719 仍未修复**：3.20.3 的修复列表与提交均不含“编辑页零改动保存破坏配置”，上游 issue 仍为 open；警告覆盖 3.20.0–3.20.3。
- **代理与用量层修复**（不影响本技能的操作方式）：Windows 上正在增长的 Codex 会话用量按文件大小判定、托盘显示托管账号额度、Claude Fable 的 `limits[]` 周限额解析等。

## 3.20.2（2026-09-07）

- **无数据库迁移**：schema 保持 v18，不产生迁移备份；`doctor` 读数与 3.20.1 相同。
- **`requires_openai_auth` 新矩阵**：代理逐请求注入令牌的 OAuth 卡（`providers.meta.provider_type` = `xai_oauth` / `github_copilot`）在活跃自定义表上被强制 `requires_openai_auth = false`（预设源头同步输出 false，存量卡在下一次切换时自愈）；**Codex OAuth 刻意排除**——官方登录就是它的凭据。v3.20.1 的无密钥安全闸曾把这类无密钥卡误判为“会回落到官方登录”而拒绝切换。
- **接管按登录状态覆盖该标志**：接管写入器先解析 Codex 的鉴权模式（显式 `auth_mode` > 个人访问令牌 > Bedrock API key > Bedrock 访问密钥 > `OPENAI_API_KEY` > ChatGPT），再按凭据存储判定——`file` 跟随 `auth.json` 是否持有官方登录；`ephemeral` 视为未登录（写 `false`）；`keyring` / `auto` 无法从磁盘判定，保留卡上原值；`auth.json` 缺失、不可读或损坏一律视为未登录，且不再让接管写入失败。这修掉了“直切删掉 `auth.json` 后再开接管，Codex 停在登录屏”的坑。
- **catalog 类修复在下一次切换供应商时生效**（切换时重建 catalog）：DeepSeek 预设改为 `supports_search_tool = false`（MCP 工具不再被隐藏）、`supports_parallel_tool_calls` 加入必填回填清单、DeepSeek 未匹配型号按注册表解析输入模态、`glm-5.3` 加入已确认纯文本清单。
- **预设 = 创建时的快照，改动只影响新建卡**：本版涉及智谱 GLM（改指官方 Responses 端点 `/api/v1`、默认 `glm-5.3`）、`grok-4.5` 的 `xhigh` 档、腾讯 Pi 预设的思考控制、腾讯预设里 `minimax-m2.5` 的移除——**存量智谱 Codex 卡仍指向 Chat 端点，直连依旧失败，需重新导入预设**。例外：PPIO、JieKou、Novita 的模型列表地址按卡片 Base URL 反查预设，仍在默认地址上的存量卡无需改动。
- **Codex OAuth 接管自报版本升到 0.153.4**：GPT-6 经 Codex OAuth 不再被后端以“需要更新 Codex”拒绝；若绕过 CCS 直接用 Codex CLI，需 Codex CLI ≥ 0.153.0。
- **#6719 仍未修复**：3.20.2 的修复列表不含“编辑页零改动保存破坏配置”，故该缺陷在 3.20.0–3.20.2 均存在，编辑页维护 Codex 供应商/通用配置的警告继续有效。
- **代理与用量层修复**（不影响本技能的操作方式）：Grok 经 xAI 原生 Responses 跑通、Codex 内置图片生成走本地路由、Moonshot `$ref` 兄弟键改写、Claude Code 在 Codex OAuth 上并行工具调用、中途 system 消息原位转发恢复前缀缓存、resume 后用量补记、九月定价刷新与七个新模型定价行。

## 3.20.0（2026-08-18）

- **数据库迁移 v16 → v17**：新增 `session_usage_dedup`（会话用量持久去重账本）。升级前自动创建备份（`<cc-home>/backups/`）；运行过 3.20 后旧版会拒绝打开数据库，降级需还原该备份。
- **Pi 成为第九个受管应用**：供应商、提示词（AGENTS.md / SYSTEM.md / APPEND_SYSTEM.md）、Skills（存在即启用）、会话用量接入；无代理/故障转移。（3.20 时 Pi 无 MCP 注册表；4.0 起支持 MCP，见上方 4.0 章节。）
- **Codex 多 ChatGPT 账号**：官方供应商卡可绑定认证中心的账号；切换绑定卡会写入 `~/.codex/auth.json`；官方卡退出自动故障转移。
- **Codex 模型目录**：支持逐模型思考档位；`model_catalog_json` 指针只在缺失或已是 CCS 自有文件名时才被认领（被早期版本改写过的指针需手动指回一次）。
- **备份/恢复**：SQL 备份逐值保真、截断文件导入被拒绝；恢复 `.db` 备份会重写所有受管应用的 live 配置（Pi 除外），恢复后需复核 MCP 三处一致。
- **Skills 一致性**：同步、恢复与 Skills 操作全局串行；本地 skill 编辑后需刷新 `content_hash`；文件缺失的 repo skill 会显示为“可更新”。
- **输入法（IME）修复**：修复了表单输入的字符损坏问题，但已损坏的旧值仍保留在库/配置里，需重新编辑。
- **DeepSeek 定价**：按厂商新峰值牌价重定价，看板成本读数会显著上升（历史不重算，个别别名行回填）。

## 3.20.1（2026-08-28）

- **数据库迁移 v17 → v18**：`session_log_sync` 新增字节游标与尾部指纹两列（会话日志增量扫描）。升级前自动备份；运行过 3.20.1 后旧版会拒绝打开数据库，降级需还原备份。
- **Codex 第三方切换改为 config-only**：密钥写入该供应商 `[model_providers.*]` 表的 `experimental_bearer_token`，不再写 `auth.json`；`auth.json` 仅存官方 ChatGPT 登录。Codex <0.48 不读取该字段，需升级 Codex。
- **注意（桌面版兼容）**：部分 Codex 构建（尤其桌面版 / patched CLI）以 `~/.codex/auth.json` 是否存在判定登录态；仅写入 `experimental_bearer_token` 而删除 `auth.json` 会回到默认登录页。请保留 `auth.json`，并在 `~/.cc-switch/settings.json` 打开 `preserveCodexOfficialAuthOnSwitch=true`，防止切换第三方时被删除。
- **Codex 0.149 兼容**：遗留 `[model_providers.openai|ollama|lmstudio]` 表、缺 `name` 的表、顶层 `openai_base_url` 旧路由会在切换/接管时被自动修复或预检拒绝；空卡/无凭据卡会在切换时被点名拒绝。
- **保留开关**：“非接管切换时保留官方登录”关闭（默认）时，切换第三方会**删除 `auth.json`**；找回官方登录请切到绑定账号的官方卡或 `codex login`。
- **上游修复（技能无需变化）**：供应商编辑必达 live 配置（#6779）、Codex 编辑框不再串染密钥（#6534）、恢复备份不再清空非受管 prompt 文件（#6810）、会话扫描自动/手动开关与字节游标增量扫描。
- **#6719 未修复**：3.20.1 的修复列表不含“编辑页零改动保存破坏配置”，该缺陷在 3.20.0/3.20.1 均存在，技能仍建议不要用编辑页保存/提取 Codex 供应商配置。

## 更早版本

- v3.19.2：修复了 WSL 路径上无法更新/切换已有配置的问题；受影响用户应升级到 3.20。
- v3.16 前后：引入 `profiles` 表（项目 Profile）；引入本地代理、用量统计与故障转移相关表（`proxy_*`、`usage_*`、`provider_health` 等），这些表由 CCS 自管，不要手改。
