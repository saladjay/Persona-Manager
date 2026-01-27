# User Profile Service（core/user_profile）

本模块是 ChatCoach 的 **用户画像 core**（纯 Python 逻辑），核心目标：

- 提供可解释、可回滚的用户画像存储与更新
- 支持三层画像：显式标签 / 历史行为偏好 / 会话状态
- 支持 Stage3：受控 Trait Vector（连续值、证据门控、冻结、回滚）
- 支持 Policy Layer：`trait_vector → rule_table.json → policy instructions`
- 输出 LLM 友好的序列化格式（Prompt / Tool / Memory）

> 重要：本 core 模块 **不包含任何 LLM 调用**。

---

## 文档目录

- `docs/USAGE.md`：使用手册（Quickstart + 典型流程）
- `docs/API_REFERENCE.md`：接口文档（ProfileManager / Policy / Models / Store）
- `docs/RULE_TABLE_GUIDE.md`：`rule_table.json` 与策略编译说明
- `docs/OPERATIONS.md`：运维注意事项（版本/回滚/配置发布/隐私）

仓库已有参考：

- `用户画像服务技术构架.md`
- `scenario.md`

---

## Quickstart（最小示例）

```python
from user_profile import ProfileManager

mgr = ProfileManager()
user_id = "u_001"

profile = mgr.get_or_create_profile(user_id)

mgr.quick_setup_profile(
    user_id=user_id,
    role=["恋爱教练"],
    style=["简洁"],
    forbidden=["说教"],
    intimacy=60.0,
)

prompt = mgr.serialize_to_prompt(user_id, max_tokens=500, language="zh")
print(prompt)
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
## 典型链路（与 app 层配合）

1. app 层（LLM）产出 trait mapping：MAP/NEW/DISCARD
2. core：对 MAP 部分调用 `update_trait_vector_from_mappings`
3. core：调用 `compile_trait_vector_to_policy` 产出策略指令
4. app：将策略指令注入最终生成 prompt（PromptAssembler）
5. new traits：进入 `new_trait_pool`，经运营 review 后 merge/promote（见 app 层实现）

---

## 运行示例 / 测试

core 下示例：

- `examples/profile_usage.py`
- `examples/scenario_usage.py`

测试：

```bash
pytest -q
```
