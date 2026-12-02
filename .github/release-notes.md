# v1.8.1 增量更新

修复 v1.8.0 中校验层的可靠性问题（来自真实用户反馈的逐条核对结果）。**不涉及 CCS 版本要求变化**：仍是 CC Switch 4.0.44 / Codex 0.169 / schema v29。

## 安全与正确性

- **【P0】DSH 思考档位审计改为真正解析 YAML**：旧实现不解析 YAML，只按「值是否以引号开头」猜类型，导致合法的 YAML 被大面积误报——裸写 `high: high`、裸 `off:` 键、flow map `{off: null, high: high}`、带引号的 `"off"` 键、`!!str null`、块字符串、行尾注释、锚点，各自都会报出一条不存在的错误。现在用 **PyYAML** 解析，并剔除 YAML 1.1 的 `on/off/yes/no` 隐式布尔规则，与 DSH 实际的 `yaml.JSON_SCHEMA` 语义一致。**新增可选依赖 PyYAML**（`pip install pyyaml`）：未安装时相关命令会明确说明「这项审计没有执行」，不会退回猜字符串，其余功能全部照常。
- **【P1】审计分三层**：YAML 语法 → 字段规范（未知档位、非 `string | null` 值、空字符串、`off` 以外的 `null`）→ 模型语义（`{}`、顶层 `null`、只提供 `off` 的映射，DSH 三者都会拒绝）。此前只有第一层的一部分，语义层的五类问题全部漏检。同一套检查同时覆盖 `models` 与 `modelOverrides`。
- **【P1】写入不再静默丢键**：`dsh-provider-set` 遇到无法**无损**规范化的输入（非法档位、错误类型）直接拒绝并说明原因，而不是把键丢掉；确实需要改名的（`false` → `off`）会打印 `[WARN]` 说明改了什么。写入前还会用同一套检查校验**最终候选结果**，避免「写进去的东西 DSH 不认」。
- **【P1】不可读条目不会被覆盖或误启用**：`mcp-upsert` 在覆盖前先判断旧行能否解析，不能则拒绝并提示 `--force`；`set-flags` 拒绝对不可读条目「打开」，但仍允许「关闭」（关掉是用户唯一的自救途径）。此前两者都能悄悄毁掉一条 CCS 4.0.37+ 才刚保护起来的坏行。
- **【P1】审计结论分致命 / 告警**：`check --strict` 此前只要有任何发现就退出码 2，把「CCS 4.0.37+ 正常保留的不可读条目」也当成致命错误。现在**致命才退出 2**，告警打印后继续；`doctor --audit` 同样分组但始终退出 0；`repair` 以只读建议模式跑同一份审计，永远不会因为「有损坏」而拒绝执行（否则无法自救）。
- **【P1】检查改用只读连接**：`doctor` / `check` / 各审计函数统一用 `mode=ro` 打开数据库，不再在 WAL 模式下顺手创建 `-wal`/`-shm` 文件。
- **【P1】非对象 JSON 不再让整轮审计崩溃**：某行 `settings_config` 是数组或 `null` 时，旧代码在 `.get()` 处抛 `AttributeError`；现在按不可读条目报告并跳过。
- **【P2】`doctor --audit` 的 MCP 三方对比改比定义**：此前只比三方的服务器名集合，同一个名字下命令被改掉也看不出来。现在比较 `command` / `args` / `url` / `cwd`，并打印双方各自在跑什么（如 `provider card runs \`cmd /c npx ...\`, panel has \`uvx ...\``）。下列差异**故意不报**，因为它们与「能不能启动」无关：`type`（CCS 4.0 写 Codex 配置时剥离、面板里仍留着 `stdio`）、`startup_timeout_sec` / `tool_timeout_sec`（`120` / `120.0` / `"120"` 混用）、`env` / `headers`（卡片按 TOML 字面量存，`"'v'"`）。live 配置文件只比服务器名，不比定义——Codex 自己会重写其中的运行时路径。
- **【P2】预检范围显式化**：审计目标改由 `PREFLIGHT_TARGETS` 按子命令名查表，`skill-upsert` / `prompt-set` / `set-flags` 不再传空目标列表（等于没审）；`--force` 的语义从「跳过审计」改为「降级为打印后继续」，仍会显示被忽略的问题。
- **【P2】`references/operations.md` 的备份模板改用 `snapshot`**：原来给的是 `Copy-Item` / `cp` 裸拷贝数据库，与 v1.8.0 的 WAL 说明自相矛盾。

## 测试

新增 20 个回归用例（合计 **117** 个），覆盖：合法 YAML 的 11 种写法零误报、三层检查的各类非法输入、`modelOverrides`、写入拒绝与 `[WARN]` 改名、不可读条目的覆盖/启用拦截、致命与告警的分级退出码、预检目标表完整性、只读连接拒写、非对象 JSON 不崩溃、MCP 定义比对、文档模板。

## 升级 / 安装

- 覆盖安装：解压后整体替换技能目录（`~/.cc-switch/skills/CCSwitch-operations`）即可，无需其它步骤。
- 建议顺手装可选依赖：`pip install pyyaml`（只有 DSH 审计需要；不装也能用，只是该审计会明确跳过）。

## v1.8.1 Incremental (English)

Fixes the reliability problems in the v1.8.0 validation layer, verified item by item against real user feedback. **No change to the supported CCS version**: still CC Switch 4.0.44 / Codex 0.169 / schema v29.

- **[P0] The DSH thinking-level audit now parses YAML for real.** The old code did not parse YAML at all — it guessed a value's type from whether it started with a quote, which produced a false positive for every legal way of writing the map: a bare `high: high`, a bare `off:` key, a flow map `{off: null, high: high}`, a quoted `"off"` key, `!!str null`, a block scalar, a trailing comment, an anchor. It now parses with **PyYAML**, with the YAML 1.1 `on/off/yes/no` implicit booleans removed so the result matches what DSH's `yaml.JSON_SCHEMA` actually sees. **New optional dependency: PyYAML** (`pip install pyyaml`); when it is missing the commands say the audit did not run instead of falling back to guessing, and everything else keeps working.
- **[P1] Three-layer audit**: YAML syntax → field schema (unknown level, non-`string | null` value, empty string, `null` on a level other than `off`) → model semantics (`{}`, a top-level `null`, a map offering nothing beyond `off` — DSH rejects all three). Previously only part of the first layer existed and all five semantic cases were missed. The same checks cover `modelOverrides` as well as `models`.
- **[P1] Writes no longer drop keys silently.** `dsh-provider-set` refuses input it cannot normalize **losslessly** (unknown level, wrong type) instead of dropping the key, and reports a genuine rename (`false` → `off`) as `[WARN]`. The candidate provider is validated before writing, so a value DSH would reject cannot be written in the first place.
- **[P1] Unreadable rows cannot be overwritten or switched on.** `mcp-upsert` checks whether the existing row parses before replacing it and refuses (pointing at `--force`) when it does not; `set-flags` refuses to turn an unreadable row *on* while still allowing *off* — switching it off is the only way a user can recover. Both used to destroy a row that CCS 4.0.37+ had just started protecting.
- **[P1] Findings are split into blocking errors and advisory warnings.** `check --strict` used to exit 2 on any finding, including the unreadable rows that CCS 4.0.37+ keeps by design. Now only errors exit 2, warnings are printed and the run continues; `doctor --audit` groups the same list and always exits 0; `repair` runs the audit in advisory mode and never blocks on the damage it exists to clear.
- **[P1] Inspection opens the database read-only**, so `doctor` / `check` no longer create `-wal`/`-shm` files as a side effect.
- **[P1] A non-object JSON row no longer crashes the whole audit** (an array or `null` used to raise `AttributeError` at `.get()`); it is reported as an unreadable entry and skipped.
- **[P2] `doctor --audit` compares MCP definitions, not just names.** It compares `command` / `args` / `url` / `cwd` and prints what each side actually runs (e.g. `provider card runs \`cmd /c npx ...\`, panel has \`uvx ...\``). Differences that cannot affect whether a server starts are **deliberately ignored**: `type` (CCS 4.0 strips it when writing the Codex config but the panel keeps `stdio`), `startup_timeout_sec` / `tool_timeout_sec` (`120` vs `120.0` vs `"120"`), and `env` / `headers` (the card stores TOML literals such as `"'v'"`). Against the live file only the server name is compared, because Codex rewrites runtime paths there itself.
- **[P2] Preflight scope is explicit.** Audit targets are looked up per subcommand in `PREFLIGHT_TARGETS`, so `skill-upsert` / `prompt-set` / `set-flags` no longer audit an empty target list, and `--force` downgrades a block into a printed warning instead of skipping the audit.
- **[P2] The backup recipe in `references/operations.md` uses `snapshot`** instead of a plain `Copy-Item` / `cp` of the database, which contradicted the v1.8.0 WAL guidance.

Tests: 20 new regression cases (**117** total) covering 11 legal YAML spellings with zero findings, the three-layer failures, `modelOverrides`, write refusal and the `[WARN]` rename, unreadable-row protection, severity-based exit codes, the completeness of the preflight target map, read-only refusal, non-object JSON survival, MCP definition comparison, and the documentation template.

## Update / Install

- Replace the skill directory in place (`~/.cc-switch/skills/CCSwitch-operations`); no other step is needed.
- Consider installing the optional dependency: `pip install pyyaml` (only the DSH audit uses it; without it that audit is skipped explicitly).
