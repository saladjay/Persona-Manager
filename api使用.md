# API 使用说明（chatcoachuserprofile）

本文档描述本仓库提供的 **Python SDK** 级 API（非 HTTP REST 服务）。

- 主要对外入口：`src.user_profile.api` / `src.user_profile`（包导出）
- 核心对象：
  - `ProfileAPI`：画像 CRUD / 序列化 / 合并视图 / 可解释性 / 版本历史
  - `TagAPI`：显式标签 CRUD / 层级结构
  - `ContextAPI`：上下文覆盖层（overlay）分析与管理
  - `UserProfileAPI`：聚合上述三类 API

---

## 1. 统一响应与错误处理

### 1.1 成功响应：`APIResponse`

所有 API 方法在成功时返回 `APIResponse`（dataclass）：

- `success: bool`（默认 `True`）
- `data: Any | None`
- `message: str | None`
- `timestamp: datetime`
- `request_id: str | None`

常用：

- 直接读 `response.data`
- 序列化为 dict：`response.to_dict()`

### 1.2 异常：`APIError` + `APIErrorCode`

API 调用失败时会 **抛出** `APIError`（而不是返回 `success=False`）。

你可以：

- 直接 `try/except APIError`
- 或使用装饰器 `handle_api_error` 将异常转换为 `ErrorResponse`

常见错误码（部分）：

- `VALIDATION_ERROR`：参数校验失败
- `PROFILE_NOT_FOUND` / `PROFILE_ALREADY_EXISTS`
- `TAG_NOT_FOUND`
- `CONTEXT_NOT_FOUND` / `CONTEXT_EXPIRED`
- `SERIALIZATION_ERROR`

`APIError` 可转 `ErrorResponse`：`e.to_response()`。

---

## 2. 快速创建 API：`create_api()` / `UserProfileAPI`

推荐使用聚合入口，避免你自己维护多个对象的共享状态。

```python
from src.user_profile import create_api

api = create_api()

# 画像
resp = api.profile.get_or_create_profile("user_001")

# 标签
resp = api.tag.create_tag("user_001", category="preference", name="language", value="中文")

# 上下文
resp = api.context.analyze_context(
    user_id="user_001",
    conversation_id="conv_001",
    messages=[{"role": "user", "content": "你好"}],
)
```

---

## 3. ProfileAPI

类：`ProfileAPI(manager: ProfileManager | None = None, store: ProfileStore | None = None)`

### 3.1 CRUD

#### 3.1.1 `get_profile(user_id)`

- **返回**：`APIResponse.data` 为 profile dict（见“数据结构”）
- **可能抛错**：`PROFILE_NOT_FOUND`

#### 3.1.2 `create_profile(user_id)`

- **返回**：创建后的 profile dict
- **可能抛错**：
  - `VALIDATION_ERROR`（`user_id` 为空）
  - `PROFILE_ALREADY_EXISTS`

#### 3.1.3 `get_or_create_profile(user_id)`

- **返回**：profile dict
- **可能抛错**：`VALIDATION_ERROR`

#### 3.1.4 `delete_profile(user_id)`

- **返回**：`{"deleted": True, "user_id": ...}`
- **可能抛错**：`PROFILE_NOT_FOUND`

#### 3.1.5 `profile_exists(user_id)`

- **返回**：`{"exists": bool, "user_id": ...}`

### 3.2 序列化输出

#### 3.2.1 `serialize_to_prompt(user_id, max_tokens=500, language="zh")`

- **返回**：`{"prompt": str, "format": "prompt"}`
- **可能抛错**：`PROFILE_NOT_FOUND` / `SERIALIZATION_ERROR`

#### 3.2.2 `serialize_to_tool(user_id, include_confidence=False)`

- **返回**：`{"tool_schema": dict, "format": "tool"}`

#### 3.2.3 `serialize_to_memory(user_id, max_tokens=None)`

- **返回**：`{"memory": dict, "format": "memory"}`

#### 3.2.4 `serialize(user_id, format="prompt", config=None)`

- `format` 支持：`prompt` / `tool` / `memory`（字符串）

### 3.3 合并视图 / 查询

#### 3.3.1 `get_merged_view(user_id, context=None)`

- `context`：可选 dict（通常来自会话状态/上下文分析）
- **返回**：`MergedProfileView` 的序列化结果（dict）

#### 3.3.2 `get_profile_summary(user_id)`

- **返回**：画像摘要 dict（计数/版本/更新时间等）

#### 3.3.3 `query_profiles(filters=None)`

- **返回**：满足过滤条件的画像列表（若底层 store 支持）

### 3.4 可解释性

#### 3.4.1 `explain_element(user_id, element_key)`

- `element_key` 例：`"explicit/role"`、`"explicit/intimacy"`

#### 3.4.2 `explain_profile(user_id)`

- **返回**：整个画像的解释信息

#### 3.4.3 `get_provenance(user_id, element_key)`

- **返回**：元素溯源信息

### 3.5 版本历史

#### `get_version_history(user_id, limit=10)`

- **返回**：`{"user_id": ..., "history": [...], "count": n}`

### 3.6 快捷设置

#### `quick_setup_profile(user_id, role=None, style=None, forbidden=None, intimacy=None, reference=None)`

- 用于一次性写入显式标签层（常用于 onboarding）
- `role/style/forbidden` 会校验是否在显式标签配置中（`explicit_tags_2025-01-27.yaml`），非法值会抛 `VALIDATION_ERROR`

### 3.7 更新事件

#### `register_update_handler(handler)`

- 注册更新事件回调（底层由 `ProfileUpdater` 触发）

---

## 4. TagAPI

类：`TagAPI(manager: ProfileManager | None = None, store: ProfileStore | None = None)`

### 4.1 创建 / 更新 / 删除 / 查询

- `create_tag(user_id, category, name, value, metadata=None)`
- `update_tag(user_id, category, name, value, metadata=None)`
- `delete_tag(user_id, category, name)`
- `get_tag(user_id, category, name)`
- `list_tags(user_id, category=None)`
- `get_tag_hierarchy(user_id)`

`category` 支持层级：例如 `"preference/food"`。

### 4.2 显式标签定义（配置查询）

- `list_explicit_tag_definitions(category=None)`：列出显式标签配置（`id/code/name/category`）
- `get_explicit_tag_definition(code)`：获取单个显式标签配置详情

---

## 5. ContextAPI

类：`ContextAPI(manager: ProfileManager | None = None, analyzer: ContextAnalyzer | None = None, store: ProfileStore | None = None)`

### 5.1 分析上下文

#### `analyze_context(user_id, conversation_id, messages, current_intent=None, active_topics=None)`

- `messages`：`list[dict]`，每个元素：
  - `role`：`"user" | "assistant"`（默认 user）
  - `content`：文本
  - `timestamp`：可选 ISO 字符串（不传则内部用当前时间）
  - `metadata`：可选 dict

- **返回**：overlay dict：
  - `relevant_dimensions`
  - `adjusted_weights`
  - `temporary_attributes`
  - `inferred_intent` / `inferred_topics`
  - `expires_at` / `is_expired`

### 5.2 overlay 管理

- `get_overlay(conversation_id)`
  - 可能抛错：`CONTEXT_NOT_FOUND` / `CONTEXT_EXPIRED`
- `remove_overlay(conversation_id)`
- `cleanup_expired_overlays()`

### 5.3 维度识别 / 持久化洞察

- `identify_relevant_dimensions(conversation_id, messages, active_topics=None)`
- `extract_persistent_insights(conversation_id, min_confidence=0.6)`

### 5.4 会话状态

- `update_session_state(user_id, conversation_id, current_goal=None, interaction_mode=None, urgency=None, active_topics=None)`
  - `interaction_mode` / `urgency` 为字符串枚举值（非法会抛 `VALIDATION_ERROR`）
- `clear_session_state(user_id)`

---

## 6. 数据结构（返回 data 的关键字段）

### 6.1 Profile（`_serialize_profile`）

`ProfileAPI` 返回的 profile 主要结构：

- `user_id: str`
- `version: int`
- `explicit: dict`
  - `role: list[str]`
  - `style: list[str]`
  - `forbidden: list[str]`
  - `reference: list[str]`
  - `intimacy: float`
  - `custom_tags: dict[str, Any]`
- `behavioral: dict`（行为偏好数值）
- `has_session: bool`
- `created_at: str(iso)`
- `updated_at: str(iso)`

### 6.2 Tag（`_serialize_tag`）

- `category` / `name` / `value`
- `metadata`
- `full_key`（`category/name`）
- `created_at` / `updated_at`

---

## 7. 推荐用法与模式

- **新用户 onboarding**：
  - `get_or_create_profile` → `quick_setup_profile` 或 `TagAPI.create_tag` → `serialize_to_prompt`
- **对话中实时调整**：
  - `ContextAPI.analyze_context` 得到 overlay → `ProfileAPI.get_merged_view`
- **稳定集成**：
  - 使用 `UserProfileAPI`（共享同一个 `ProfileManager`），避免状态不一致

---

## 8. 参考：仓库内的真实示例

- `examples/profile_usage.py`
- `examples/scenario_usage.py`
- `tests/test_integration.py`（包含 API 层 CRUD/序列化/错误处理用法）
