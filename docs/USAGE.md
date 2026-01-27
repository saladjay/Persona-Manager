# User Profile Service（core/user_profile）使用手册

本文档面向工程侧，说明如何在不依赖 LLM 的情况下使用 `core/user_profile` 完成：

- 创建/更新用户画像（显式标签、行为偏好、会话状态）
- Stage3：Trait Vector 更新（mappings → 受控数值更新）
- Policy Layer：`trait_vector → rule_table.json → policy instructions`
- 序列化输出（Prompt/Tool/Memory）

> 说明：本 core 模块**不包含任何 LLM 调用**。LLM 相关内容应放在 app 层（例如 `app/services/user_profile_impl.py`）。

---

## 0. 安装与引入

此目录是一个独立 Python 包（见 `core/user_profile/pyproject.toml`）。在单仓工程中常见用法是把 `core/user_profile/src` 加入 `PYTHONPATH`。

```python
from user_profile import ProfileManager
```

---

## 1. 最小可用：创建与读取 Profile

```python
from user_profile import ProfileManager

mgr = ProfileManager()
user_id = "u_001"

profile = mgr.get_or_create_profile(user_id)
print(profile.user_id, profile.version)

loaded = mgr.get_profile(user_id)
assert loaded is not None
```

### 版本语义
- `ProfileManager.save_profile(profile)` 内部会 `increment_version()` 并保存。
- `store.InMemoryProfileStore` 会在每次保存新版本前，把旧版本 deep copy 进 `version_history`。

---

## 2. 显式标签（Explicit Tags）

显式标签属于最高优先级，常用于用户明确设定的角色/风格/禁忌等。

> 显式标签的可选值来自 `explicit_tags_2025-01-27.yaml`，
> 写入时会校验 value/code 是否在配置中（不合法会抛 `ValidationError`）。

```python
from user_profile import ProfileManager

mgr = ProfileManager()
user_id = "u_001"

# 快捷设置
mgr.quick_setup_profile(
    user_id=user_id,
    role=["恋爱教练"],
    style=["简洁"],
    forbidden=["说教"],
    intimacy=60.0,
)

# 自定义标签（支持层级 category）
mgr.add_tag(user_id, "preference", "food", "中餐")

# 查询
print([t.full_key for t in mgr.list_tags(user_id)])
print(mgr.get_tag_hierarchy(user_id))
```

如需查询可用显式标签清单/详情：

```python
from user_profile import get_explicit_tag_codes, get_explicit_tag_details

print(get_explicit_tag_codes())
print(get_explicit_tag_details("role"))
```

---

## 3. 行为偏好（Behavioral Traits）

行为偏好属于历史学习层，可用 `BehaviorSignals` 做规则更新（当前为简化实现）。

```python
from user_profile import ProfileManager, BehaviorSignals

mgr = ProfileManager()
user_id = "u_001"

signals = BehaviorSignals(
    asked_why=True,
    asked_for_examples=True,
    message_length="long",
)

mgr.update_from_signals(user_id, signals)
```

---

## 4. 会话状态（Session State）

会话状态是瞬时画像（可过期），用于承载当前对话的目标/模式/场景分析结果。

```python
from user_profile import (
    ProfileManager,
    SessionState,
    ScenarioAnalysis,
    ScenarioRiskLevel,
)

mgr = ProfileManager()
user_id = "u_001"

scenario = ScenarioAnalysis(
    risk_level=ScenarioRiskLevel.BALANCED,
    recommended_strategies=["story_snippet", "curiosity_hook"],
    avoid_patterns=["over_explaining"],
    confidence=0.7,
)

session_state = SessionState(conversation_id="conv_1", scenario=scenario)

mgr.update_session_state(user_id, session_state)
```

---

## 5. Stage3：Trait Vector 更新（受控特征向量）

Trait Vector 只接受标准特征集（见 `trait_schema.STANDARD_TRAITS`）。更新入口：

- `ProfileManager.update_trait_vector_from_mappings(user_id, mappings, source="...")`

mappings 输入示例（通常由 app 层 LLM 映射模块产出）：

```python
mappings = [
    {
        "action": "MAP",
        "target_trait": "brevity_preference",
        "inferred_value": 0.9,
        "confidence": 0.9,
        "original_trait_name": "偏好简洁",
        "trait_name": "偏好简洁",
        "reason": "用户明确提出要简洁",
        "trigger_conversation_id": "conv_1",
    }
]
```

### 更新门控（核心规则）
更新引擎的关键规则配置在 `trait_schema.GLOBAL_RULES`（或由外部传入覆盖）：

- `ema_alpha`：EMA 平滑
- `max_update_delta`：单次变化幅度 clip
- `min_evidence_count`：证据计数阈值
- `min_consistent_direction_count`：连续一致方向门控
- `min_confidence_to_count`：低置信度只计 evidence，不更新 value

同时支持：
- `set_trait_frozen(user_id, trait_name, frozen=True)`
- `rollback_profile(...) / rollback_profile_to_version(...)`

---

## 6. Policy Layer：Trait Vector → 规则指令

```python
from user_profile import compile_trait_vector_to_policy, format_policy_instructions

policy = compile_trait_vector_to_policy(profile.trait_vector)
print(policy.tags)
print(format_policy_instructions(policy.instructions))
```

规则来源：`core/user_profile/src/user_profile/rule_table.json`。

---

## 7. 序列化输出（给 LLM 消费）

```python
prompt = mgr.serialize_to_prompt(user_id, max_tokens=500, language="zh")
tool_schema = mgr.serialize_to_tool(user_id, include_confidence=True)
memory = mgr.serialize_to_memory(user_id, max_tokens=200)
```

---

## 8. 推荐的端到端集成方式（与 app 层配合）

- app 层负责：
  - LLM：trait discovery / mapping / scenario analysis
  - new_trait_pool 运营 review
  - 生成侧 PromptAssembler
- core 层负责：
  - 可解释、可回滚的画像存储与更新
  - Trait Vector 受控更新
  - Policy 编译（rule_table）

推荐链路：

1. app 层产出 mappings（MAP/NEW/DISCARD）
2. core：对 MAP 部分调用 `update_trait_vector_from_mappings`
3. core：用 `compile_trait_vector_to_policy` 生成 policy_block
4. app：将 policy_block 注入生成 prompt
