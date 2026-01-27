# Quick Start（chatcoachuserprofile）

本仓库提供的是 **用户画像能力的 Python SDK**：

- 显式标签（用户可控）
- 行为偏好（可随行为信号更新）
- 会话状态（上下文敏感）
- 输出为 LLM 友好格式（Prompt/Tool/Memory）

---

## 1. 环境要求

- Python：`3.13`（见 `.python-version` 与 `pyproject.toml`）
- 依赖：`pydantic>=2.0.0`

---

## 2. 安装

如果你在仓库根目录：

```bash
pip install -e .
```

若使用 `uv` / `pip` 的其他方式，请按你团队习惯即可；本库依赖很少。

---

## 3. 最小示例（推荐：使用聚合 API）

```python
from src.user_profile import create_api

api = create_api()
user_id = "user_001"

# 1) 创建/获取画像
resp = api.profile.get_or_create_profile(user_id)
profile = resp.data

# 2) 快速设置显式标签（人设/风格/禁用/亲密度等）
api.profile.quick_setup_profile(
    user_id,
    role=["温柔体贴", "幽默风趣"],
    style=["简洁", "轻松"],
    forbidden=["过度解释"],
    intimacy=65.0,
)

# 显式标签会校验是否在配置（explicit_tags_2025-01-27.yaml）中

# 3) 增加自定义标签
api.tag.create_tag(user_id, category="preference", name="language", value="中文")

# 3.1) 如需查看可用显式标签配置
definitions = api.tag.list_explicit_tag_definitions(category="role")
print(definitions.data["tags"])

# 4) 生成给 LLM 的 prompt
prompt_resp = api.profile.serialize_to_prompt(user_id, max_tokens=200, language="zh")
print(prompt_resp.data["prompt"])
```

---

## 4. 上下文分析（overlay）示例

```python
from src.user_profile import create_api

api = create_api()

overlay_resp = api.context.analyze_context(
    user_id="user_001",
    conversation_id="conv_001",
    messages=[
        {"role": "user", "content": "今天有点累"},
        {"role": "assistant", "content": "辛苦啦，要不要聊聊发生了什么？"},
    ],
    current_intent="comfort",
    active_topics=["工作"],
)

overlay = overlay_resp.data
print(overlay["relevant_dimensions"])
```

---

## 5. 直接跑仓库示例

- `examples/profile_usage.py`：覆盖画像创建、显式标签、行为更新、序列化、可解释性、合并视图
- `examples/scenario_usage.py`：演示场景分析 + prompt 生成

---

## 6. 常见问题

### 6.1 这是 HTTP 服务吗？

不是。当前代码是 SDK/模块化组件；API 指 `ProfileAPI/TagAPI/ContextAPI` 这类 **Python 类接口**。

### 6.2 调用失败怎么拿到错误结构？

API 默认会抛 `APIError`。如果你想把异常变成结构化返回（适配 Web 服务层），可使用 `handle_api_error` 装饰器将异常转换为 `ErrorResponse`。

---

## 7. 进一步阅读

- `api使用.md`
- `用户画像服务技术构架.md`
