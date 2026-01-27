# chatcoachuserprofile

User Profile Service - 用户画像微服务（当前仓库以 **Python SDK/组件库** 的形式提供能力）。

该 SDK 支持：

- 显式标签：用户可定义、可解释、权重最高
- 行为偏好：可随使用过程逐步学习并更新
- 会话状态/上下文：对话过程中的“瞬时画像”与覆盖层（overlay）
- LLM 友好输出：Prompt / Tool schema / Memory

---

## 文档

- `quick.md`：最短上手路径
- `api使用.md`：API 说明（`ProfileAPI` / `TagAPI` / `ContextAPI` / `UserProfileAPI`）
- `用户画像服务技术构架.md`：架构与设计背景

---

## 安装

环境要求：

- Python `3.13`
- 依赖：`pydantic>=2.0.0`

在仓库根目录执行：

```bash
pip install -e .
```

---

## 快速示例

```python
from src.user_profile import create_api

api = create_api()
user_id = "user_001"

api.profile.get_or_create_profile(user_id)

api.profile.quick_setup_profile(
    user_id,
    role=["温柔体贴", "幽默风趣"],
    style=["简洁", "轻松"],
    forbidden=["过度解释"],
    intimacy=65.0,
)

api.tag.create_tag(user_id, category="preference", name="language", value="中文")

prompt_resp = api.profile.serialize_to_prompt(user_id, max_tokens=200, language="zh")
print(prompt_resp.data["prompt"])
```

更多示例：

- `examples/profile_usage.py`
- `examples/scenario_usage.py`

---

## 项目结构

核心模块位于：`src/user_profile/`

- `manager.py`：`ProfileManager`（核心编排）
- `api.py`：`ProfileAPI` / `TagAPI` / `ContextAPI` / `UserProfileAPI`
- `models.py`：画像数据结构（显式/行为/会话等）
- `serializer.py`：Prompt/Tool/Memory 序列化
- `context_analyzer.py`：上下文 overlay 分析
- `store.py`：存储抽象（默认内存）

---

## 开发与测试

运行测试：

```bash
pytest
```

（可参考 `tests/test_integration.py` 的端到端示例用法。）
