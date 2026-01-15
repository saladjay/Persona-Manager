"""场景分析使用示例

展示如何使用 ScenarioAnalysis 来分析对话场景并指导 AI 回复策略。
"""

from datetime import datetime
from src.user_profile import (
    UserProfile,
    SessionState,
    ScenarioAnalysis,
    ScenarioRiskLevel,
    ExplicitTags,
    InteractionMode,
)


def analyze_conversation_scenario(messages: list[dict]) -> ScenarioAnalysis:
    """模拟大模型分析对话场景。
    
    实际使用时，这里应该调用 LLM API 来分析对话。
    这里用规则模拟演示。
    """
    # 简单规则判断（实际应调用大模型）
    last_message = messages[-1]["content"] if messages else ""
    message_count = len(messages)
    
    # 根据对话轮数和内容判断关系阶段
    if message_count <= 3:
        relationship_stage = "stranger"
        risk_level = ScenarioRiskLevel.SAFE
        strategies = [
            "situational_comment",
            "light_humor", 
            "neutral_open_question",
            "pace_matching",
        ]
    elif message_count <= 10:
        relationship_stage = "acquaintance"
        risk_level = ScenarioRiskLevel.BALANCED
        strategies = [
            "playful_tease",
            "emotional_resonance",
            "curiosity_hook",
            "forward_reference",
        ]
    else:
        relationship_stage = "friend"
        risk_level = ScenarioRiskLevel.BALANCED
        strategies = [
            "direct_compliment",
            "selective_vulnerability",
            "assumptive_frame",
        ]
    
    # 检测是否需要修复（明确的拒绝信号）
    rejection_keywords = ["不想聊", "算了", "再见", "拜拜", "不聊了"]
    if any(kw in last_message for kw in rejection_keywords):
        risk_level = ScenarioRiskLevel.RECOVERY
        strategies = [
            "tension_release",
            "emotional_deescalation",
            "boundary_respect",
        ]
    
    # 检测情绪基调
    positive_keywords = ["哈哈", "好玩", "喜欢", "开心"]
    negative_emotion_keywords = ["烦", "累", "难过", "生气"]
    
    if any(kw in last_message for kw in positive_keywords):
        emotional_tone = "positive"
    elif any(kw in last_message for kw in negative_emotion_keywords):
        emotional_tone = "negative"
    else:
        emotional_tone = "neutral"
    
    return ScenarioAnalysis(
        risk_level=risk_level,
        recommended_strategies=strategies,
        avoid_patterns=["validation_seeking", "over_explaining", "neediness_signal"],
        confidence=0.75,
        reasoning=f"基于{message_count}轮对话分析，关系处于{relationship_stage}阶段",
        relationship_stage=relationship_stage,
        emotional_tone=emotional_tone,
        conversation_momentum="stable",
    )


def generate_prompt_with_profile(profile: UserProfile) -> str:
    """根据用户画像生成 LLM Prompt。
    
    这是 ProfileSerializer.to_prompt() 的简化版本。
    """
    lines = ["你是一个根据用户画像自适应回复的专家助手。", ""]
    
    # 用户画像约束
    lines.append("【用户画像约束】")
    if profile.explicit.role:
        lines.append(f"- 人设：{', '.join(profile.explicit.role)}")
    if profile.explicit.style:
        lines.append(f"- 回复风格：{', '.join(profile.explicit.style)}")
    if profile.explicit.forbidden:
        lines.append(f"- 禁止：{', '.join(profile.explicit.forbidden)}")
    lines.append(f"- 亲密度：{profile.explicit.intimacy:.0f}")
    lines.append("")
    
    # 当前会话状态
    if profile.session_state:
        session = profile.session_state
        lines.append("【当前会话状态】")
        if session.current_goal:
            lines.append(f"- 目标：{session.current_goal}")
        lines.append(f"- 交互模式：{session.interaction_mode.value}")
        
        # 场景分析
        if session.scenario:
            scenario = session.scenario
            lines.append(f"- 关系阶段：{scenario.relationship_stage}")
            lines.append(f"- 情绪基调：{scenario.emotional_tone}")
            lines.append(f"- 风险等级：{scenario.risk_level.value}")
        lines.append("")
    
    # 回复策略
    if profile.session_state and profile.session_state.scenario:
        scenario = profile.session_state.scenario
        strategy_desc = scenario.get_strategy_descriptions()
        
        lines.append("【推荐回复策略】")
        for strategy, desc in strategy_desc.items():
            lines.append(f"- {desc}")
        lines.append("")
        
        if scenario.avoid_patterns:
            lines.append("【需要回避】")
            avoid_desc = {
                "validation_seeking": "求认可 - 不要显得需要对方认可",
                "over_explaining": "解释过多 - 保持简洁",
                "neediness_signal": "粘人 - 不要显得太急切",
                "logical_interview": "像面试 - 不要连续提问",
                "performative_niceness": "讨好型 - 保持自然",
            }
            for pattern in scenario.avoid_patterns:
                desc = avoid_desc.get(pattern, pattern)
                lines.append(f"- {desc}")
            lines.append("")
    
    # 行为偏好
    behavioral = profile.behavioral.to_dict()
    lines.append("【行为偏好参数】")
    pref_names = {
        "depth_preference": "深度偏好",
        "example_need": "示例需求",
        "structure_need": "结构化需求",
        "long_response_preference": "长回复偏好",
        "allusion_preference": "典故偏好",
        "technical_level": "技术水平",
    }
    for key, value in behavioral.items():
        name = pref_names.get(key, key)
        lines.append(f"- {name}：{value:.2f}")
    
    return "\n".join(lines)


def main():
    """主函数：演示完整的场景分析流程。"""
    
    print("=" * 60)
    print("场景分析使用示例")
    print("=" * 60)
    
    # 1. 创建用户画像
    profile = UserProfile(user_id="user_001")
    
    # 设置显式标签
    profile.explicit = ExplicitTags(
        role=["温柔体贴", "幽默风趣"],
        style=["简洁", "轻松"],
        forbidden=["过度解释", "说教"],
        intimacy=60.0,
    )
    
    print("\n📋 用户画像已创建")
    print(f"   用户ID: {profile.user_id}")
    print(f"   人设: {profile.explicit.role}")
    print(f"   亲密度: {profile.explicit.intimacy}")
    
    # 2. 模拟对话历史
    conversation = [
        {"role": "user", "content": "你好呀"},
        {"role": "assistant", "content": "嗨～今天心情怎么样？"},
        {"role": "user", "content": "还不错，刚下班"},
        {"role": "assistant", "content": "辛苦啦，准备做点什么放松一下？"},
        {"role": "user", "content": "不知道诶，有点无聊"},
    ]
    
    print("\n💬 对话历史:")
    for msg in conversation:
        role = "👤" if msg["role"] == "user" else "🤖"
        print(f"   {role} {msg['content']}")
    
    # 3. 分析场景
    scenario = analyze_conversation_scenario(conversation)
    
    print("\n🎯 场景分析结果:")
    print(f"   风险等级: {scenario.risk_level.value}")
    print(f"   关系阶段: {scenario.relationship_stage}")
    print(f"   情绪基调: {scenario.emotional_tone}")
    print(f"   推荐策略: {scenario.recommended_strategies}")
    print(f"   分析依据: {scenario.reasoning}")
    
    # 4. 更新会话状态
    profile.session_state = SessionState(
        current_goal="陪聊解闷",
        interaction_mode=InteractionMode.CASUAL,
        scenario=scenario,
    )
    
    # 5. 生成 Prompt
    prompt = generate_prompt_with_profile(profile)
    
    print("\n📝 生成的 LLM Prompt:")
    print("-" * 40)
    print(prompt)
    print("-" * 40)
    
    # 6. 展示 to_prompt_dict 输出
    print("\n📊 to_prompt_dict() 输出:")
    import json
    print(json.dumps(profile.to_prompt_dict(), indent=2, ensure_ascii=False))
    
    # 7. 演示场景变化
    print("\n" + "=" * 60)
    print("场景变化演示：用户表示不想聊了")
    print("=" * 60)
    
    conversation.append({"role": "user", "content": "算了，不想聊了"})
    
    # 重新分析
    new_scenario = analyze_conversation_scenario(conversation)
    profile.session_state.scenario = new_scenario
    
    print(f"\n🎯 新场景分析:")
    print(f"   风险等级: {new_scenario.risk_level.value}")
    print(f"   推荐策略: {new_scenario.recommended_strategies}")
    
    # 生成新 Prompt
    new_prompt = generate_prompt_with_profile(profile)
    print("\n📝 更新后的 Prompt:")
    print("-" * 40)
    print(new_prompt)


if __name__ == "__main__":
    main()
