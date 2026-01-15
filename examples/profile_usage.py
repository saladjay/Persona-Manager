"""用户画像调取使用示例

展示如何使用 ProfileManager 和 API 来：
1. 创建和获取用户画像
2. 设置显式标签
3. 更新行为偏好
4. 序列化为 LLM 友好格式
5. 获取可解释性信息
"""

import json
from datetime import datetime

from src.user_profile import (
    # 核心管理器
    ProfileManager,
    
    # 数据模型
    UserProfile,
    SessionState,
    ScenarioAnalysis,
    ScenarioRiskLevel,
    BehaviorSignals,
    InteractionMode,
    
    # 序列化
    OutputFormat,
    SerializationConfig,
)


def example_basic_usage():
    """基础用法：创建和获取画像。"""
    print("=" * 60)
    print("1. 基础用法：创建和获取画像")
    print("=" * 60)
    
    # 创建管理器（使用内存存储）
    manager = ProfileManager()
    
    # 获取或创建画像
    profile = manager.get_or_create_profile("user_001")
    print(f"✅ 画像已创建: user_id={profile.user_id}, version={profile.version}")
    
    # 检查画像是否存在
    exists = manager.profile_exists("user_001")
    print(f"✅ 画像存在检查: {exists}")
    
    # 再次获取（应该返回同一个画像）
    profile2 = manager.get_profile("user_001")
    print(f"✅ 再次获取: version={profile2.version}")
    
    return manager


def example_explicit_tags(manager: ProfileManager):
    """显式标签管理。"""
    print("\n" + "=" * 60)
    print("2. 显式标签管理")
    print("=" * 60)
    
    user_id = "user_001"
    
    # 方式1：使用 quick_setup_profile 快速设置
    profile = manager.quick_setup_profile(
        user_id=user_id,
        role=["温柔体贴", "幽默风趣"],
        style=["简洁", "轻松"],
        forbidden=["过度解释", "说教"],
        intimacy=65.0,
    )
    print(f"✅ 快速设置完成:")
    print(f"   人设: {profile.explicit.role}")
    print(f"   风格: {profile.explicit.style}")
    print(f"   禁止: {profile.explicit.forbidden}")
    print(f"   亲密度: {profile.explicit.intimacy}")
    
    # 方式2：使用 add_tag 添加自定义标签
    manager.add_tag(user_id, "preference", "food", "中餐")
    manager.add_tag(user_id, "preference", "music", "流行音乐")
    manager.add_tag(user_id, "hobby", "sport", "篮球")
    
    # 列出所有标签
    tags = manager.list_tags(user_id)
    print(f"\n✅ 自定义标签 ({len(tags)} 个):")
    for tag in tags:
        print(f"   {tag.category}/{tag.name}: {tag.value}")
    
    # 获取标签层级结构
    hierarchy = manager.get_tag_hierarchy(user_id)
    print(f"\n✅ 标签层级结构:")
    print(json.dumps(hierarchy, indent=2, ensure_ascii=False))
    
    return manager


def example_behavioral_update(manager: ProfileManager):
    """行为偏好更新。"""
    print("\n" + "=" * 60)
    print("3. 行为偏好更新")
    print("=" * 60)
    
    user_id = "user_001"
    
    # 获取当前行为偏好
    profile = manager.get_profile(user_id)
    print("📊 更新前的行为偏好:")
    for key, value in profile.behavioral.to_dict().items():
        print(f"   {key}: {value:.2f}")
    
    # 模拟用户行为信号
    signals = BehaviorSignals(
        asked_why=True,           # 用户追问原因
        asked_for_examples=True,  # 用户要求示例
        message_length="long",    # 用户发送长消息
    )
    
    # 根据信号更新偏好
    profile = manager.update_from_signals(user_id, signals)
    
    print("\n📊 更新后的行为偏好:")
    for key, value in profile.behavioral.to_dict().items():
        print(f"   {key}: {value:.2f}")
    
    return manager


def example_session_state(manager: ProfileManager):
    """会话状态和场景分析。"""
    print("\n" + "=" * 60)
    print("4. 会话状态和场景分析")
    print("=" * 60)
    
    user_id = "user_001"
    
    # 创建场景分析（实际应由大模型生成）
    scenario = ScenarioAnalysis(
        risk_level=ScenarioRiskLevel.BALANCED,
        recommended_strategies=[
            "playful_tease",
            "emotional_resonance",
            "curiosity_hook",
        ],
        avoid_patterns=[
            "validation_seeking",
            "over_explaining",
        ],
        confidence=0.85,
        reasoning="对话已进行5轮，双方互动良好，可以适当推进",
        relationship_stage="acquaintance",
        emotional_tone="positive",
        conversation_momentum="rising",
    )
    
    # 创建会话状态
    session_state = SessionState(
        conversation_id="conv_12345",
        current_goal="建立好感",
        interaction_mode=InteractionMode.CASUAL,
        active_topics=["工作", "兴趣爱好"],
        scenario=scenario,
    )
    
    # 更新会话状态
    profile = manager.update_session_state(user_id, session_state)
    
    print("✅ 会话状态已更新:")
    print(f"   会话ID: {profile.session_state.conversation_id}")
    print(f"   当前目标: {profile.session_state.current_goal}")
    print(f"   交互模式: {profile.session_state.interaction_mode.value}")
    print(f"   活跃话题: {profile.session_state.active_topics}")
    
    print("\n🎯 场景分析:")
    print(f"   风险等级: {scenario.risk_level.value}")
    print(f"   关系阶段: {scenario.relationship_stage}")
    print(f"   情绪基调: {scenario.emotional_tone}")
    print(f"   推荐策略: {scenario.recommended_strategies}")
    
    return manager


def example_serialization(manager: ProfileManager):
    """画像序列化输出。"""
    print("\n" + "=" * 60)
    print("5. 画像序列化输出")
    print("=" * 60)
    
    user_id = "user_001"
    
    # 序列化为 Prompt 格式
    prompt = manager.serialize_to_prompt(user_id, max_tokens=500, language="zh")
    print("📝 Prompt 格式输出:")
    print("-" * 40)
    print(prompt)
    print("-" * 40)
    
    # 序列化为 Tool 格式
    tool_schema = manager.serialize_to_tool(user_id, include_confidence=True)
    print("\n🔧 Tool 格式输出:")
    print(json.dumps(tool_schema, indent=2, ensure_ascii=False))
    
    # 序列化为 Memory 格式
    memory = manager.serialize_to_memory(user_id, max_tokens=200)
    print("\n💾 Memory 格式输出:")
    print(json.dumps(memory, indent=2, ensure_ascii=False))
    
    return manager


def example_explanation(manager: ProfileManager):
    """可解释性查询。"""
    print("\n" + "=" * 60)
    print("6. 可解释性查询")
    print("=" * 60)
    
    user_id = "user_001"
    
    # 获取画像摘要
    summary = manager.get_profile_summary(user_id)
    print("📋 画像摘要:")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    
    # 解释单个元素
    explanation = manager.explain_element(user_id, "explicit/role")
    if explanation:
        print(f"\n🔍 元素解释 (explicit/role):")
        print(f"   来源类型: {explanation.source_type.value}")
        print(f"   来源描述: {explanation.source_description}")
        print(f"   人类可读: {explanation.human_readable}")
    
    # 获取数据溯源
    provenance = manager.get_provenance(user_id, "explicit/intimacy")
    if provenance:
        print(f"\n📜 数据溯源 (explicit/intimacy):")
        print(json.dumps(provenance, indent=2, ensure_ascii=False))
    
    return manager


def example_merged_view(manager: ProfileManager):
    """获取合并后的画像视图。"""
    print("\n" + "=" * 60)
    print("7. 获取合并后的画像视图")
    print("=" * 60)
    
    user_id = "user_001"
    
    # 获取合并视图
    merged_view = manager.get_merged_view(user_id)
    
    print("🔀 合并后的画像元素:")
    for key, element in merged_view.elements.items():
        print(f"   [{element.layer.value}] {key}: {element.value}")
    
    # 检测冲突
    conflicts = manager.detect_conflicts(user_id)
    if conflicts:
        print(f"\n⚠️ 检测到 {len(conflicts)} 个潜在冲突:")
        for conflict in conflicts:
            print(f"   {conflict}")
    else:
        print("\n✅ 未检测到冲突")
    
    return manager


def example_to_prompt_dict():
    """直接使用 UserProfile.to_prompt_dict()。"""
    print("\n" + "=" * 60)
    print("8. 直接使用 to_prompt_dict()")
    print("=" * 60)
    
    # 直接创建 UserProfile（不使用 Manager）
    profile = UserProfile(user_id="user_002")
    
    # 设置显式标签
    profile.explicit.role = ["成熟稳重", "有见识"]
    profile.explicit.style = ["深度", "有条理"]
    profile.explicit.forbidden = ["敷衍", "套话"]
    profile.explicit.intimacy = 75.0
    
    # 设置会话状态
    profile.session_state = SessionState(
        current_goal="深度交流",
        interaction_mode=InteractionMode.EXPERT,
        scenario=ScenarioAnalysis(
            risk_level=ScenarioRiskLevel.BALANCED,
            recommended_strategies=["emotional_resonance", "selective_vulnerability"],
            avoid_patterns=["logical_interview"],
            relationship_stage="friend",
            emotional_tone="positive",
        ),
    )
    
    # 获取 Prompt 字典
    prompt_dict = profile.to_prompt_dict()
    
    print("📊 to_prompt_dict() 输出:")
    print(json.dumps(prompt_dict, indent=2, ensure_ascii=False))


def main():
    """主函数：运行所有示例。"""
    print("\n" + "🚀 用户画像调取使用示例 🚀\n")
    
    # 运行各个示例
    manager = example_basic_usage()
    manager = example_explicit_tags(manager)
    manager = example_behavioral_update(manager)
    manager = example_session_state(manager)
    manager = example_serialization(manager)
    manager = example_explanation(manager)
    manager = example_merged_view(manager)
    example_to_prompt_dict()
    
    print("\n" + "=" * 60)
    print("✅ 所有示例运行完成！")
    print("=" * 60)


if __name__ == "__main__":
    main()
