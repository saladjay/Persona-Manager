from __future__ import annotations

SCHEMA_VERSION = "v1.0"

GLOBAL_RULES: dict[str, object] = {
    "value_range": [0.0, 1.0],
    "default_value": 0.5,
    "max_update_delta": 0.05,
    "ema_alpha": 0.9,
    "min_evidence_count": 3,
    "min_consistent_direction_count": 3,
    "direction_epsilon": 0.01,
    "min_confidence_to_count": 0.7,
}

TRAIT_DIMENSIONS: list[str] = [
    "cognitive",
    "communication",
    "interaction",
    "decision",
    "personality",
]

TRAITS: list[dict[str, object]] = [
    {
        "name": "depth_preference",
        "dimension": "cognitive",
        "meaning": "对深度分析与系统性解释的偏好",
        "range": [0.0, 1.0],
    },
    {
        "name": "abstraction_level",
        "dimension": "cognitive",
        "meaning": "偏好抽象概念 vs 具体实例",
        "range": [0.0, 1.0],
    },
    {
        "name": "learning_speed",
        "dimension": "cognitive",
        "meaning": "接受新概念的速度",
        "range": [0.0, 1.0],
    },
    {
        "name": "reflection_tendency",
        "dimension": "cognitive",
        "meaning": "自我反思与元认知倾向",
        "range": [0.0, 1.0],
    },
    {
        "name": "logic_vs_intuition",
        "dimension": "cognitive",
        "meaning": "逻辑驱动 vs 直觉驱动",
        "range": [0.0, 1.0],
    },
    {
        "name": "structure_need",
        "dimension": "communication",
        "meaning": "对结构化表达的需求",
        "range": [0.0, 1.0],
    },
    {
        "name": "example_need",
        "dimension": "communication",
        "meaning": "是否偏好举例说明",
        "range": [0.0, 1.0],
    },
    {
        "name": "brevity_preference",
        "dimension": "communication",
        "meaning": "偏好简短 vs 详细",
        "range": [0.0, 1.0],
    },
    {
        "name": "directness_level",
        "dimension": "communication",
        "meaning": "直接表达 vs 委婉表达",
        "range": [0.0, 1.0],
    },
    {
        "name": "emotional_expression",
        "dimension": "communication",
        "meaning": "情绪表达强度",
        "range": [0.0, 1.0],
    },
    {
        "name": "initiative_level",
        "dimension": "interaction",
        "meaning": "主动性强弱",
        "range": [0.0, 1.0],
    },
    {
        "name": "feedback_sensitivity",
        "dimension": "interaction",
        "meaning": "对反馈的敏感程度",
        "range": [0.0, 1.0],
    },
    {
        "name": "control_preference",
        "dimension": "interaction",
        "meaning": "偏好主导 vs 被引导",
        "range": [0.0, 1.0],
    },
    {
        "name": "engagement_stability",
        "dimension": "interaction",
        "meaning": "互动稳定性",
        "range": [0.0, 1.0],
    },
    {
        "name": "intimacy_comfort",
        "dimension": "interaction",
        "meaning": "对亲密话题的舒适度",
        "range": [0.0, 1.0],
    },
    {
        "name": "risk_tolerance",
        "dimension": "decision",
        "meaning": "风险偏好",
        "range": [0.0, 1.0],
    },
    {
        "name": "decision_speed",
        "dimension": "decision",
        "meaning": "决策速度",
        "range": [0.0, 1.0],
    },
    {
        "name": "certainty_need",
        "dimension": "decision",
        "meaning": "对确定性的需求",
        "range": [0.0, 1.0],
    },
    {
        "name": "exploration_tendency",
        "dimension": "decision",
        "meaning": "探索 vs 保守",
        "range": [0.0, 1.0],
    },
    {
        "name": "consistency_preference",
        "dimension": "decision",
        "meaning": "行为一致性需求",
        "range": [0.0, 1.0],
    },
    {
        "name": "openness",
        "dimension": "personality",
        "meaning": "开放性",
        "range": [0.0, 1.0],
    },
    {
        "name": "agreeableness",
        "dimension": "personality",
        "meaning": "友善度",
        "range": [0.0, 1.0],
    },
    {
        "name": "dominance",
        "dimension": "personality",
        "meaning": "支配性",
        "range": [0.0, 1.0],
    },
    {
        "name": "patience",
        "dimension": "personality",
        "meaning": "耐心程度",
        "range": [0.0, 1.0],
    },
    {
        "name": "self_disclosure",
        "dimension": "personality",
        "meaning": "自我暴露意愿",
        "range": [0.0, 1.0],
    },
]

STANDARD_TRAITS: list[str] = [t["name"] for t in TRAITS]

TRAIT_SCHEMA: dict[str, object] = {
    "schema_version": SCHEMA_VERSION,
    "trait_count": len(STANDARD_TRAITS),
    "dimensions": TRAIT_DIMENSIONS,
    "traits": TRAITS,
    "global_rules": GLOBAL_RULES,
}
