"""Core data models for User Profile Service.

基于补充资料调整的数据模型，支持：
- 显式标签：role, reference, style, forbidden, 亲密度等
- 行为偏好：带上下限范围的数值偏好，支持探索/利用更新
- 会话状态：goal, interaction_mode, urgency, confidence 等瞬时画像
- 行为信号：用于实时计算偏好更新的信号
"""

from datetime import datetime
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator, model_validator


class ProfileLayer(str, Enum):
    """Profile data layer classification.
    
    优先级：EXPLICIT > CONTEXTUAL > IMPLICIT
    """
    EXPLICIT = "explicit"      # 用户显式定义，权重最高
    IMPLICIT = "implicit"      # 历史行为偏好学习
    CONTEXTUAL = "contextual"  # 当前对话状态（瞬时画像）


class ProfileElement(BaseModel):
    """Base profile element with provenance tracking.
    
    所有画像数据元素的基类，确保可追溯性和可解释性。
    """
    key: str = Field(..., min_length=1, description="元素唯一标识")
    value: Any = Field(..., description="元素值")
    layer: ProfileLayer = Field(..., description="所属层级")
    confidence: float = Field(
        default=1.0,
        ge=0.0,
        le=1.0,
        description="置信度 (0.0-1.0)，显式标签默认 1.0"
    )
    source: str = Field(..., min_length=1, description="数据来源，用于可解释性")
    evidence: list[str] = Field(default_factory=list, description="支撑证据")
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)

    model_config = {"validate_assignment": True}


# ============== 显式标签层 ==============

class ExplicitTags(BaseModel):
    """用户显式定义的标签集合。
    
    权重最高、可解释性最好。支持 AI 生成多个人设供用户选择。
    """
    role: list[str] = Field(default_factory=list, description="角色人设标签")
    reference: list[str] = Field(default_factory=list, description="参考风格标签")
    style: list[str] = Field(default_factory=list, description="回复风格偏好")
    forbidden: list[str] = Field(default_factory=list, description="禁止的回复方式")
    intimacy: float = Field(
        default=50.0,
        ge=0.0,
        le=100.0,
        description="亲密度 (0-100)"
    )
    age: Optional[int] = Field(
        default=None,
        ge=0,
        description="年龄（数字）"
    )
    gender: Optional[str] = Field(
        default=None,
        description="性别（male/female/unknown）"
    )
    custom_tags: dict[str, Any] = Field(
        default_factory=dict,
        description="自定义标签键值对"
    )
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)

    model_config = {"validate_assignment": True}

    def to_profile_elements(self) -> list[ProfileElement]:
        """转换为 ProfileElement 列表用于统一处理。"""
        elements = []
        now = datetime.now()
        
        if self.role:
            elements.append(ProfileElement(
                key="explicit/role",
                value=self.role,
                layer=ProfileLayer.EXPLICIT,
                confidence=1.0,
                source="user_explicit",
                evidence=["用户定义的角色人设"],
                created_at=self.created_at,
                updated_at=now,
            ))
        
        if self.style:
            elements.append(ProfileElement(
                key="explicit/style",
                value=self.style,
                layer=ProfileLayer.EXPLICIT,
                confidence=1.0,
                source="user_explicit",
                evidence=["用户定义的回复风格"],
                created_at=self.created_at,
                updated_at=now,
            ))
        
        if self.forbidden:
            elements.append(ProfileElement(
                key="explicit/forbidden",
                value=self.forbidden,
                layer=ProfileLayer.EXPLICIT,
                confidence=1.0,
                source="user_explicit",
                evidence=["用户禁止的回复方式"],
                created_at=self.created_at,
                updated_at=now,
            ))
        
        elements.append(ProfileElement(
            key="explicit/intimacy",
            value=self.intimacy,
            layer=ProfileLayer.EXPLICIT,
            confidence=1.0,
            source="user_explicit",
            evidence=["用户亲密度设置"],
            created_at=self.created_at,
            updated_at=now,
        ))

        if self.age is not None:
            elements.append(ProfileElement(
                key="explicit/age",
                value=self.age,
                layer=ProfileLayer.EXPLICIT,
                confidence=1.0,
                source="user_explicit",
                evidence=["用户年龄设置"],
                created_at=self.created_at,
                updated_at=now,
            ))

        if self.gender is not None:
            elements.append(ProfileElement(
                key="explicit/gender",
                value=self.gender,
                layer=ProfileLayer.EXPLICIT,
                confidence=1.0,
                source="user_explicit",
                evidence=["用户性别设置"],
                created_at=self.created_at,
                updated_at=now,
            ))
        
        return elements


# ============== 行为偏好层 ==============

class BehavioralPreference(BaseModel):
    """单个行为偏好，带上下限范围支持探索/利用更新。
    
    更新公式：new_bound = 0.9 * old_bound + 0.1 * new_signal
    - 探索阶段：数据少时，使用大范围数值 (0.1, 0.5, 0.9)
    - 利用阶段：数据多时，在小范围内随机
    """
    key: str = Field(..., min_length=1, description="偏好标识符")
    value: float = Field(..., ge=0.0, le=1.0, description="当前偏好值")
    lower_bound: float = Field(default=0.0, ge=0.0, le=1.0, description="偏好下限")
    upper_bound: float = Field(default=1.0, ge=0.0, le=1.0, description="偏好上限")
    sample_count: int = Field(default=0, ge=0, description="样本数量，用于判断探索/利用")
    evidence: list[str] = Field(default_factory=list, description="推断依据")
    inference_method: str = Field(default="rule_based", description="推断方法")
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)

    model_config = {"validate_assignment": True}

    @model_validator(mode="after")
    def validate_bounds(self) -> "BehavioralPreference":
        """确保 lower_bound <= value <= upper_bound"""
        if self.lower_bound > self.upper_bound:
            raise ValueError("lower_bound must be <= upper_bound")
        if not (self.lower_bound <= self.value <= self.upper_bound):
            # 自动修正 value 到范围内
            self.value = max(self.lower_bound, min(self.upper_bound, self.value))
        return self

    def update_with_signal(self, signal: float, decay: float = 0.9) -> None:
        """根据用户选择信号更新偏好范围。
        
        Args:
            signal: 用户选择的数值 (0.0-1.0)
            decay: 衰减系数，默认 0.9
        """
        signal = max(0.0, min(1.0, signal))
        
        # 更新上下限：new_bound = decay * old_bound + (1-decay) * signal
        self.lower_bound = decay * self.lower_bound + (1 - decay) * signal
        self.upper_bound = decay * self.upper_bound + (1 - decay) * signal
        
        # 确保上下限有效
        if self.lower_bound > self.upper_bound:
            mid = (self.lower_bound + self.upper_bound) / 2
            self.lower_bound = mid
            self.upper_bound = mid
        
        # 更新当前值为范围中点
        self.value = (self.lower_bound + self.upper_bound) / 2
        self.sample_count += 1
        self.updated_at = datetime.now()
        self.evidence.append(f"signal={signal:.2f} at {self.updated_at.isoformat()}")

    def is_exploration_phase(self, threshold: int = 10) -> bool:
        """判断是否处于探索阶段。"""
        return self.sample_count < threshold

    def get_exploration_values(self) -> list[float]:
        """获取探索阶段的候选值。"""
        if self.is_exploration_phase():
            return [0.1, 0.5, 0.9]
        else:
            # 利用阶段：在当前范围内生成值
            mid = (self.lower_bound + self.upper_bound) / 2
            spread = (self.upper_bound - self.lower_bound) / 4
            return [
                max(0.0, mid - spread),
                mid,
                min(1.0, mid + spread),
            ]

    def to_profile_element(self) -> ProfileElement:
        """转换为 ProfileElement。"""
        return ProfileElement(
            key=self.key,
            value=self.value,
            layer=ProfileLayer.IMPLICIT,
            confidence=1.0 - (self.upper_bound - self.lower_bound),  # 范围越小置信度越高
            source=f"behavioral:{self.inference_method}",
            evidence=self.evidence[-5:],  # 只保留最近5条证据
            created_at=self.created_at,
            updated_at=self.updated_at,
        )


class BehavioralTraits(BaseModel):
    """行为偏好集合，包含预定义的核心偏好维度。
    
    根据用户选择回复的对话历史统计得到。
    """
    # 核心偏好维度
    depth_preference: BehavioralPreference = Field(
        default_factory=lambda: BehavioralPreference(key="depth_preference", value=0.5),
        description="深度偏好：倾向详细解释 vs 简洁回答"
    )
    example_need: BehavioralPreference = Field(
        default_factory=lambda: BehavioralPreference(key="example_need", value=0.5),
        description="示例需求：需要具体例子的程度"
    )
    structure_need: BehavioralPreference = Field(
        default_factory=lambda: BehavioralPreference(key="structure_need", value=0.5),
        description="结构化需求：偏好列表/分点 vs 自然段落"
    )
    long_response_preference: BehavioralPreference = Field(
        default_factory=lambda: BehavioralPreference(key="long_response_preference", value=0.5),
        description="长句子回复偏好"
    )
    allusion_preference: BehavioralPreference = Field(
        default_factory=lambda: BehavioralPreference(key="allusion_preference", value=0.5),
        description="典故偏好：使用典故/引用的程度"
    )
    technical_level: BehavioralPreference = Field(
        default_factory=lambda: BehavioralPreference(key="technical_level", value=0.5),
        description="技术水平：专业术语使用程度"
    )
    
    # 自定义偏好
    custom_preferences: dict[str, BehavioralPreference] = Field(
        default_factory=dict,
        description="自定义行为偏好"
    )
    
    updated_at: datetime = Field(default_factory=datetime.now)

    model_config = {"validate_assignment": True}

    def get_all_preferences(self) -> dict[str, BehavioralPreference]:
        """获取所有偏好（包括预定义和自定义）。"""
        prefs = {
            "depth_preference": self.depth_preference,
            "example_need": self.example_need,
            "structure_need": self.structure_need,
            "long_response_preference": self.long_response_preference,
            "allusion_preference": self.allusion_preference,
            "technical_level": self.technical_level,
        }
        prefs.update(self.custom_preferences)
        return prefs

    def to_profile_elements(self) -> list[ProfileElement]:
        """转换为 ProfileElement 列表。"""
        return [pref.to_profile_element() for pref in self.get_all_preferences().values()]

    def to_dict(self) -> dict[str, float]:
        """转换为简单的 key-value 字典，用于 Prompt 生成。"""
        return {key: pref.value for key, pref in self.get_all_preferences().items()}


# ============== 会话状态层（瞬时画像） ==============

class InteractionMode(str, Enum):
    """交互模式枚举。"""
    NORMAL = "normal"           # 普通对话
    EXPERT = "expert"           # 专家协作
    CASUAL = "casual"           # 休闲聊天
    TASK_ORIENTED = "task"      # 任务导向


class UrgencyLevel(str, Enum):
    """紧急程度枚举。"""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class ConfidenceLevel(str, Enum):
    """用户信心水平枚举。"""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


# ============== 场景定义（基于 scenario.md） ==============

class ScenarioRiskLevel(str, Enum):
    """场景风险等级。
    
    根据双方关系亲密度和对话容错度划分。
    """
    SAFE = "safe"              # Safe / Low Risk - 陌生阶段，低容错，保守
    BALANCED = "balanced"      # Balanced / Medium Risk - 推进关系阶段
    RISKY = "risky"            # Risky / High Reward - 高容错，关系亲密
    RECOVERY = "recovery"      # Recovery / Repair - 关系修复阶段
    NEGATIVE = "negative"      # Negative / Anti-pattern - 危险禁区，需回避


class SafeStrategy(str, Enum):
    """Safe / Low Risk 策略 - 陌生阶段，低容错。"""
    SITUATIONAL_COMMENT = "situational_comment"        # 评论当前情境 - 初次聊天
    LIGHT_HUMOR = "light_humor"                        # 轻幽默，不自嘲 - 破冰
    NEUTRAL_OPEN_QUESTION = "neutral_open_question"    # 开放但不私密 - 陌生期
    SHARED_EXPERIENCE_PROBE = "shared_experience_probe"  # 寻找共同点 - 降低距离
    EMPATHETIC_ACK = "empathetic_ack"                  # 情绪确认 - 对方吐槽
    PACE_MATCHING = "pace_matching"                    # 匹配对方语速/长度 - 回复节奏
    SOFT_CALLBACK = "soft_callback"                    # 轻微回调对方话题 - 连续性
    CURIOSITY_FRAME = "curiosity_frame"                # 好奇而非审问 - 深聊前
    OBSERVATIONAL_FLIRT = "observational_flirt"        # 含蓄观察式调情 - 低风险 flirt
    APPRECIATION_WITHOUT_HOOK = "appreciation_without_hook"  # 无期待赞赏 - 安全夸奖
    CALM_PRESENCE = "calm_presence"                    # 稳定、不过度反应 - 冷场
    LOW_PRESSURE_INVITE = "low_pressure_invite"        # 无压力邀约 - 转场


class BalancedStrategy(str, Enum):
    """Balanced / Medium Risk 策略 - 推进关系阶段。"""
    PLAYFUL_TEASE = "playful_tease"                    # 善意调侃
    DIRECT_COMPLIMENT = "direct_compliment"            # 明确但不过界
    EMOTIONAL_RESONANCE = "emotional_resonance"        # 共鸣情绪
    PERSPECTIVE_FLIP = "perspective_flip"              # 视角反转
    VALUE_SIGNAL = "value_signal"                      # 暗示价值而非炫耀
    MICRO_CHALLENGE = "micro_challenge"                # 轻挑战
    ASSUMPTIVE_FRAME = "assumptive_frame"              # 假设性亲密
    STORY_SNIPPET = "story_snippet"                    # 短故事
    FLIRT_WITH_ESCAPE = "flirt_with_escape"            # 调情但留退路
    SELECTIVE_VULNERABILITY = "selective_vulnerability"  # 选择性暴露
    ENERGY_INJECTION = "energy_injection"              # 提升聊天能量
    FORWARD_REFERENCE = "forward_reference"            # 暗示未来
    CURIOSITY_HOOK = "curiosity_hook"                  # 吊胃口
    CONSENT_CHECK_LIGHT = "consent_check_light"        # 轻确认边界


class RiskyStrategy(str, Enum):
    """Risky / High Reward 策略 - 高容错，关系亲密。"""
    SEXUAL_HINT = "sexual_hint"                        # 易越界
    DOMINANT_LEAD = "dominant_lead"                    # 易被反感
    STRONG_FRAME_CONTROL = "strong_frame_control"      # 易压迫
    BOLD_ASSUMPTION = "bold_assumption"                # 易误判
    FAST_ESCALATION = "fast_escalation"                # 易出局
    TABOO_PLAY = "taboo_play"                          # 社会规范风险
    POLARITY_PUSH = "polarity_push"                    # 爱恨分化
    EMOTIONAL_SPIKE = "emotional_spike"                # 强烈情绪
    INTIMATE_PROJECTION = "intimate_projection"        # 假想亲密
    SCARCITY_SIGNAL = "scarcity_signal"                # 易显操控


class RecoveryStrategy(str, Enum):
    """Recovery / Repair 策略 - 关系修复阶段。"""
    TENSION_RELEASE = "tension_release"                # 缓解尴尬
    BOUNDARY_RESPECT = "boundary_respect"              # 明确退回
    MISSTEP_REPAIR = "misstep_repair"                  # 承认失误
    EMOTIONAL_DEESCALATION = "emotional_deescalation"  # 降低强度
    GRACEFUL_EXIT = "graceful_exit"                    # 优雅结束


class NegativePattern(str, Enum):
    """Negative / Anti-pattern - 危险禁区，需回避。"""
    VALIDATION_SEEKING = "validation_seeking"          # 求认可
    LOGICAL_INTERVIEW = "logical_interview"            # 像面试
    OVER_EXPLAINING = "over_explaining"                # 解释过多
    NEEDINESS_SIGNAL = "neediness_signal"              # 粘人
    PERFORMATIVE_NICENESS = "performative_niceness"    # 讨好型


class ScenarioAnalysis(BaseModel):
    """场景分析结果，由大模型分析对话产生。
    
    用于指导 AI 回复策略选择。
    """
    risk_level: ScenarioRiskLevel = Field(
        default=ScenarioRiskLevel.SAFE,
        description="当前场景风险等级"
    )
    recommended_strategies: list[str] = Field(
        default_factory=list,
        description="推荐的策略列表"
    )
    avoid_patterns: list[str] = Field(
        default_factory=list,
        description="需要回避的模式"
    )
    confidence: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description="场景判断置信度"
    )
    reasoning: str = Field(
        default="",
        description="场景判断的推理过程/依据"
    )
    relationship_stage: str = Field(
        default="stranger",
        description="关系阶段：stranger/acquaintance/friend/intimate"
    )
    emotional_tone: str = Field(
        default="neutral",
        description="情绪基调：positive/neutral/negative/tense"
    )
    conversation_momentum: str = Field(
        default="stable",
        description="对话势头：rising/stable/declining/stalled"
    )
    analyzed_at: datetime = Field(default_factory=datetime.now)

    model_config = {"validate_assignment": True}

    def get_strategy_descriptions(self) -> dict[str, str]:
        """获取推荐策略的描述。"""
        strategy_desc = {
            # Safe strategies
            "situational_comment": "评论当前情境 - 适用于初次聊天",
            "light_humor": "轻幽默，不自嘲 - 适用于破冰",
            "neutral_open_question": "开放但不私密的问题 - 适用于陌生期",
            "shared_experience_probe": "寻找共同点 - 降低距离感",
            "empathetic_ack": "情绪确认 - 对方吐槽时使用",
            "pace_matching": "匹配对方语速/长度 - 调整回复节奏",
            "soft_callback": "轻微回调对方话题 - 保持连续性",
            "curiosity_frame": "好奇而非审问 - 深聊前使用",
            "observational_flirt": "含蓄观察式调情 - 低风险调情",
            "appreciation_without_hook": "无期待赞赏 - 安全夸奖",
            "calm_presence": "稳定、不过度反应 - 冷场时使用",
            "low_pressure_invite": "无压力邀约 - 转场时使用",
            # Balanced strategies
            "playful_tease": "善意调侃",
            "direct_compliment": "明确但不过界的赞美",
            "emotional_resonance": "共鸣情绪",
            "perspective_flip": "视角反转",
            "value_signal": "暗示价值而非炫耀",
            "micro_challenge": "轻挑战",
            "assumptive_frame": "假设性亲密",
            "story_snippet": "短故事分享",
            "flirt_with_escape": "调情但留退路",
            "selective_vulnerability": "选择性暴露",
            "energy_injection": "提升聊天能量",
            "forward_reference": "暗示未来",
            "curiosity_hook": "吊胃口",
            "consent_check_light": "轻确认边界",
            # Risky strategies
            "sexual_hint": "性暗示 - 易越界",
            "dominant_lead": "主导引领 - 易被反感",
            "strong_frame_control": "强框架控制 - 易压迫",
            "bold_assumption": "大胆假设 - 易误判",
            "fast_escalation": "快速升级 - 易出局",
            "taboo_play": "禁忌话题 - 社会规范风险",
            "polarity_push": "极性推动 - 爱恨分化",
            "emotional_spike": "情绪高峰 - 强烈情绪",
            "intimate_projection": "亲密投射 - 假想亲密",
            "scarcity_signal": "稀缺信号 - 易显操控",
            # Recovery strategies
            "tension_release": "缓解尴尬",
            "boundary_respect": "明确退回边界",
            "misstep_repair": "承认失误",
            "emotional_deescalation": "降低情绪强度",
            "graceful_exit": "优雅结束",
        }
        return {s: strategy_desc.get(s, s) for s in self.recommended_strategies}

    def to_profile_element(self) -> ProfileElement:
        """转换为 ProfileElement。"""
        return ProfileElement(
            key="session/scenario",
            value={
                "risk_level": self.risk_level.value,
                "strategies": self.recommended_strategies,
                "avoid": self.avoid_patterns,
                "relationship_stage": self.relationship_stage,
                "emotional_tone": self.emotional_tone,
                "momentum": self.conversation_momentum,
            },
            layer=ProfileLayer.CONTEXTUAL,
            confidence=self.confidence,
            source="llm_scenario_analysis",
            evidence=[self.reasoning] if self.reasoning else [],
            created_at=self.analyzed_at,
            updated_at=self.analyzed_at,
        )


class SessionState(BaseModel):
    """当前对话状态（瞬时画像）。
    
    由分析用户选择回复的对话得到，优先级高于历史行为偏好。
    包含场景分析结果，用于指导 AI 回复策略。
    """
    conversation_id: Optional[str] = Field(default=None, description="会话ID")
    current_goal: str = Field(default="", description="当前目标：邀约、调情、咨询等")
    interaction_mode: InteractionMode = Field(
        default=InteractionMode.NORMAL,
        description="交互模式"
    )
    urgency: UrgencyLevel = Field(
        default=UrgencyLevel.LOW,
        description="紧急程度"
    )
    confidence_level: ConfidenceLevel = Field(
        default=ConfidenceLevel.MEDIUM,
        description="用户信心水平"
    )
    patience: str = Field(default="medium", description="用户耐心程度")
    active_topics: list[str] = Field(default_factory=list, description="当前活跃话题")
    
    # 场景分析（核心新增）
    scenario: Optional[ScenarioAnalysis] = Field(
        default=None,
        description="场景分析结果，由大模型分析对话产生"
    )
    
    temporary_attributes: dict[str, Any] = Field(
        default_factory=dict,
        description="临时属性"
    )
    expires_at: Optional[datetime] = Field(default=None, description="过期时间")
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)

    model_config = {"validate_assignment": True}

    def is_expired(self) -> bool:
        """检查会话状态是否已过期。"""
        if self.expires_at is None:
            return False
        return datetime.now() > self.expires_at

    def to_profile_elements(self) -> list[ProfileElement]:
        """转换为 ProfileElement 列表。"""
        now = datetime.now()
        elements = []
        
        if self.current_goal:
            elements.append(ProfileElement(
                key="session/goal",
                value=self.current_goal,
                layer=ProfileLayer.CONTEXTUAL,
                confidence=0.8,
                source="session_inference",
                evidence=["从当前对话推断"],
                created_at=self.created_at,
                updated_at=now,
            ))
        
        elements.append(ProfileElement(
            key="session/interaction_mode",
            value=self.interaction_mode.value,
            layer=ProfileLayer.CONTEXTUAL,
            confidence=0.8,
            source="session_inference",
            evidence=["从对话长度和内容推断"],
            created_at=self.created_at,
            updated_at=now,
        ))
        
        # 添加场景分析结果
        if self.scenario:
            elements.append(self.scenario.to_profile_element())
        
        return elements

    def get_recommended_strategies(self) -> list[str]:
        """获取当前推荐的策略列表。"""
        if self.scenario:
            return self.scenario.recommended_strategies
        return []

    def get_avoid_patterns(self) -> list[str]:
        """获取需要回避的模式列表。"""
        if self.scenario:
            return self.scenario.avoid_patterns
        return []

    def get_risk_level(self) -> ScenarioRiskLevel:
        """获取当前场景风险等级。"""
        if self.scenario:
            return self.scenario.risk_level
        return ScenarioRiskLevel.SAFE


# ============== 行为信号（用于实时计算） ==============

class BehaviorSignals(BaseModel):
    """行为信号，用于实时计算偏好更新。
    
    不存储，直接用于计算。
    """
    asked_for_examples: bool = Field(default=False, description="是否要求示例")
    asked_why: bool = Field(default=False, description="是否追问原因")
    rejected_answer: bool = Field(default=False, description="是否拒绝回答")
    selected_response_index: Optional[int] = Field(default=None, description="选择的回复索引")
    message_length: str = Field(default="medium", description="消息长度: short/medium/long")
    response_time_seconds: Optional[float] = Field(default=None, description="响应时间（秒）")
    custom_signals: dict[str, Any] = Field(default_factory=dict, description="自定义信号")
    timestamp: datetime = Field(default_factory=datetime.now)

    model_config = {"validate_assignment": True}


# ============== Trait Vector（受控 25 维特征向量） ==============

class TraitState(BaseModel):
    """单个 Trait 的状态。

    用于 Stage3：数值更新、证据累积、冻结、回滚等。
    """

    value: float = Field(default=0.5, ge=0.0, le=1.0, description="Trait 数值 (0.0-1.0)")
    evidence_count: int = Field(default=0, ge=0, description="证据累积次数")
    confidence: float = Field(default=0.0, ge=0.0, le=1.0, description="当前置信度")
    last_direction: int = Field(default=0, description="上一次推断的方向: -1/0/+1")
    direction_streak: int = Field(default=0, ge=0, description="连续一致方向计数")
    frozen: bool = Field(default=False, description="是否冻结（冻结后不自动更新）")
    evidence: list[str] = Field(default_factory=list, description="证据（保留最近若干条）")
    last_updated_at: datetime = Field(default_factory=datetime.now)

    model_config = {"validate_assignment": True}


class TraitVector(BaseModel):
    """标准 Trait Schema 对应的受控特征向量。"""

    schema_version: str = Field(default="v1.0", min_length=1)
    traits: dict[str, TraitState] = Field(default_factory=dict)
    updated_at: datetime = Field(default_factory=datetime.now)

    model_config = {"validate_assignment": True}

    def get_or_create(self, trait_name: str, default_value: float = 0.5) -> TraitState:
        if trait_name not in self.traits:
            self.traits[trait_name] = TraitState(value=default_value)
        return self.traits[trait_name]

    def to_profile_elements(self) -> list[ProfileElement]:
        now = datetime.now()
        elements: list[ProfileElement] = []
        for trait_name, state in self.traits.items():
            elements.append(
                ProfileElement(
                    key=f"trait_vector/{trait_name}",
                    value=state.value,
                    layer=ProfileLayer.IMPLICIT,
                    confidence=state.confidence,
                    source=f"trait_vector:{self.schema_version}",
                    evidence=state.evidence[-5:],
                    created_at=now,
                    updated_at=state.last_updated_at,
                )
            )
        return elements


# ============== 完整用户画像 ==============

class UserProfile(BaseModel):
    """完整用户画像，聚合三层数据。
    
    优先级：explicit > session_state > behavioral
    """
    user_id: str = Field(..., min_length=1, description="用户唯一标识")
    
    # 三层画像数据
    explicit: ExplicitTags = Field(
        default_factory=ExplicitTags,
        description="显式标签层（用户定义，权重最高）"
    )
    behavioral: BehavioralTraits = Field(
        default_factory=BehavioralTraits,
        description="行为偏好层（历史学习）"
    )
    session_state: Optional[SessionState] = Field(
        default=None,
        description="会话状态层（瞬时画像）"
    )

    trait_vector: Optional[TraitVector] = Field(
        default=None,
        description="受控特征向量（Stage3，标准 Trait Schema）",
    )
    
    # 元数据
    version: int = Field(default=1, ge=1, description="画像版本号")
    last_update_source: Optional[str] = Field(
        default=None,
        description="最后一次更新来源（如 trait_mapping/manual_override/rollback 等）",
    )
    last_update_trigger_conversation_id: Optional[str] = Field(
        default=None,
        description="触发最后一次更新的 conversation_id（如有）",
    )
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)

    model_config = {"validate_assignment": True}

    def get_all_elements(self) -> dict[str, ProfileElement]:
        """获取所有画像元素，按优先级合并。
        
        优先级：explicit > session_state > trait_vector > behavioral
        """
        all_elements: dict[str, ProfileElement] = {}
        
        # 1. 先添加行为偏好（最低优先级）
        for elem in self.behavioral.to_profile_elements():
            all_elements[elem.key] = elem

        # 2. 添加 trait_vector（覆盖行为偏好）
        if self.trait_vector is not None:
            for elem in self.trait_vector.to_profile_elements():
                all_elements[elem.key] = elem
        
        # 3. 添加会话状态（覆盖行为偏好/trait_vector）
        if self.session_state and not self.session_state.is_expired():
            for elem in self.session_state.to_profile_elements():
                all_elements[elem.key] = elem
        
        # 4. 添加显式标签（最高优先级，覆盖其他）
        for elem in self.explicit.to_profile_elements():
            all_elements[elem.key] = elem
        
        return all_elements

    def increment_version(self) -> None:
        """递增版本号并更新时间戳。"""
        self.version += 1
        self.updated_at = datetime.now()

    def update_behavioral_from_signals(self, signals: BehaviorSignals) -> None:
        """根据行为信号更新行为偏好。
        
        规则驱动的简单更新逻辑。
        """
        if signals.asked_why:
            self.behavioral.depth_preference.update_with_signal(
                self.behavioral.depth_preference.value + 0.1
            )
        
        if signals.asked_for_examples:
            self.behavioral.example_need.update_with_signal(
                self.behavioral.example_need.value + 0.1
            )
        
        if signals.message_length == "long":
            self.behavioral.long_response_preference.update_with_signal(
                self.behavioral.long_response_preference.value + 0.05
            )
            self.behavioral.technical_level.update_with_signal(
                self.behavioral.technical_level.value + 0.03
            )
        
        self.behavioral.updated_at = datetime.now()
        self.increment_version()

    def to_prompt_dict(self) -> dict[str, Any]:
        """转换为 Prompt 友好的字典格式。
        
        用于生成 LLM 消费的画像表示。
        """
        result = {
            "user_id": self.user_id,
            "explicit": {
                "response_style": self.explicit.style,
                "forbidden": self.explicit.forbidden,
                "role": self.explicit.role,
                "intimacy": self.explicit.intimacy,
                "age": self.explicit.age,
                "gender": self.explicit.gender,
            },
            "behavioral": self.behavioral.to_dict(),
        }
        
        if self.session_state and not self.session_state.is_expired():
            session_dict = {
                "goal": self.session_state.current_goal,
                "mode": self.session_state.interaction_mode.value,
                "urgency": self.session_state.urgency.value,
            }
            
            # 添加场景分析信息
            if self.session_state.scenario:
                scenario = self.session_state.scenario
                session_dict["scenario"] = {
                    "risk_level": scenario.risk_level.value,
                    "recommended_strategies": scenario.recommended_strategies,
                    "avoid_patterns": scenario.avoid_patterns,
                    "relationship_stage": scenario.relationship_stage,
                    "emotional_tone": scenario.emotional_tone,
                    "momentum": scenario.conversation_momentum,
                }
            
            result["session"] = session_dict
        
        return result


# ============== 多用户画像支持 ==============

class MultiProfileUser(BaseModel):
    """多画像用户，支持针对不同对象的不同画像。
    
    例如：文静妹子、活泼妹子、泼辣妹子等不同场景。
    """
    user_id: str = Field(..., min_length=1, description="用户唯一标识")
    profiles: dict[str, UserProfile] = Field(
        default_factory=dict,
        description="按场景/对象分类的画像集合"
    )
    default_profile_key: str = Field(default="default", description="默认画像键")
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)

    model_config = {"validate_assignment": True}

    def get_profile(self, key: Optional[str] = None) -> UserProfile:
        """获取指定画像，不存在则返回默认画像。"""
        key = key or self.default_profile_key
        if key not in self.profiles:
            # 创建默认画像
            self.profiles[key] = UserProfile(user_id=f"{self.user_id}:{key}")
        return self.profiles[key]

    def set_profile(self, key: str, profile: UserProfile) -> None:
        """设置指定画像。"""
        self.profiles[key] = profile
        self.updated_at = datetime.now()


# ============== 兼容旧接口的别名 ==============

# 保持向后兼容
ExplicitTag = ExplicitTags
LearnedPreference = BehavioralPreference
ContextualOverlay = SessionState
