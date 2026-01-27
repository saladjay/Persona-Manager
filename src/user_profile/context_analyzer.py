"""Context Analyzer for User Profile Service.

分析对话上下文，生成上下文敏感的画像视图。

核心功能：
- 分析对话上下文，识别相关画像维度（Requirement 3.1）
- 动态调整活跃画像视图（Requirement 3.2）
- 管理上下文覆盖层（Requirement 3.3）
- 提取可持久化的上下文洞察（Requirement 3.4）

Requirements: 3.1, 3.2, 3.3, 3.4
"""

from datetime import datetime, timedelta
from typing import Any, Optional

from pydantic import BaseModel, Field

from .models import (
    ConfidenceLevel,
    InteractionMode,
    ProfileElement,
    ProfileLayer,
    SessionState,
    UrgencyLevel,
    UserProfile,
)


class ConversationMessage(BaseModel):
    """对话消息。"""
    role: str = Field(..., description="消息角色: user/assistant/system")
    content: str = Field(..., description="消息内容")
    # timestamp: datetime = Field(default_factory=datetime.now)
    # metadata: dict[str, Any] = Field(default_factory=dict)


class ConversationContext(BaseModel):
    """对话上下文。
    
    包含当前对话的完整上下文信息，用于分析和生成上下文覆盖层。
    """
    conversation_id: str = Field(..., min_length=1, description="会话ID")
    messages: list[ConversationMessage] = Field(
        default_factory=list,
        description="对话历史"
    )
    current_intent: Optional[str] = Field(default=None, description="当前意图")
    active_topics: list[str] = Field(default_factory=list, description="活跃话题")
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=datetime.now)

    model_config = {"validate_assignment": True}

    def get_user_messages(self) -> list[ConversationMessage]:
        """获取所有用户消息。"""
        return [msg for msg in self.messages if msg.role == "user"]

    def get_last_n_messages(self, n: int) -> list[ConversationMessage]:
        """获取最近 n 条消息。"""
        return self.messages[-n:] if len(self.messages) >= n else self.messages

    def get_total_user_chars(self) -> int:
        """获取用户消息总字符数。"""
        return sum(len(msg.content) for msg in self.get_user_messages())


class ContextualOverlay(BaseModel):
    """上下文覆盖层。
    
    基于对话上下文生成的临时画像调整，用于动态调整活跃画像视图。
    Requirement 3.3: 瞬时上下文覆盖层
    """
    relevant_dimensions: list[str] = Field(
        default_factory=list,
        description="与当前上下文相关的画像维度"
    )
    adjusted_weights: dict[str, float] = Field(
        default_factory=dict,
        description="调整后的维度权重"
    )
    temporary_attributes: dict[str, Any] = Field(
        default_factory=dict,
        description="临时属性"
    )
    inferred_intent: Optional[str] = Field(default=None, description="推断的意图")
    inferred_topics: list[str] = Field(default_factory=list, description="推断的话题")
    expires_at: Optional[datetime] = Field(default=None, description="过期时间")
    created_at: datetime = Field(default_factory=datetime.now)

    model_config = {"validate_assignment": True}

    def is_expired(self) -> bool:
        """检查覆盖层是否已过期。"""
        if self.expires_at is None:
            return False
        return datetime.now() > self.expires_at

    def to_session_state(self, conversation_id: str) -> SessionState:
        """转换为 SessionState 用于画像合并。"""
        return SessionState(
            conversation_id=conversation_id,
            current_goal=self.inferred_intent or "",
            interaction_mode=self._infer_interaction_mode(),
            urgency=self._infer_urgency(),
            active_topics=self.inferred_topics,
            temporary_attributes=self.temporary_attributes,
            expires_at=self.expires_at,
        )

    def _infer_interaction_mode(self) -> InteractionMode:
        """从临时属性推断交互模式。"""
        mode = self.temporary_attributes.get("interaction_mode")
        if mode:
            try:
                return InteractionMode(mode)
            except ValueError:
                pass
        return InteractionMode.NORMAL

    def _infer_urgency(self) -> UrgencyLevel:
        """从临时属性推断紧急程度。"""
        urgency = self.temporary_attributes.get("urgency")
        if urgency:
            try:
                return UrgencyLevel(urgency)
            except ValueError:
                pass
        return UrgencyLevel.LOW


class PersistentInsight(BaseModel):
    """可持久化的上下文洞察。
    
    从对话上下文中提取的、值得持久化到基础画像的洞察。
    Requirement 3.4: 选择性持久化上下文洞察
    """
    key: str = Field(..., description="洞察键")
    value: Any = Field(..., description="洞察值")
    confidence: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description="置信度"
    )
    evidence: list[str] = Field(default_factory=list, description="支撑证据")
    source_conversation_id: str = Field(..., description="来源会话ID")
    created_at: datetime = Field(default_factory=datetime.now)

    def to_profile_element(self) -> ProfileElement:
        """转换为 ProfileElement 用于持久化。"""
        return ProfileElement(
            key=f"insight/{self.key}",
            value=self.value,
            layer=ProfileLayer.IMPLICIT,
            confidence=self.confidence,
            source=f"context_insight:{self.source_conversation_id}",
            evidence=self.evidence,
            created_at=self.created_at,
            updated_at=datetime.now(),
        )



class ContextAnalyzer:
    """上下文分析器。
    
    分析对话上下文，生成上下文敏感的画像视图。
    
    核心功能：
    - analyze_context: 分析上下文生成覆盖层（Requirement 3.1, 3.2）
    - identify_relevant_dimensions: 识别相关画像维度（Requirement 3.1）
    - extract_persistent_insights: 提取可持久化洞察（Requirement 3.4）
    - manage_overlay: 管理上下文覆盖层生命周期（Requirement 3.3）
    
    Requirements: 3.1, 3.2, 3.3, 3.4
    """
    
    # 话题关键词映射到画像维度
    TOPIC_DIMENSION_MAPPING: dict[str, list[str]] = {
        "技术": ["technical_level", "depth_preference", "structure_need"],
        "编程": ["technical_level", "example_need", "structure_need"],
        "代码": ["technical_level", "example_need"],
        "学习": ["depth_preference", "example_need"],
        "工作": ["structure_need", "depth_preference"],
        "休闲": ["long_response_preference", "allusion_preference"],
        "聊天": ["long_response_preference"],
        "咨询": ["depth_preference", "structure_need"],
        "问题": ["example_need", "depth_preference"],
        "帮助": ["depth_preference", "example_need"],
    }
    
    # 意图关键词
    INTENT_KEYWORDS: dict[str, list[str]] = {
        "咨询": ["怎么", "如何", "什么是", "为什么", "能不能", "可以吗"],
        "任务": ["帮我", "请", "需要", "做一个", "写一个", "生成"],
        "闲聊": ["你好", "嗨", "聊聊", "说说", "讲讲"],
        "学习": ["学习", "了解", "理解", "掌握", "入门"],
        "调试": ["报错", "错误", "bug", "问题", "不工作", "失败"],
    }
    
    # 紧急程度关键词
    URGENCY_KEYWORDS: dict[str, list[str]] = {
        "high": ["紧急", "马上", "立刻", "急", "赶紧", "尽快", "ASAP"],
        "medium": ["今天", "尽量", "希望"],
        "low": [],
    }
    
    # 默认覆盖层过期时间（分钟）
    DEFAULT_OVERLAY_TTL_MINUTES: int = 30
    
    def __init__(
        self,
        overlay_ttl_minutes: int = DEFAULT_OVERLAY_TTL_MINUTES,
    ) -> None:
        """初始化上下文分析器。
        
        Args:
            overlay_ttl_minutes: 覆盖层默认过期时间（分钟）
        """
        self.overlay_ttl_minutes = overlay_ttl_minutes
        self._active_overlays: dict[str, ContextualOverlay] = {}
    
    def analyze_context(
        self,
        context: ConversationContext,
        profile: Optional[UserProfile] = None,
    ) -> ContextualOverlay:
        """分析对话上下文，生成上下文覆盖层。
        
        Requirement 3.1: 识别相关画像维度
        Requirement 3.2: 动态调整活跃画像视图
        
        Args:
            context: 对话上下文
            profile: 可选的用户画像，用于个性化分析
            
        Returns:
            上下文覆盖层
        """
        # 识别相关维度
        relevant_dimensions = self.identify_relevant_dimensions(context)
        
        # 推断意图
        inferred_intent = self._infer_intent(context)
        
        # 推断话题
        inferred_topics = self._infer_topics(context)
        
        # 计算维度权重调整
        adjusted_weights = self._calculate_weight_adjustments(
            context, relevant_dimensions, profile
        )
        
        # 提取临时属性
        temporary_attributes = self._extract_temporary_attributes(context)
        
        # 计算过期时间
        expires_at = datetime.now() + timedelta(minutes=self.overlay_ttl_minutes)
        
        overlay = ContextualOverlay(
            relevant_dimensions=relevant_dimensions,
            adjusted_weights=adjusted_weights,
            temporary_attributes=temporary_attributes,
            inferred_intent=inferred_intent,
            inferred_topics=inferred_topics,
            expires_at=expires_at,
        )
        
        # 缓存覆盖层
        self._active_overlays[context.conversation_id] = overlay
        
        return overlay
    
    def identify_relevant_dimensions(
        self,
        context: ConversationContext,
    ) -> list[str]:
        """识别与当前上下文相关的画像维度。
        
        Requirement 3.1: 识别相关画像维度
        
        Args:
            context: 对话上下文
            
        Returns:
            相关维度列表
        """
        dimensions: set[str] = set()
        
        # 从活跃话题识别维度
        for topic in context.active_topics:
            topic_lower = topic.lower()
            for keyword, dims in self.TOPIC_DIMENSION_MAPPING.items():
                if keyword in topic_lower:
                    dimensions.update(dims)
        
        # 从消息内容识别维度
        all_content = " ".join(
            msg.content for msg in context.get_user_messages()
        )
        for keyword, dims in self.TOPIC_DIMENSION_MAPPING.items():
            if keyword in all_content:
                dimensions.update(dims)
        
        # 根据消息长度推断维度
        avg_msg_length = self._calculate_avg_message_length(context)
        if avg_msg_length > 200:
            dimensions.add("depth_preference")
            dimensions.add("long_response_preference")
        elif avg_msg_length < 50:
            dimensions.add("structure_need")
        
        # 如果没有识别到任何维度，返回默认维度
        if not dimensions:
            dimensions = {"depth_preference", "example_need"}
        
        return sorted(list(dimensions))
    
    def extract_persistent_insights(
        self,
        overlay: ContextualOverlay,
        context: ConversationContext,
        min_confidence: float = 0.6,
    ) -> list[PersistentInsight]:
        """从上下文覆盖层中提取可持久化的洞察。
        
        Requirement 3.4: 选择性持久化上下文洞察
        
        Args:
            overlay: 上下文覆盖层
            context: 对话上下文
            min_confidence: 最小置信度阈值
            
        Returns:
            可持久化的洞察列表
        """
        insights: list[PersistentInsight] = []
        
        # 从推断的意图提取洞察
        if overlay.inferred_intent:
            intent_confidence = self._calculate_intent_confidence(
                overlay.inferred_intent, context
            )
            if intent_confidence >= min_confidence:
                insights.append(PersistentInsight(
                    key=f"preferred_intent/{overlay.inferred_intent}",
                    value=overlay.inferred_intent,
                    confidence=intent_confidence,
                    evidence=[f"从会话 {context.conversation_id} 推断"],
                    source_conversation_id=context.conversation_id,
                ))
        
        # 从话题偏好提取洞察
        for topic in overlay.inferred_topics:
            topic_confidence = self._calculate_topic_confidence(topic, context)
            if topic_confidence >= min_confidence:
                insights.append(PersistentInsight(
                    key=f"topic_interest/{topic}",
                    value=topic,
                    confidence=topic_confidence,
                    evidence=[f"在会话 {context.conversation_id} 中讨论"],
                    source_conversation_id=context.conversation_id,
                ))
        
        # 从维度权重调整提取洞察
        for dim, weight in overlay.adjusted_weights.items():
            if abs(weight - 0.5) > 0.2:  # 显著偏离中值
                insights.append(PersistentInsight(
                    key=f"dimension_preference/{dim}",
                    value=weight,
                    confidence=min_confidence,
                    evidence=[f"从会话 {context.conversation_id} 的交互模式推断"],
                    source_conversation_id=context.conversation_id,
                ))
        
        return insights
    
    def get_overlay(
        self,
        conversation_id: str,
    ) -> Optional[ContextualOverlay]:
        """获取指定会话的上下文覆盖层。
        
        Requirement 3.3: 管理上下文覆盖层
        
        Args:
            conversation_id: 会话ID
            
        Returns:
            上下文覆盖层，如果不存在或已过期则返回 None
        """
        overlay = self._active_overlays.get(conversation_id)
        if overlay and not overlay.is_expired():
            return overlay
        
        # 清理过期覆盖层
        if overlay and overlay.is_expired():
            del self._active_overlays[conversation_id]
        
        return None
    
    def update_overlay(
        self,
        conversation_id: str,
        context: ConversationContext,
        profile: Optional[UserProfile] = None,
    ) -> ContextualOverlay:
        """更新指定会话的上下文覆盖层。
        
        Requirement 3.2: 动态调整活跃画像视图
        
        Args:
            conversation_id: 会话ID
            context: 新的对话上下文
            profile: 可选的用户画像
            
        Returns:
            更新后的上下文覆盖层
        """
        return self.analyze_context(context, profile)
    
    def remove_overlay(self, conversation_id: str) -> bool:
        """移除指定会话的上下文覆盖层。
        
        Requirement 3.3: 管理上下文覆盖层生命周期
        
        Args:
            conversation_id: 会话ID
            
        Returns:
            是否成功移除
        """
        if conversation_id in self._active_overlays:
            del self._active_overlays[conversation_id]
            return True
        return False
    
    def cleanup_expired_overlays(self) -> int:
        """清理所有过期的覆盖层。
        
        Returns:
            清理的覆盖层数量
        """
        expired_ids = [
            cid for cid, overlay in self._active_overlays.items()
            if overlay.is_expired()
        ]
        for cid in expired_ids:
            del self._active_overlays[cid]
        return len(expired_ids)
    
    def create_empty_overlay(
        self,
        conversation_id: str,
    ) -> ContextualOverlay:
        """创建空的上下文覆盖层。
        
        Requirement 3.3: 即使覆盖层为空也应支持
        
        Args:
            conversation_id: 会话ID
            
        Returns:
            空的上下文覆盖层
        """
        overlay = ContextualOverlay(
            expires_at=datetime.now() + timedelta(minutes=self.overlay_ttl_minutes),
        )
        self._active_overlays[conversation_id] = overlay
        return overlay
    
    def _infer_intent(self, context: ConversationContext) -> Optional[str]:
        """从上下文推断用户意图。"""
        # 优先使用显式设置的意图
        if context.current_intent:
            return context.current_intent
        
        # 从消息内容推断
        user_messages = context.get_user_messages()
        if not user_messages:
            return None
        
        # 分析最近的用户消息
        recent_content = " ".join(
            msg.content for msg in user_messages[-3:]
        )
        
        intent_scores: dict[str, int] = {}
        for intent, keywords in self.INTENT_KEYWORDS.items():
            score = sum(1 for kw in keywords if kw in recent_content)
            if score > 0:
                intent_scores[intent] = score
        
        if intent_scores:
            return max(intent_scores, key=intent_scores.get)
        
        return None
    
    def _infer_topics(self, context: ConversationContext) -> list[str]:
        """从上下文推断话题。"""
        topics: set[str] = set(context.active_topics)
        
        # 从消息内容提取话题关键词
        all_content = " ".join(
            msg.content for msg in context.get_user_messages()
        )
        
        for keyword in self.TOPIC_DIMENSION_MAPPING.keys():
            if keyword in all_content:
                topics.add(keyword)
        
        return sorted(list(topics))
    
    def _calculate_weight_adjustments(
        self,
        context: ConversationContext,
        relevant_dimensions: list[str],
        profile: Optional[UserProfile],
    ) -> dict[str, float]:
        """计算维度权重调整。"""
        adjustments: dict[str, float] = {}
        
        # 基于消息特征调整权重
        avg_length = self._calculate_avg_message_length(context)
        
        for dim in relevant_dimensions:
            base_weight = 0.5
            
            # 根据消息长度调整
            if dim == "depth_preference":
                if avg_length > 200:
                    base_weight = 0.7
                elif avg_length < 50:
                    base_weight = 0.3
            
            elif dim == "long_response_preference":
                if avg_length > 150:
                    base_weight = 0.7
                elif avg_length < 80:
                    base_weight = 0.3
            
            elif dim == "structure_need":
                # 短消息通常需要更结构化的回复
                if avg_length < 100:
                    base_weight = 0.6
            
            elif dim == "example_need":
                # 检查是否有请求示例的关键词
                content = " ".join(msg.content for msg in context.get_user_messages())
                if any(kw in content for kw in ["例子", "示例", "比如", "举例"]):
                    base_weight = 0.8
            
            # 如果有用户画像，结合历史偏好
            if profile and hasattr(profile.behavioral, dim):
                pref = getattr(profile.behavioral, dim, None)
                if pref and hasattr(pref, 'value'):
                    # 加权平均：70% 上下文推断 + 30% 历史偏好
                    base_weight = 0.7 * base_weight + 0.3 * pref.value
            
            adjustments[dim] = round(base_weight, 2)
        
        return adjustments
    
    def _extract_temporary_attributes(
        self,
        context: ConversationContext,
    ) -> dict[str, Any]:
        """提取临时属性。"""
        attrs: dict[str, Any] = {}
        
        # 推断紧急程度
        urgency = self._infer_urgency(context)
        if urgency != "low":
            attrs["urgency"] = urgency
        
        # 推断交互模式
        interaction_mode = self._infer_interaction_mode(context)
        attrs["interaction_mode"] = interaction_mode
        
        # 添加消息统计
        attrs["message_count"] = len(context.messages)
        attrs["user_message_count"] = len(context.get_user_messages())
        
        return attrs
    
    def _infer_urgency(self, context: ConversationContext) -> str:
        """推断紧急程度。"""
        content = " ".join(msg.content for msg in context.get_user_messages())
        
        for level, keywords in self.URGENCY_KEYWORDS.items():
            if any(kw in content for kw in keywords):
                return level
        
        return "low"
    
    def _infer_interaction_mode(self, context: ConversationContext) -> str:
        """推断交互模式。"""
        user_messages = context.get_user_messages()
        if not user_messages:
            return InteractionMode.NORMAL.value
        
        avg_length = self._calculate_avg_message_length(context)
        content = " ".join(msg.content for msg in user_messages)
        
        # 检查是否是任务导向
        task_keywords = ["帮我", "请", "需要", "做一个", "写一个"]
        if any(kw in content for kw in task_keywords):
            return InteractionMode.TASK_ORIENTED.value
        
        # 检查是否是专家模式（长消息、技术内容）
        tech_keywords = ["代码", "函数", "类", "API", "算法", "架构"]
        if avg_length > 150 and any(kw in content for kw in tech_keywords):
            return InteractionMode.EXPERT.value
        
        # 检查是否是休闲聊天
        casual_keywords = ["你好", "嗨", "聊聊", "无聊"]
        if any(kw in content for kw in casual_keywords) and avg_length < 100:
            return InteractionMode.CASUAL.value
        
        return InteractionMode.NORMAL.value
    
    def _calculate_avg_message_length(self, context: ConversationContext) -> float:
        """计算用户消息平均长度。"""
        user_messages = context.get_user_messages()
        if not user_messages:
            return 0.0
        return sum(len(msg.content) for msg in user_messages) / len(user_messages)
    
    def _calculate_intent_confidence(
        self,
        intent: str,
        context: ConversationContext,
    ) -> float:
        """计算意图推断的置信度。"""
        keywords = self.INTENT_KEYWORDS.get(intent, [])
        if not keywords:
            return 0.5
        
        content = " ".join(msg.content for msg in context.get_user_messages())
        matches = sum(1 for kw in keywords if kw in content)
        
        # 基于匹配数量计算置信度
        return min(0.5 + matches * 0.1, 0.9)
    
    def _calculate_topic_confidence(
        self,
        topic: str,
        context: ConversationContext,
    ) -> float:
        """计算话题推断的置信度。"""
        # 如果是显式设置的话题，置信度较高
        if topic in context.active_topics:
            return 0.8
        
        # 否则基于出现频率计算
        content = " ".join(msg.content for msg in context.get_user_messages())
        occurrences = content.count(topic)
        
        return min(0.5 + occurrences * 0.1, 0.85)
