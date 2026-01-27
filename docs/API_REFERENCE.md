# User Profile Service（core/user_profile）接口文档（API Reference）

本文档描述 `core/user_profile/src/user_profile` 的**公共 API**（建议优先从 `user_profile` 包导入）。

---

## 1. 包入口与导出

入口：`core/user_profile/src/user_profile/__init__.py`

建议使用：

```python
from user_profile import ProfileManager, compile_trait_vector_to_policy
```

---

## 2. 核心类：ProfileManager

文件：`manager.py`

### 2.1 Profile CRUD

- `get_profile(user_id) -> UserProfile | None`
- `get_or_create_profile(user_id) -> UserProfile`
- `save_profile(profile) -> None`
- `delete_profile(user_id) -> bool`
- `profile_exists(user_id) -> bool`

### 2.2 显式标签（Tags）

- `add_tag(user_id, category, name, value, metadata=None) -> ExplicitTag`
- `update_tag(user_id, category, name, value, metadata=None) -> ExplicitTag | None`
- `delete_tag(user_id, category, name) -> bool`
- `get_tag(user_id, category, name) -> ExplicitTag | None`
- `list_tags(user_id, category=None) -> list[ExplicitTag]`
- `upsert_tag(...) -> ExplicitTag`
- `upsert_tag_with_incrementing_counter(...) -> ExplicitTag`
- `get_tag_hierarchy(user_id) -> dict`

### 2.3 行为偏好学习

- `update_from_signals(user_id, signals: BehaviorSignals) -> UserProfile`
- `learn_from_behavior(user_id, data: BehaviorData) -> list[LearnedPreference]`
- `learn_from_response_clusters(user_id, cluster_features: ResponseClusterFeatures) -> list[LearnedPreference]`
- `learn_from_user_input(user_id, preferences: list[UserInputPreference]) -> list[LearnedPreference]`
- `get_learned_preferences(user_id) -> list[LearnedPreference]`

### 2.4 会话状态（Session State）

- `update_session_state(user_id, session_state: SessionState) -> UserProfile`
- `clear_session_state(user_id) -> UserProfile | None`

### 2.5 合并视图与可解释性

- `get_merged_view(user_id, context: SessionState | None = None) -> MergedProfileView | None`
- `get_profile_summary(user_id) -> dict | None`
- `detect_conflicts(user_id) -> list[str]`
- `explain_element(user_id, element_key) -> Explanation | None`
- `explain_profile(user_id) -> dict | None`
- `get_provenance(user_id, element_key) -> dict | None`

### 2.6 Stage3：Trait Vector

- `update_trait_vector_from_mappings(user_id, mappings: list[dict], source="trait_mapping") -> UserProfile`
- `set_trait_frozen(user_id, trait_name, frozen=True) -> UserProfile`
- `rollback_profile(user_id, steps=1) -> UserProfile | None`
- `rollback_profile_to_version(user_id, target_version, search_limit=100) -> UserProfile | None`
- `get_version_history(user_id, limit=10) -> list[UserProfile]`

其中：
- `UserProfile.last_update_source` / `UserProfile.last_update_trigger_conversation_id` 用于审计最后一次更新来源。

---

## 3. 数据模型（Models）

文件：`models.py`

### 3.1 UserProfile

关键字段：
- `explicit: ExplicitTags`
- `behavioral: BehavioralTraits`
- `session_state: SessionState | None`
- `trait_vector: TraitVector | None`
- `version: int`
- `last_update_source: str | None`
- `last_update_trigger_conversation_id: str | None`

### 3.2 TraitVector / TraitState

- `TraitVector.traits: dict[str, TraitState]`
- `TraitState.value: float (0..1)`
- `TraitState.evidence_count/confidence/last_direction/direction_streak/frozen/evidence/last_updated_at`

### 3.3 Store

文件：`store.py`

- `ProfileStore`（抽象）
- `InMemoryProfileStore`（默认实现）

---

## 4. Policy Layer

文件：`policy.py`

- `load_rule_table() -> dict`
- `compile_trait_vector_to_policy(trait_vector, rule_table=None) -> PolicyResult`
- `format_policy_instructions(instructions, prefix="- ") -> str`

支持的 rule payload 字段：
- `tag` / `instruction` / `group`
- `enabled: bool`（可选）
- `priority: int`（可选）

冲突消解：
- `rule_table.json` 的 `tag_conflicts` 支持互斥 tag 选择。

---

## 5. 序列化

文件：`serializer.py`

- `ProfileSerializer`（封装在 `ProfileManager.serialize_*` 中）

输出：
- `serialize_to_prompt(user_id, max_tokens=500, language="zh") -> str`
- `serialize_to_tool(user_id, include_confidence=False) -> dict`
- `serialize_to_memory(user_id, max_tokens=None) -> dict`

---

## 6. API Facade（可选）

文件：`api.py`

如果你更喜欢“统一响应结构 + 错误码”的接口，可以使用：

- `ProfileAPI`
- `TagAPI`
- `ContextAPI`
- `UserProfileAPI`

这些 API 会返回 `APIResponse/ErrorResponse` 结构并捕获 store 层异常。
