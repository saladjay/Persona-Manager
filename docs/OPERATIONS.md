# 运维手册（Operations Guide）

本文档描述 `core/user_profile` 的运维相关注意事项，重点是：

- 版本与回滚
- 配置发布（rule_table / trait_schema）
- 数据与隐私
- 性能与容量

> 注意：当前 core 默认 store 为 `InMemoryProfileStore`，生产必须替换为持久化实现（例如 DB/Redis/对象存储等）。

---

## 1. 存储与持久化

### 1.1 默认实现
- `store.InMemoryProfileStore`：
  - 进程内存存储
  - 进程重启即丢失
  - 适合本地开发/单测

### 1.2 生产建议
- 实现 `ProfileStore` 的持久化版本（例如 Postgres/Redis/ClickHouse 等）
- 关键要求：
  - 支持 `save/load/get_version_history/query/exists/delete`
  - 提供并发控制语义（当前内存 store 使用 version 递增检测）

---

## 2. 版本与回滚

### 2.1 版本语义
- `UserProfile.version` 单调递增
- 每次 `save_profile` 会：
  - `increment_version()`
  - 将旧版本写入 version history

### 2.2 回滚
- `rollback_profile(user_id, steps)`：按历史回滚（steps=1 表示回滚到上一个版本）
- `rollback_profile_to_version(user_id, target_version)`：回滚到指定版本

注意：当前实现的回滚会生成**新版本**（不会删除历史），用于审计。

---

## 3. Stage3 更新引擎（Trait Vector）运维要点

### 3.1 更新参数
默认规则见：`trait_schema.GLOBAL_RULES`，可由初始化 `ProfileManager(trait_rules=...)` 覆盖。

关键参数：
- `ema_alpha`：平滑程度
- `max_update_delta`：单次最大变化
- `min_evidence_count`：证据阈值
- `min_consistent_direction_count`：方向一致门控
- `min_confidence_to_count`：低置信度不更新 value

建议：
- 任何规则参数调整应配套 AB test，避免整体风格漂移。

### 3.2 Freeze
- `set_trait_frozen(user_id, trait_name, True)` 用于冻结 trait（例如用户强烈声明偏好/运营强制设定）。

---

## 4. 配置发布：rule_table 与 trait_schema

### 4.1 rule_table.json
- 影响 `compile_trait_vector_to_policy`
- 建议将变更作为配置发布：
  - 走 PR
  - 评审 + 回归测试 + AB test

### 4.2 trait_schema.py
- 标准 trait 的“契约”，任何新增/删除/改名都属于 schema 变更
- 建议：
  - `SCHEMA_VERSION` 递增（语义化）
  - 同步更新 `rule_table.json`
  - 提供迁移策略（旧画像的 trait_vector 缺失时默认 0.5）

---

## 5. 隐私与日志

- `UserProfile`/tags 可能包含用户敏感偏好。
- 生产环境建议：
  - 严格访问控制（按 user_id 授权）
  - 日志脱敏：避免打印完整对话、完整 tags
  - 对外暴露接口时避免返回 `evidence` 原文（可只返回摘要）

---

## 6. 性能与容量

- `serialize_to_prompt` 等方法有 token/长度裁剪逻辑，避免 prompt 过大。
- `TraitState.evidence` / new_trait_pool 等列表字段应设置上限（当前实现：证据截断、sample_mappings 截断、review_history 截断）。

---

## 7. 事故处理建议（Runbook）

- 风格大幅漂移：
  - 回滚 `rule_table.json`
  - 回滚最近的 trait_vector 更新（`rollback_profile`）
- 单用户异常：
  - `get_version_history` 检查更新链
  - 冻结关键 trait
  - 必要时回滚到指定版本
