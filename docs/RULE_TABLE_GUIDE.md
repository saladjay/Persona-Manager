# rule_table.json 规则表说明（Policy Layer Guide）

文件：`core/user_profile/src/user_profile/rule_table.json`

该文件是 **Trait Vector → 策略指令** 的静态配置来源，供 `policy.compile_trait_vector_to_policy()` 使用。

---

## 1. 总览

Policy 编译入口：

```python
from user_profile import compile_trait_vector_to_policy, format_policy_instructions

policy = compile_trait_vector_to_policy(trait_vector)
policy_block = format_policy_instructions(policy.instructions)
```

编译时：
- 先对每个 trait 值做离散化（LOW/MEDIUM/HIGH）
- 再从 `rules[trait_name][level]` 取出 `{tag, instruction, group, ...}`
- 进行 group 冲突消解、tag_conflicts 冲突消解
- 输出最终 `tags/instructions`

---

## 2. 文件结构

```json
{
  "schema_version": "v1.0",
  "thresholds": {"low": 0.3, "high": 0.7},
  "tag_conflicts": {"tagA": ["tagB"]},
  "rules": {
    "brevity_preference": {
      "LOW": {"tag": "prefers_detailed", "group": "brevity", "instruction": "..."},
      "MEDIUM": {"tag": "", "group": "brevity", "instruction": ""},
      "HIGH": {"tag": "prefers_concise", "group": "brevity", "instruction": "..."}
    }
  }
}
```

### 2.1 thresholds
- `low/high` 用于把连续值离散为：
  - `< low` → LOW
  - `[low, high)` → MEDIUM
  - `>= high` → HIGH

### 2.2 rules
- key：`trait_name`（必须与 `trait_schema.STANDARD_TRAITS` 一致）
- value：按等级 `LOW/MEDIUM/HIGH` 的 payload

payload 支持：
- `tag: str`：用于下游打标签或 debug
- `instruction: str`：最终注入 prompt 的指令片段
- `group: str`：同组只保留一个“更强”的指令（MEDIUM 强度 1；LOW/HIGH 强度 2，且支持 priority）
- `enabled: bool`（可选）：false 表示禁用该 rule
- `priority: int`（可选）：优先级，越大越优先

### 2.3 tag_conflicts
用于互斥 tag 的选择，例如 “prefers_concise” 与 “prefers_detailed” 只能保留一个。

选择规则：
- 保留 `(priority, strength)` 更高的 tag
- 若分数相同，按字典序保留更小的 tag（稳定 tie-break）

---

## 3. 规则维护建议（产品化）

- **修改 thresholds** 会影响所有 trait 的离散化边界，应谨慎并进行 AB test。
- **规则变更应版本化**（建议在 git 中以 PR 形式管理），并配套：
  - 回归测试（至少 `compile_trait_vector_to_policy` + prompt 生成 smoke）
  - AB test（见仓库 examples）

---

## 4. 与 new_trait_pool 的关系

- `new_trait_pool` 里的 NEW trait **不会自动生成 rule_table**。
- 推荐路径（已在 app 层实现）：
  - 运营 review 时 `merge into` 某个标准 trait → 进入 trait_vector → 立即走 rule_table 生效。
- 若要引入新的标准 trait：需要人工 PR 更新：
  - `trait_schema.py`（新增 trait 定义）
  - `rule_table.json`（补齐 LOW/MEDIUM/HIGH 的规则）
