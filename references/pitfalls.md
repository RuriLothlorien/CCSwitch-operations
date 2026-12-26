# 已踩过的坑

| 症状 | 根因 | 处理 |
| --- | --- | --- |
| Codex 桌面版启动报 `No such file or directory (os error 2)` | 桌面版开了「在 WSL 中运行 Codex」，而 `model_catalog_json` 是 Windows 绝对路径；Linux Codex 把 `C:\...` 当相对路径（#9375） | CCS 4.0.29+ 与本技能 v1.6.0+ 在该开关下改回裸文件名 `cc-switch-model-catalog.json`；运行 `check --strict` 确认并 `repair --mode codex-catalog-path` |
| Copilot 里自定义供应商不出现 | 进程环境中存在 `COPILOT_PROVIDER_BASE_URL`（或 `_TYPE`/`_API_KEY`/`_BEARER_TOKEN`），Copilot 会完全忽略 `providers.json` | 清掉这些环境变量再启动；不要改数据库，也不要把 Copilot 卡当成走路由的卡 |
| WorkBuddy 切换账号后又被切回去 | WorkBuddy 仍在运行（含托盘/菜单栏），fs.watch 把当前登录写回 | 切换前完全退出 WorkBuddy；账号目录 `user-<uid>-<scope>` 与登录状态绑定，登出时提示词落在数据根 |
| 开了隐私过滤器后文件编辑对不上原文 | 路由/聚合在转发前把邮箱、Key、IP 等替换成占位符，且替换不可逆；工具结果默认不过滤但可被开启 | 不要把隐私过滤器用于需要按原文匹配的编辑；需要原样内容时关掉过滤或走直连 |
| CCS 面板中文显示 `???` | PowerShell 5.1 管道把中文按 GBK 传给 `python -` | 用 `scripts/ccs_db.py`（内联 argv 或 `--*-file`），禁止管道传中文 |
| `.ps1` 中文乱码 / 解析报错 | 无 BOM UTF-8 被 PS 5.1 按 GBK 解码 | 存为 UTF-8 with BOM |
| Codex 里 MCP 工具全部不可见 | 模型目录 `supports_search_tool:true` 但上游不提供 `tool_search`（旧版 DeepSeek Responses 如此），Codex 把 MCP 工具全部延迟隐藏 | **4.0.58+**：`deepseek.com` 原生 Responses 卡改用官方脚本 v1.7.0 目录（`deepseek-flash` 恢复 `supports_search_tool:true` + `tool_mode:"code_mode_only"`，`deepseek-v4-pro` 仍 false），**切走再切回**重建 catalog 即可，不要手改回 false。4.0.58 之前或非官方主机/中转仍按旧法：目录改 `supports_search_tool:false` |
| Codex 远程 MCP 带静态头不生效 | 配置键写成了 `headers` | Codex 用 `http_headers`（Claude Desktop JSON 才用 `headers`） |
| DashScope 等远程 MCP 原生连接 403 | 网关拦截特定客户端（TLS/UA 指纹） | 走 `npx -y mcp-remote <url>` 桥接 |
| Codex 无法连 SSE 端点 | Codex 不支持 SSE 传输 | `npx -y mcp-remote <url> --transport sse-only` 桥接 |
| Windows 下 mcp-remote header 带空格被 npx 弄坏 | 原生程序调用不转义空格参数 | header 写 `Authorization:${ENV}`，值放 `env` 变量 |
| PowerShell 内联参数里的双引号被剥掉 | PS 调原生程序不保留内嵌双引号 | JSON/TOML 值一律用 `--*-file` 读 UTF-8 文件；tags 可用逗号列表 |
| `provider-block --replace` 后 config 出现重复的 `[x.env]` 子表 | 旧版 replace 把子表头当节边界 | 使用当前脚本（连同子表一起替换）；历史损坏需手工去重 |
| CCS 重启后 config.toml 修改丢失 | 只改了文件，没改 provider 的 `settings_config.config` | 两处同步；改完重启 CCS 并复核 |
| Claude Desktop 3P 看不到 MCP/Skills | CCS 设计上不同步 3P 的 MCP/Skills | MCP 手写 3P config；skills 走 manifest 手动同步 |
| 改了配置但桌面不生效 | 配置只在启动时加载 | 完全退出（含托盘）后重启目标应用 |
| 升级后旧版 CCS 拒绝打开数据库 | schema 迁移（如 v16→v17） | 用迁移前自动备份还原（`<cc-home>/backups/`） |
| 旧版 IME 缺陷写坏的文本仍乱码 | 修复只防新增，旧值保留 | 重新编辑受影响字段；`ccs_db.py check` 覆盖 providers |
| skill 目录从 Junction 变成普通目录 | `skillSyncMethod=auto` 遇到目标已有普通目录时改用 copy 覆盖 | 需要稳定链接就设 `symlink`，或删除目标后让 CCS 重建 |
| 恢复 `.db` 备份后各应用 live 配置被改写 | 3.20 恢复会重建所有受管应用配置（Pi 除外） | 恢复后按“MCP 三处同步”复核 |
| Pi 同名 skill 无法覆盖/删除 | CCS 只管理它自己拥有的 skill | 先确认归属，再手动处理 `~/.pi/agent/skills` |
| 控制台显示 `��`/乱码 | 控制台按非 UTF-8 解码 Python 输出 | 用 `ascii()` / `repr()` 核对；DB 内文本通常完好 |
| 官方 MCP 不在 `mcp_servers` 表 | 官方/内置服务器不归用户管理 | 属正常，不要补录；三处一致只针对用户自建 MCP |
| CCS 3.20.0–3.20.3 编辑页零改动保存即破坏 Codex 配置（4.0.4 已修复，#6719 已关闭） | 前端 smol-toml 重排 + 后端剥离/合并通用配置，空命令 stdio MCP 落盘；现象含 `notify = [...]` 错位、`[plugins]`/`[marketplaces]` 被剥离、`[mcp_servers]` 与 `[mcp_servers.node_repl(.env)]` 块/键被改写或重排 | 4.0.4 起写入改为“只替换关键字段”，零改动保存逐字节一致，编辑页可安全使用；**存量坏块不会自动修**——用本技能 `check --strict` / `doctor --audit` / `repair` 修复，或在 MCP 面板把条目关掉再打开重写；详见 references/incidents/2026-08-23-codex-config-mangle.md |
| AI 手写临时脚本直改 DB，provider 与 snippet 持有重复键 | 绕过技能命令、没有幂等/剥离逻辑 | 用 `common-config set-key/set --apply --sync-and-enable` 规范化：snippet 持有、provider 剥离、显式打勾；禁止临时脚本直改 DB |
| 用户只说“同步 CCS”，AI 擅自只改 common-config | 范围推断错误，把“CCS”脑补成“通用配置” | “同步”默认降级为 provider 配置；改完后询问是否提取到通用配置模板（`common-config extract`）；只有用户明确提到“通用配置/common-config/模板”才直接碰 snippet |
| 用户说“同步”，AI 把对象 A 的同步当成对象 B 的同步（如把同步 skill 当成配置同步） | 对象推断错误 | 由 AI 自行识别变更对象（结合上下文/待同步差异），没问题不轻易问；不要把对象 A 的同步当作对象 B 的同步（技能 ≠ 配置 ≠ 模板）；识别含配置才落配置铁律（provider-first + 提取询问） |
| AI 不确定时自由发挥 / 自己猜 | 没有先读本技能就直接行动 | 不确定时先读 SKILL.md 与 references/；确属技能范围之外时明确告知用户并提供建议行动 |
| Codex 3.20.1 切换第三方后 `auth.json` 消失（桌面版回默认登录页） | 保留开关关闭（默认）时切换第三方会删除 `auth.json`；部分 Codex 构建（桌面版）以 auth.json 是否存在判定登录态 | 打开“非接管切换时保留官方登录”（`preserveCodexOfficialAuthOnSwitch=true`）；桌面版必须保留 `auth.json`（仅写 `experimental_bearer_token` 不够） |
| Codex 0.149 切换被拒（空卡/无凭据卡） | 无 `[model_providers.*]` 表或无自有密钥、`requires_openai_auth=true` 无凭据、`model_provider` 指向缺失的表 | 用 `check --strict` 检测（会点名缺失表），`repair --mode codex-0149` 迁移可修形态；空卡/无凭据/缺表需补 `[model_providers.<id>]` 表（base_url + `experimental_bearer_token`）或修正选择器 |
| Codex 走内置 openai 却没到第三方端点（顶层 `openai_base_url` 误路由） | Codex 0.149 不读顶层 `experimental_bearer_token`；选择器缺省/`openai` 时顶层 `openai_base_url` 只能把内置 openai 指向第三方，密钥缺槽时会回落到 `auth.json` 的官方登录 | `check --strict` 只在该形态真正路由内置 openai 时报错；`repair --mode codex-0149 --apply` 迁移为 `[model_providers.cc-switch(-N)]` 并写 `model_provider` + `wire_api="responses"`；CCS 3.20.3 接管自身也会做同样的规范化（直切仍按卡面） |
| 顶层 `openai_base_url` 残留在 custom 路由卡里 | 选择器指向自带表时，该键对内置 openai 才生效，属惰性残留（上游 `normalize` 同样跳过） | 不要把对象弄混：`check --strict` 对这类卡不报错；只有选择器缺省/`openai` 时才需要迁移 |
| 密钥位置变化：现在在 provider 表而非 auth.json | 3.20.1 config-only 切换 | `[model_providers.*]` 内 `experimental_bearer_token` 为正常形态；`auth.json` 仅官方登录；`extract_common_config` 会自动剥离该字段，不入模板 |
| 按 3.20.1 config-only 迁移（删 auth.json）后 Codex 回默认登录页 | 桌面版/部分构建以 `~/.codex/auth.json` 是否存在判定登录态；删掉后即使 `config.toml` 有 `experimental_bearer_token` 也无效（手动注释掉等同未生效）；3.20.3 未改变直切行为 | 恢复/保留 `auth.json`（`OPENAI_API_KEY`）；`~/.cc-switch/settings.json` 设 `preserveCodexOfficialAuthOnSwitch=true`；live config 中的 token 可保留或注释，DB 模板仍按 3.20.1 形态保存 |
| 统一供应商同步后子卡的用量脚本/通用配置勾选/排序丢失 | 3.20.3 之前的同步用统一供应商生成的 `meta`/`sort_index` 覆盖子卡（`{}` + NULL）；3.20.3 起保留，但**已丢的值不会自动恢复** | 升级到 3.20.3 后重填一次；通用配置勾选先用 `common-config status` 查看（未勾选/自动推断），需要时 `common-config enable`（先过幂等审查） |
| Codex/Gemini/Grok Build 的代理重试/超时与 Claude 不一致 | 3.20.3 之前退出时把 Claude 的每应用代理设置串写给其它应用；本版只止住新串写 | 到各应用代理设置里复核一次，把不符合预期的重试/超时改回来（旧值不会自动恢复） |
| Codex 长任务在一句进度汇报后停止 / DeepSeek 无限复读 | Chat 上游的 Responses→Chat 转换把 commentary 与紧随的工具调用拆成两条 assistant 消息，上游提前 `stop`（#7280 / #5860 同根因） | 升级到 3.20.3；升级后 Chat 上游卡首次请求会经历一次前缀缓存未命中（请求字节变化，之后稳定） |
| Claude Code 每个 token 刷出空 Thought 块 | 上游每个 chunk 带空 `reasoning_content` 占位（#7227） | 升级到 3.20.3（代理层修复，无需改配置） |
| Claude Code 请求 400（工具 schema 校验） | Artifact 工具灰度正则不被严格网关接受 | 在 CCS 供应商快捷开关里打开“禁用 Artifact 工具”（写 `env.CLAUDE_CODE_DISABLE_ARTIFACT = "1"`） |
| Codex 把图片替换成 `[Unsupported Image]` | 3.20.3 之前 DeepSeek 官方目录按纯文本确认表处理 `deepseek-flash` | 升级到 3.20.3 并在 DeepSeek 卡上**切走再切回**重建 catalog（该目录现支持视觉输入） |
| 代理托管 OAuth 卡（xAI OAuth / GitHub Copilot）切换被拒 | 这类卡本身无密钥（本地代理逐请求注入令牌），而卡上仍带 0.149 之前模板的 `requires_openai_auth = true`，v3.20.1 的无密钥安全闸把它当成“会回落到官方登录” | 3.20.2 起对 `providers.meta.provider_type` = `xai_oauth` / `github_copilot` 的活跃表强制 `requires_openai_auth = false`（预设源头同步，存量卡下次切换自愈）；本技能 `check --strict` 会点名该标志，`repair --target provider --mode codex-0149 --apply` 可提前改 false；**Codex OAuth 不适用**（官方登录即其凭据） |
| 接管后 Codex 停在登录屏（旧版） | 直切第三方删掉了 `~/.codex/auth.json`，而卡上仍是 0.149 之前的 `requires_openai_auth = true` | 3.20.2 已修：接管按 Codex 会观察到的登录状态覆盖该标志（`file` 跟随 auth.json、`ephemeral` 记未登录、`keyring`/`auto` 保留原值、auth.json 缺失/损坏视为未登录且不再写入失败）；旧版可手动改 false 或打开保留开关 |
| catalog 类修复看不到效果 | catalog 只在**切换供应商**时重建 | 在受影响的卡上切走再切回一次即可（DeepSeek MCP 可见性、`supports_parallel_tool_calls` 回填、`deepseek-flash` 视觉模态、`glm-5.3` 纯文本均属此类） |
| 重新导入预设才算生效（例：GLM 直连报 400 unknown variant custom；Kimi 想走原生 Responses） | 预设改动只影响**新建**供应商，存量卡保存的是创建时的快照 | 按需重新导入该预设（智谱 GLM 自 3.20.2 起改指官方 Responses 端点 `/api/v1`；Kimi 自 3.20.3 起改 `openai_responses`，也可只在编辑页把“上游格式”改成 Responses——注意 Kimi 开放平台 Tier 0 限 3 次/分钟）；例外：PPIO、JieKou、Novita 的模型列表地址按卡片 Base URL 反查，存量卡无需改动 |
| 编辑或切走 Codex 供应商后已保存的 API Key 消失 | 3.20.4 之前 CCS 用 live 的空 auth 覆盖了 DB 里的 `auth.OPENAI_API_KEY`（#7434）；修复只防新增 | 升级到 3.20.4；若 provider 表里仍有 `experimental_bearer_token`，`check --strict` 会点名，`repair --target provider --mode codex-key --apply` 可回填；两处都没有时在 CCS 里重填，并检查用量脚本是否被重置 |
| 绑定了已删除 ChatGPT 账号的 Codex 卡切不走/改不了 | 账号被删后绑定检查失败（#7395） | 升级到 3.20.4，在卡片上“选择账号”重绑；重绑前无法开启接管，启动恢复会关闭 Codex 接管（`~/.codex/auth.json` 不动） |
| Codex 0.154+ 经 Chat 网关整轮 400 / 一张截图后会话每轮都失败 | `additional_tools` 被当成消息生成 `content: null`（#7454）；`detail:"original"` 只在 Responses 合法（#7476）；无描述工具发 `description: null`（#7319/#7378） | 升级到 3.20.4（已坏会话自动恢复）；升级后相关请求有一次前缀缓存未命中，之后稳定 |
| 打开 CCS 提示词列表后 DB 里的提示词被 live 文件覆盖 | 3.20.4 起打开列表会读回 live 文件（`CLAUDE.md`/`AGENTS.md` 等）的外部修改（#7194，Pi 除外） | 维护提示词时用 `prompt-set` 写 DB；先确认 live 文件内容就是要保留的内容，再打开列表 |
| 升级 3.20.4 后“隐藏 AI 署名”显示未勾选 | 新判定额外要求 `attribution.sessionUrl = false`，旧格式不带该字段（#7053） | 重新勾选一次（会自动补 `sessionUrl:false`） |
| 3.20.4 升级后部分预设/端点/计价与预期不同 | AICodeWith 的 Codex 端点改为 `/v1`（存量卡是创建时快照）；DeepSeek V4 Pro 撤回调价、回到高峰档；`Ling-2.6-1T` 转纯文本 | 存量 AICodeWith 卡手动改端点或重新导入预设；其余是官方行为，无需额外操作 |
| MiniMax Code（mcode）提示词写入失败 / CCS 找不到数据目录 | 提示词按 UTF-8 字节限 32 KiB；数据目录只认 `MINIMAX_DATA_DIR`/`MAVIS_DATA_DIR` 环境变量（都没有时用 `~/.minimax`） | 用 `prompt-set --app-type mcode`（本技能会先校验 32 KiB）；自定义目录时启动 CCS 也要带同一个环境变量；删除被 `defaultModel` 引用的供应商前先在 MiniMax Code 里换默认模型 |
| CCS 4.0 里 `common-config` 改了没效果 | 4.0 移除了“通用配置片段”：DB 里的 `common_config_*` 与 `providers.meta.common_config_enabled` 只是升级遗留 | 本技能在 schema v20 上会拒绝所有 `common-config` 命令；共享键写进客户端 live 配置（如 `~/.codex/config.toml`），供应商专属字段写卡片（`provider-block` / `provider-set-key` / `provider-env`） |
| Codex 因 MCP `type` / `timeout` / `autoApprove` / `toolCallTimeoutMs` 报错 | 旧版 CCS 或手动配置把其他客户端的字段写进 `[mcp_servers.*]`；4.0.21 起剥离 `timeout`/`autoApprove`，4.0.60 起把正数 `toolCallTimeoutMs` 换算为原生 `tool_timeout_sec`（毫秒/1000，保留小数秒），但 live 里可能残留旧值 | `check --strict`；`repair --target config.toml --mode mcp-type [--apply]`（同样执行换算）或面板关/开重写；不要手写这四项 |
| Codex 聚合模式下子 agent 读不到任务 | 新版子 agent 工具把任务加密给主 agent 的供应商，跨供应商解不开 | 在聚合设置里打开「聚合模式下子 agent 用经典工具」（`settings.json: codexStackClassicTools`，4.0.13 起默认 true），改完重启 Codex；代价是没有 `followup_task` 等新工具 |
| Windows 更新 CCS 后，隐藏应用、配置目录覆盖等设置回到默认值 | 4.0.15 之前 `settings.json` 直接覆盖写；新内容更短时旧尾部残留，随后整份解析失败并回落默认值 | 升级 4.0.15+；若首启出现 `settings.json.broken-<time>.bak`，从备份核对并重设；已丢失的旧设置不会自动找回 |
| Claude Desktop 切换直连/路由/聚合后没有变化 | Desktop 只在启动时读取配置 | 完全退出并重启 Claude Desktop；路由/聚合模式还需保持 CC Switch 运行 |
| 升级 4.0.18–4.0.22 后旧版 CCS 打不开数据库 | v21 加 `enabled_agy`，v22 加 `enabled_kimi`，v23 加 MCP `enabled_omp`，v24 加 MCP/Skills `enabled_dsh` 与 `parser_state` | 升级前保留自动备份；降级必须恢复迁移前数据库，不能用旧版直接打开新版库 |
| Kimi Code 的 MCP/Skills 已在面板勾选但原生文件没有 | 技能只改 DB 标志，CCS 负责投影到 `~/.kimi-code`；也可能 `KIMI_CODE_HOME` 指向了另一目录 | 重启 CCS 触发同步；确认启动 CCS 的 `KIMI_CODE_HOME` 与 Kimi 实际使用目录一致 |
| 直接运行 agy 没有使用 CCS 里的第三方供应商 | Agy 卡片是启动时注入，只对“使用此供应商打开终端”启动的进程生效；直接运行 agy 仍是官方 Google 登录 | 从对应卡片打开终端；不要试图用 provider-* 改全局 agy |
| Agy 的 MCP 勾选后报 SSE 不支持 | Agy 只支持 stdio 和流式 HTTP | 改用 HTTP 或 `npx -y mcp-remote <url> --transport sse-only` 桥接为 stdio；不要手改共享目录绕过校验 |
| 修改 Agy 定制后 Antigravity IDE 也受影响 | CLI、桌面版和 IDE 可能共用 `~/.gemini/config` | 操作前明确要影响哪个应用；只改指定用户所需的 MCP/Skills/Prompt，并在重启 IDE/agy 后复核 |
| Kimi 多供应商中某些卡不能删除 | 默认模型或子代理仍引用该供应商 | 先在 Kimi Code 里把默认模型/子代理换掉，再从 CCS 移除；官方多账号由授权中心管理 |
| OMP 技能面板显示“启用”但数据库没有 `enabled_omp` | OMP 与 Pi 一样按原生技能目录存在与否判定 | 用 CCS/技能同步创建原生目录；不要试图给 `skills` 增加不存在的 DB 列 |
| OMP 的 `models.yml` 保存失败 | 文件含 anchors、tags、flow YAML 或其他无法安全重写的语法 | 在 CCS 原生供应商编辑器或 OMP 中手改；通用 `provider-*` 命令会拒绝 |
| DSH 的 Web/Desktop 供应商副本不一致 | 两份 `cordis.patch.yml` 被手动改成了不同内容 | `dsh-provider-set/remove` 会拒绝避免覆盖；先在 DSH/CCS 修复副本一致性 |
| DSH 的 home patch 覆盖供应商 | `$DSH_HOME/cordis.patch.yml` 里有 `llm-pi-ai` 非空 config，会覆盖每个 profile | 先从 home patch 移除该配置，再使用 `dsh-provider-set` |
| DSH profile 使用 `!!js`、anchors 或 aliases | DSH 会动态执行/复用 YAML 值，Python 文本写入无法保证语义 | 工具会拒绝；在 `cordis.patch.yml` 原生编辑器里处理 |
| DSH 第三方供应商全部消失 | 模型 `modalities.input` 含 `pdf` 等 `llm-pi-ai` 不接受的值，整张供应商节点校验失败（#9116） | 使用 v1.5.1+ 的 `dsh-provider-set`，它会只保留 `text`/`image` 并告警；已有坏配置在 CCS 4.0.24+ 原生编辑器或本技能重写 |
| DSH headless 报 `MISSING_CREDENTIAL` | 自带 headless profile 关闭了 `.credentials.yaml`，Key 只存在凭据库时不可见 | CCS 4.0.26+ 会补 `- id: credentials` 和 `disabled:false`；本技能仅在用户未显式配置该条目时做同样处理 |
| DSH 写到了错误的目录 | 只检查 `DSH_HOME`，忽略了 CCS 4.0.26+ 设置里的 `dshConfigDir`（可指向 WSL） | 使用 v1.5.1+；解析顺序为 `--dsh-home` → `dshConfigDir` → `DSH_HOME` → `~/.dsh`，`doctor` 会显示最终目录和来源 |
| 配置文件是软链接，切换后链接变成普通文件或 Windows 报错 | 旧写入器替换了链接本身；Windows 原子替换可能返回 1464 | CCS 4.0.27+ 会写链接目标并保留链接；本技能 v1.5.1+ 的原子写入同样解析最终目标 |
| Skill 只运行过一次就显示“可更新” | Python 生成了 `__pycache__/` 或 `.pyc`，旧目录哈希把它们算进内容 | CCS 4.0.27+ 与本技能 v1.5.1+ 忽略隐藏文件、`__pycache__/`、`*.pyc`；不要为刷新状态手工删业务文件 |
| `content_hash` 与 CCS 对同一 Skill 显示的值不同 | 只哈希了 `SKILL.md`，而 CCS 4.0.27 按完整 Skill 目录计算 | 运行 v1.5.1+ 的 `skill-upsert` 重算；不要继续使用只覆盖单文件的旧哈希 |
| DSH 技能列表中完全看不到某个已安装 Skill | `SKILL.md` 的 frontmatter `name` 不是小写 kebab-case，DSH 加载器会告警并跳过 | 将 `name` 规范为小写字母、数字和单连字符；v1.5.3+ 的打包校验会拒绝大写名称 |
| 刷新 Skill 哈希后多个应用的启用状态被关闭 | `skill-upsert` 的 `--enable-*` 是全量标志集，省略的开关会写 0 | v1.5.3+ 更新已有技能时加 `--preserve-flags`；单开关修改用 `set-flags` |
| Codex 配置了自定义权限后，plan 模式报 `AbsolutePathBuf deserialized without a base path` | 原生配置目录里的 CCS 自有 `model_catalog_json` 仍是裸文件名（#7294） | 升级 4.0.27；下一次 CCS 写入会改成绝对路径，也可先跑 `repair --target config.toml --mode codex-catalog-path --apply`。WSL/UNC 目录保持裸文件名 |
| 把 `[agents].max_threads` 写进供应商卡，切换后时有时无 | 4.0.25 起该键是 Codex 全局设置，只保存在 live `config.toml` 并跨供应商保留 | 从 provider card 删除；在 CCS 供应商表单/Codex live 配置里设置。`check --strict` 会拦截 provider card 中的该键 |
| Codex 0.167 每次启动提示 `disable_response_storage` 无法识别 | 该设置已从 Codex 删除；旧 provider 模板或 live 配置仍残留 | CCS 4.0.28 下次切换会清掉 live 行；也可用 `check --strict` 检测，再执行 `repair --mode codex-0167` 清理 live/provider |
| Codex 直连切换后旧会话只能查看、不能继续 | Codex 0.167+ 按 provider id 分组；直连且未统一历史时，官方 `openai` 与第三方 `custom` 互相切换不会共用续接组 | 使用路由/聚合，或在 CCS 设置中开启“统一 Codex 会话历史”；`doctor` 会在 direct + split 时告警 |
| 开启“暂停使用官方登录”后在直连模式没有效果 | 4.0.28 的该开关只改 route/stack 的代理契约，直连不受影响 | 切换到路由/聚合后开启，并彻底退出、重新打开 Codex |
| 把 4.0.28 路由的 `openai_base_url` 当成旧误路由并迁移成 custom | 有 ChatGPT 登录且未统一历史时，第三方路由故意使用内置 `openai` 桶，地址指向 CCS 本地路由，凭据由路由替换 | 只把它当作 `openai_base_url` 误路由，当目标不是回环/本地 CCS 路由或同时带有不应出现的顶层 token；`repair --mode codex-0149` 会识别本地契约 |
| `settings.json` 里额度保护写着 false，但界面可能已经开启 | 4.0.28 对旧设置做一次性默认开启迁移，标记未落盘前 raw JSON 与运行时有效值不同 | 以 `doctor` 的 `quota_protection=on/off` 为准；有 `(pending default-on)` 时 4.0.28 运行时按开启处理 |
| `doctor --audit` 通过，但 MCP 实际连不上 | 结构审计只比较 DB/provider/live 三处配置，不执行本地命令或不访问远端；4.0.25+ 才提供实际连通性测试 | 在 CCS MCP 页面点“检查连通性/测试连接”；不要用未知 MCP 的启动来证明配置有效 |
| 打开「压缩 Codex 历史会话」后别的工具读不到会话 | 7 天以上会话被压成 `.jsonl.zst`，直接读 raw `.jsonl` 的工具看不到 | 属于预期行为：压缩会话在 CCS 里照常可读，Codex 继续时会自动解压；需要被第三方读取时不要开该开关 |
| 升级 4.0 后旧触发的问题还在 | 部分修复（Codex 模型目录、会话分组、MCP `type`）要等 CCS 下一次写入才生效 | 升级后切换一次供应商；已有 MCP 配置重新同步一次；时间 MCP 预设改为 `uvx mcp-server-time`（存量需手改） |
| 4.0 里找不到设置项 | 4.0 移除了供应商成本倍率、连通性检查高级设置、Claude 的 Teammates 与最大强度 | 已写入配置的环境变量不会被自动删除；需要时用官方端点的默认值或在会话里用 `/effort max` |
| Claude Code 聚合模型在 `/model` 里看不到 | Claude Code < 2.1.243 不支持 `modelPicker` | `claude --version` 检查并 `claude update`；Codex 聚合列表变化后按提示重启 |
| 对 live `config.toml` 跑 `repair --mode live-only` 后 Codex 配置大面积消失 | 该模式本意是清掉"混进供应商卡的 live 段"，但对 live 配置执行时会把 `[plugins]`（含 20 个插件子表）、`[marketplaces]`、`[projects]`、`[desktop]`、`[features]`、`[memories]`、`[windows]`、`[sandbox_workspace_write]`、`[shell_environment_policy]` 共 46 段当成多余内容删掉（实测 7197 → 3594 字节） | v1.7.0+ 对 `--target config.toml --mode live-only` 直接拒绝并提示改用 `--target provider --provider-id <id> --mode live-only`；清 live 请用 `mcp-type` / `codex-0167` / `codex-catalog-path` 或 `--mode both` |
| DSH 第三方供应商在 CCS 里整段消失 | `cordis.patch.yml` 被别的 YAML 工具保存后，思考档位里的 `off` 变成 `false`；DSH 见到一个非法档位键就判整段供应商配置无效（上游 #9785） | 升级 CCS 4.0.38（读写时都会纠正）；本技能 v1.7.0+ 的 `dsh-provider-set` 写入前同样规范化，`check --strict` / `doctor` 会先报出 `false` 键、非法档位、非 string/null 值 |
| 供应商卡或 MCP 条目突然"改不动、也启用不了" | CCS 4.0.37+ 对 `settings_config` / `server_config` 解析失败的条目**原样保留**：不可编辑、不可启用，只可单独删除，故障转移会跳过它（#9767）；累加式应用的全量同步会直接报错 | 先看 `doctor --audit` 的 `unreadable entries` 段确认是哪一行；要修就手工重建该条目（不要指望改它），要放弃就单独删除。`check --strict` 也会点名 |
| 手工刷新 repo 技能后，CCS 把它指向了 GitHub | `skill-upsert` 旧版不写 `repo_host`，`NULL` 会被按 `github.com` 读；条目实际来自 GitLab/Gitea/Forgejo | v1.7.0+ 用 `skill-upsert --repo-host <host>` 写入；`doctor` 的 `skills repo_host:` / `skill_repos host:` 可核对分布。非公开仓库令牌存系统凭据管理器，不要从库里找 |
| 备份出来的 `cc-switch.db` 打不开新表/退回旧 schema | 4.0.40 起主库是 WAL 模式；直接 `copy` 主文件只拿到最后一次 checkpoint，`-wal` 里的提交全丢（实测字节拷贝读到 `user_version=27`、skills 24 列，真实库是 v29、26 列） | v1.8.0+ 用 `snapshot`（内部 SQLite backup API，和 CCS 自己的 `rusqlite::backup` 一致）；`doctor` 打印 `db journal_mode:` / `sidecars=`；`diff` 会先打印 `schema user_version: backup=… current=…`，旧仓备份会告警 |
| 改了 `~/.cc-switch/skills` 里的技能，CCS 里却没变 | `settings.json` 的 `skillStorageLocation=unified` 时源目录是 `~/.agents/skills` | 先看 `doctor` 的 `skills_dir: … source=settings.json:<值>`；v1.8.0+ 的 `skill-upsert` 与 doctor 用同一解析，不要写死 `<cc-home>/skills` |
| CodeBuddy 里 CCS 写的自定义模型整批消失 | `models.json` 必须是严格 JSON；带注释或尾逗号时 CodeBuddy 会忽略整份文件 | 不要在 `CODEBUDDY_CONFIG_DIR/models.json` 里加注释；本技能拒绝直接编辑该文件，改模型走 CCS 界面 |
| 在 `~/.zcode/v2/config.json` 里改供应商没有任何效果 | 4.0.44 的 ZCode 个人供应商层在 `v2/provider_config.json`（`config.modelConfigRules` + `providerOrder`），CCS 从不写 `v2/config.json` 的 provider 字段 | 用 CCS 界面改；本技能只接管 `cli/config.json` 的 `mcp.servers` 与 Skills/提示词，供应商编辑会被拒绝 |
| 明明合法的 YAML 却被报「档位不合法」，一次几十条 | v1.8.0 及更早的 `dsh` 审计不解析 YAML，只按「值是否以引号开头」猜类型，于是裸写 `high: high`、裸 `off:` 键、flow map `{off: null, high: high}`、带引号的 `"off"` 键、`!!str null`、块字符串、行尾注释、锚点全被判为有问题（实测每类各 1 条误报） | v1.8.1+ 用 PyYAML（按 YAML 1.2 core，与 DSH 的 `yaml.JSON_SCHEMA` 一致）真正解析，分「YAML 语法 / 字段规范 / 模型语义」三层判断；没装 PyYAML 时明确说「这项审计没有执行」，不退回猜字符串 |
| 报「档位不合法」但指向的是嵌套字段名 | 旧实现逐行扫文本，把 `high:` 下面缩进的 `wire: high` 也当成档位 | v1.8.1+ 基于解析后的对象判断，`modelOverrides` 一并覆盖 |
| `mcp-upsert` 把一条读不出来的 MCP 记录直接覆盖掉了 | v1.8.0 的 `mcp-upsert` 只校验新值，`UPDATE` 前不读旧行；`set-flags` 也能不看内容直接把坏行打开，与「不会覆盖不可读条目」的承诺冲突 | v1.8.1+ 两者都会先判断旧行是否可读：`mcp-upsert` 拒绝并提示 `--force`，`set-flags` 拒绝「打开」但允许「关闭」（关掉是用户唯一能自救的途径） |
| `check --strict` 只因「有不可读条目」就退出码 2 | 旧实现把所有审计结果一视同仁，告警也被当成致命错误，而不可读条目是 CCS 4.0.37+ 的正常状态（只需在 CCS 里删掉或重建） | v1.8.1+ 分致命/告警：致命才退出 2，告警打印后继续；`doctor --audit` 同样分组但永远退出 0；`repair` 以只读建议模式运行，不会因为「有损坏」而拒绝修复（否则无法自救） |
| 审计工具自己把数据库写成了一半 | v1.8.0 及更早的检查命令都用可写连接打开数据库（`sqlite3.connect`），在 WAL 模式下会顺手创建 `-wal`/`-shm` | v1.8.1+ 的 `doctor` / `check` / 各审计函数统一用 `mode=ro` 的只读连接打开 |
| 某条记录的 JSON 是数组或 `null`，整个审计直接崩掉 | 旧代码 `json.loads(...).get(...)`，顶层不是对象时抛 `AttributeError: 'list' object has no attribute 'get'` | v1.8.1+ 先判断顶层类型，非对象按「不可读条目」报告并跳过，不再中断整轮检查 |
| `doctor --audit` 显示 MCP「一致」，Codex 里却跑不起来 | 旧实现只比三方的**服务器名字集合**，同一个名字下命令被换掉也看不出来 | v1.8.1+ 改比**启动定义**（`command`/`args`/`url`/`cwd`），逐条打印双方各在跑什么；`type`、超时、`env`/`headers` 的存法差异**故意不报**（与能否启动无关），live 文件只比名字（Codex 会重写运行时路径） |
| 在别处直接运行 `agy`，用的还是 Google 登录而不是我选的第三方卡 | 4.0.45 之前 Antigravity 供应商卡是**终端启动式**的，只注入 CCS 卡片「使用此供应商打开终端」启动的进程；4.0.45 起改成**切换式**，写 `~/.gemini/config/config.json` 的 `gateway`，直接运行 agy 也会用这张卡 | 确认 `gateway.enabled` 为 true 且 `gateway.apiKey` 非空；桌面版只在启动时读文件，切换后重启。v1.9.0+ 文档与拒绝文案已按切换式描述 |
| 切换 Antigravity 供应商后，桌面版还是老账号 | 桌面版只在启动时读 `~/.gemini/config/config.json` | 切换后重启 Antigravity 桌面版；`agy` CLI 不需要 |
| 换台机器恢复云同步后，加密的备份解不开 | 4.0.47 的 `encryptionKey`（AES-256-GCM）只存在本地、**不随云同步上传**，忘了也无法找回 | 不要把 `encryptionKey` 抄到别处；换设备要在新设备上重新填写同一个密钥 |
| Qoder 配置改了却没生效，或改到了另一个版本 | 国际版（`~/.qoder`）与国内版（`~/.qoder-cn`）是**两份独立配置**，CCS 只写设置 `qoderEdition` 选中的那一个；未选过时按界面语言（中文 → 国内版） | 先看 `doctor` 的 `qoder_home: … edition=…`，确认容器后再改；v1.9.0+ 已支持 `--qoder` 标志 |
| Qoder 的自定义供应商被整份拒绝 | `<data-dir>/settings.json` 是 JSONC，注释必须保留；`type`/`protocol`/`authType`/`baseUrl` 与供应商 id 都被整体校验（id 白名单，且不能叫 `qoder`/`constructor`/`prototype`） | 走 CCS 卡片编辑；本技能拒绝 `provider-*` 编辑 qoder |
| 配置文件开头带 BOM 时，审计突然一条都报不出来 | v1.8.1 及更早的若干读取用裸 `encoding="utf-8"`，BOM 会让 `[mcp_servers.x]` 解析成 `[None]`、MCP 定义变成 `{}`、`type` 检查 0 命中，`tomllib` 还会直接报错 | v1.9.0+ 全部按 `utf-8-sig` 读；不要为了绕开它去删 live 配置里的 BOM |
| 设了「应用配置」里的目录，改动却不生效 / 改到了旧路径 | 4.0.49 起每个应用都能单独指定配置目录，且**优先于该应用自己的环境变量**（只展开开头 `~`）；本技能 v1.10.0 之前只认环境变量，会一边读旧目录一边被 CCS 写到新目录 | 先看 `doctor` 的 `config dir overrides:` 与对应 `…_home: … dir_source=…`；v1.10.0+ 全部路径解析都跟随设置 |
| WorkBuddy 的改动没落在我预期的目录 | 4.0.52 把国际版（`~/.workbuddy-ai`）与国内版（`~/.workbuddy`）合并成一个应用，由 `workbuddyEdition` 决定，未设置时按界面语言（中文 → 国内版）；两个版本是**两份独立数据** | 看 `doctor` 的 `workbuddy_home: … edition=…`；要换版本就在 CCS 设置里改 `workbuddyEdition` |
| `doctor --audit` 不再报 `node_repl` / `computer-use` 的 MCP 漂移，是不是漏检了 | 4.0.53 起它们是 **Codex 自管条目**（`CODEX_UNMANAGED_MCP_SERVERS`），Codex 会按自己的版本化运行时路径重写；CCS 与 `doctor --audit` 都故意跳过 | 不是漏检：要开/关就在 Codex 里改，别用 `mcp-upsert` 接管（那正是反复弹 UAC 的成因） |
| Codex 报 `modelProviderNotConfigured`，旧会话打不开 | Codex 0.168+ 用会话创建时记录的 `model_provider` 续接；CCS 4.0.53 之前会把所有第三方卡改成 `custom` 并删掉用户自己那张表 | 用 4.0.53+：只有 CCS 自建卡写 `custom`，其它 id 原样保留；本技能的 `repair --mode codex-0149` 也不改写非活跃表 |
| 合法卡片被报「`model_provider = "gcp"` 缺表」 | Codex 0.177 把 `gcp` 与 Bedrock 一起当作内置供应商（保留 id 恰好六个）；v1.9.0 及更早的技能只认 0.148/0.149 的名单 | 升到 v1.10.0+；`gcp` 卡不需要也**不应该**建 `[model_providers.gcp]` 表 |
| OpenCode 的 MCP 列表里多出 `servers`、`timeout` 两条 | OpenCode v2 把 MCP 放在 `mcp.servers` 下、`mcp.timeout` 是共享默认值；把 `mcp` 当扁平映射读就会把它们当成两个服务器 | 4.0.53 起 CCS 两种写法都读、按文件既有写法写；手改时别往 `mcp` 顶层塞服务器 |
| Antigravity 里列表能看到 skill，打开却报 `Matches hardcoded system protection boundary rule` | `~/.gemini/config/skills/<name>` 是符号链接/Junction，指向外部（如 `<cc-home>/skills`）；agy 1.5.29+ 解析后拒绝边界外链接，Windows 还跳过 NTFS reparse point | 升级 CCS 到 4.0.58+ 并启动一次（自动把 CCS 建的链接换成真实目录副本）；手工处理就删掉链接、复制真实目录。`doctor` 的 `agy_skills:` 行会列出仍为链接的条目 |
| Antigravity 第三方卡生效时额度刷新不查 Google、只显示上次结果 | 4.0.54 起网关卡生效时 agy 不登录 Google，CCS 不再查询官方额度：5 分钟内复用缓存，否则提示切回官方卡 | 切回官方卡「Antigravity」（没有可见官方卡时 CCS 会自动补一张）再刷新额度；网关与 Google 登录互斥 |
| Codex 开终端报 `unknown configuration field: model_supports_reasoning_summaries` | 4.0.54 之前 CCS 开终端时经 `-c` 传 `model_supports_reasoning_summaries`，而 Codex 0.177 不再认这个覆盖键 | 升级 CCS 到 4.0.54+；不要往供应商卡或 live config 里加这个键 |
| Kimi 或阶跃的预设模型报错/不存在（如 `k3`、`k3-256k`、`step-5-preview`） | 4.0.57 起 Kimi 预设换 K3.1 Pro（`k3`/`k3-256k` → `k3.1-pro`/`k3.1-pro-highspeed`），4.0.59 起 Step Plan 的 `step-5-preview` → `step-5`；**换新只影响新建卡，存量卡保留旧快照** | 在 CCS 里编辑该供应商，手动把模型 ID 改成新值 |
| 在 Qoder 里停用了某个 skill，CCS 一启用又回来了 | Qoder 用 `settings.json` 的 `skills.disabled` + `skillOverrides` 停用目录仍在的 skill；CCS 启用时会清掉该 skill 的停用标记 | 要长期停用就在 Qoder 里停，或在 CCS 里关掉该应用的 skill 标志 |

| Codex 保存正在用的官方卡后 `/model` 选择和思考强度丢了 | CCS 4.0.62 之前保存会清空客户端临时选择；4.0.62 起官方卡保留全部模型字段、第三方卡仅保留 `*reasoning_effort` 字段 | 升级 CCS 4.0.62+ 后在 Codex 里重新选择；切走/云同步/进出代理仍会清空，属正常 |
| 官方卡里出现 `[model_providers.custom] supports_websockets = false`，怀疑被写坏 | 4.0.62 的合法键：开启「统一 Codex 会话历史」时官方镜像按显式偏好写入；默认视为 true | 不要当垃圾键删除或手改；要改这个偏好请在 CCS 里操作 |
| 切换 Antigravity 账号报错 / 切完额度或当前卡对不上 | 4.0.61 起路由/聚合模式下禁止切换账号；直连切换会一并切到目标官方卡并清网关，当前卡随实际登录账号对齐 | 先在 CCS 里退出路由/聚合回到直连再切账号；只在 `agy` 终端里用它的 `/login`、`/logout` |
| 聚合切回直连后旧 Codex 会话 404 | 4.0.61 起第三方路由的聚合历史改用 `code_mode_only` 行的 comp_hash | 先在聚合里再发一条再切回直连；已卡住就选可用模型发一条（会报错）→ `/compact` → 完全退出重开 Codex |
| Gemini 4 Argon 模型不可用 | 4.0.60 起 Gemini 4 Argon 已停用，新预设改用 `gemini-4-carbon`，存量卡保留旧快照 | 编辑该供应商把模型 ID 改成 `gemini-4-carbon` |
| 升级后用量页速度数字变高 / Codex 模型名后出现闪电 | 4.0.62 起未开路由时 Claude Code/Codex 输出速度扣除了首字等待（历史行重算）；Ultrafast 名称带闪电并按 Ultrafast 价估算 | 是算法变化不是故障，无需处理 |
| 用量设置没动却每次查额度都启动 agy | 在用量设置里点过 Antigravity 官方供应商的「保存」会打开自动查询（4.0.60） | 把「自动查询间隔」改回 0；额度只在需要时手动刷新 |
| Skills 页里某条显示「文件缺失」 | 主副本被手动删掉（4.0.61 起显式提示） | 可在 Skills 页批量移除这些记录（只删 DB 记录、保留应用侧文件），或重新安装该 skill |
