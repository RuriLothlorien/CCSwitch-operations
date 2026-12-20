# v1.11.1 增量更新

本版只做文档结构整理，不改变技能行为与代码：把 `SKILL.md` 中逐版本累积的兼容性/变更历史下沉到 `references/migration.md`，让主文件回到 **65536 字节**写入上限以内，只保留当前基线、关键操作约束与参考索引。

## 变更

- **`SKILL.md` 瘦身：66,924 → 26,185 字节**（175 → 115 行；功能、命令、schema 均无变化）。
  - **当前基线**：仍为 CC Switch **4.0.59** / Codex **0.177**、schema **v31**、19 个受管应用；保留各应用最低版本、WAL、懒补列、`common-config` 已移除等当前事实，其余逐版本 schema 对照改为指向 `references/migration.md`。
  - **操作约束**：§8 改为「主动预检与当前操作约束」，只保留操作规则——预检覆盖范围与 `--force`、`repair --mode live-only` 仅限 provider、通用配置已移除、同步对象判定、先供应商原则、不确定时先读技能。
  - **参考索引**：`references/migration.md` 条目更新为「按版本发布摘要 + 按主题兼容性明细（3.20.0–4.0.59）」。
- **`references/migration.md` 新增「兼容性明细（按主题；3.20.0–4.0.59）」**：原 `SKILL.md` §8 的 62 条逐版本明细与旧版（CCS ≤ 3.20.4）`common-config` 维护说明原样迁入（47,221 → 87,585 字节）；文件原有的按版本发布摘要（覆盖 3.20.0–4.0.48 至 4.0.59 等全部历史）保持不变。
- 行为代码 `scripts/ccs_db.py` 零改动；文档回归断言同步改为校验「基线留在 `SKILL.md`、历史细节位于 `references/migration.md`、`SKILL.md` ≤ 65536 字节」。

## 升级 / 安装（Update / Install）

解压 zip 后整体替换技能目录（`~/.cc-switch/skills/CCSwitch-operations`）即可，或通过 CC Switch 的更新 / 一键导入重新安装。本版无新增依赖、无数据库变更；历史与兼容性查询请看 `references/migration.md`。

## v1.11.1 Incremental (English)

Documentation-only release — no behaviour or code change. The per-version compatibility and change history accumulated in `SKILL.md` is sunk into `references/migration.md`, bringing the main file back under the **65536-byte** write limit and leaving only the current baseline, key operating constraints and the reference index.

### Changes

- **`SKILL.md`: 66,924 → 26,185 bytes** (175 → 115 lines).
  - **Current baseline**: still CC Switch **4.0.59** / Codex **0.177**, schema **v31**, 19 managed apps, per-app minimum versions, WAL, lazy columns and the removal of `common-config`; the per-release schema mapping now points to `references/migration.md`.
  - **Operating constraints**: §8 is now "Proactive preflight and current operating constraints" and keeps only rules — preflight scope and `--force`, `repair --mode live-only` being provider-only, `common-config` removed, sync-object disambiguation, provider-first sync, uncertainty handling.
  - **Reference index**: the `references/migration.md` entry now advertises per-version release digests plus by-topic compatibility details for 3.20.0–4.0.59.
- **`references/migration.md` gains "兼容性明细（按主题；3.20.0–4.0.59）"**: the 62 topic bullets formerly in `SKILL.md` §8 plus the legacy (CCS ≤ 3.20.4) `common-config` maintenance note moved verbatim (47,221 → 87,585 bytes). The existing per-version release digests (3.20.0–3.20.4, 4.0.4–4.0.59, including 4.0.48) are unchanged.
- `scripts/ccs_db.py` is untouched. The documentation regression assertion now checks that the baseline stays in `SKILL.md`, the history tokens live in `references/migration.md`, and `SKILL.md` stays within 65536 bytes.

### Update / Install

Unzip the release asset and replace the skill directory (`~/.cc-switch/skills/CCSwitch-operations`), or update/re-import through CC Switch. No new dependency and no database change; look up version history in `references/migration.md`.
