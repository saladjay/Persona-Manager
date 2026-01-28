"""Profile Serializer for User Profile Service.

将用户画像序列化为不同格式以适配 LLM/VLM 消费：
- Prompt 格式：自然语言描述，用于 System Prompt
- Tool 格式：结构化 JSON，用于 Function Calling
- Memory 格式：向量友好格式，用于 RAG

Requirements: 4.1, 4.2, 4.3, 4.4, 4.5
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Optional

from .models import (
    ProfileElement,
    ProfileLayer,
    UserProfile,
)
from .profile_merger import MergedProfileView
from .intimacy import intimacy_label_en, intimacy_label_zh
from .config import get_age_segment_label


class OutputFormat(Enum):
    """输出格式枚举。"""
    PROMPT = "prompt"    # 自然语言描述，用于 System Prompt
    TOOL = "tool"        # 结构化 JSON，用于 Function Calling
    MEMORY = "memory"    # 向量友好格式，用于 RAG


@dataclass
class SerializationConfig:
    """序列化配置。
    
    Requirement 4.4: 支持可配置的画像序列化格式
    """
    format: OutputFormat = OutputFormat.PROMPT
    max_tokens: Optional[int] = None
    include_confidence: bool = False
    include_evidence: bool = False
    language: str = "zh"  # 输出语言：zh/en


class ProfileSerializer:
    """画像序列化器。
    
    将用户画像转换为 LLM/VLM 友好的格式。
    
    Requirements:
    - 4.1: Prompt 友好的文本表示
    - 4.2: 结构化 JSON 用于 Tool/Function 调用
    - 4.3: 向量可嵌入的 Memory 格式
    - 4.4: 可配置的序列化格式
    - 4.5: 基于可配置阈值限制输出 token 数
    """
    
    # 简单的 token 估算：中文约 1.5 字符/token，英文约 4 字符/token
    CHARS_PER_TOKEN_ZH = 1.5
    CHARS_PER_TOKEN_EN = 4.0
    
    def __init__(self) -> None:
        """初始化序列化器。"""
        pass
    
    def serialize(
        self,
        profile: UserProfile,
        config: SerializationConfig,
    ) -> str | dict:
        """序列化画像。
        
        Args:
            profile: 用户画像
            config: 序列化配置
            
        Returns:
            序列化结果（字符串或字典）
        """
        if config.format == OutputFormat.PROMPT:
            result = self.to_prompt(
                profile,
                max_tokens=config.max_tokens,
                include_confidence=config.include_confidence,
                include_evidence=config.include_evidence,
                language=config.language,
            )
        elif config.format == OutputFormat.TOOL:
            result = self.to_tool_schema(
                profile,
                include_confidence=config.include_confidence,
            )
        elif config.format == OutputFormat.MEMORY:
            result = self.to_memory_format(
                profile,
                max_tokens=config.max_tokens,
                language=config.language,
            )
        else:
            raise ValueError(f"Unsupported format: {config.format}")
        
        return result
    
    def to_prompt(
        self,
        profile: UserProfile,
        max_tokens: Optional[int] = 500,
        include_confidence: bool = False,
        include_evidence: bool = False,
        language: str = "zh",
    ) -> str:
        """转换为 Prompt 友好的文本。
        
        Requirement 4.1: 返回 prompt 友好的文本表示
        
        Args:
            profile: 用户画像
            max_tokens: 最大 token 数限制
            include_confidence: 是否包含置信度
            include_evidence: 是否包含证据
            language: 输出语言
            
        Returns:
            自然语言格式的画像描述
        """
        lines: list[str] = []
        
        if language == "zh":
            lines.append("用户画像摘要：")
            lines.extend(self._format_explicit_zh(profile, include_confidence))
            lines.extend(self._format_behavioral_zh(profile, include_confidence))
            lines.extend(self._format_session_zh(profile))
            if include_evidence:
                lines.extend(self._format_evidence_zh(profile))
        else:
            lines.append("User Profile Summary:")
            lines.extend(self._format_explicit_en(profile, include_confidence))
            lines.extend(self._format_behavioral_en(profile, include_confidence))
            lines.extend(self._format_session_en(profile))
            if include_evidence:
                lines.extend(self._format_evidence_en(profile))
        
        result = "\n".join(lines)
        
        # 应用 token 限制
        if max_tokens:
            result = self._truncate_to_token_limit(result, max_tokens, language)
        
        return result
    
    def _format_explicit_zh(
        self,
        profile: UserProfile,
        include_confidence: bool,
    ) -> list[str]:
        """格式化显式标签（中文）。"""
        lines: list[str] = []
        explicit = profile.explicit
        
        if explicit.role:
            lines.append(f"- 角色人设：{', '.join(explicit.role)}")
        
        if explicit.style:
            lines.append(f"- 回复风格：{', '.join(explicit.style)}")
        
        if explicit.forbidden:
            lines.append(f"- 禁止事项：{', '.join(explicit.forbidden)}")
        
        if explicit.reference:
            lines.append(f"- 参考风格：{', '.join(explicit.reference)}")
        
        if explicit.intimacy != 50.0:  # 非默认值才显示
            intimacy_value = int(round(explicit.intimacy))
            intimacy_label = self._intimacy_label_zh(intimacy_value)
            lines.append(f"- 亲密度：{intimacy_label}({intimacy_value})/100")

        if explicit.age is not None:
            age_label = get_age_segment_label(explicit.age) or str(explicit.age)
            lines.append(f"- 年龄段：{age_label}")

        if explicit.gender is not None:
            lines.append(f"- 性别：{explicit.gender}")
        
        if explicit.custom_tags:
            for key, value in explicit.custom_tags.items():
                lines.append(f"- {key}：{value}")
        
        return lines

    def _intimacy_label_zh(self, value: int) -> str:
        return intimacy_label_zh(value)
    
    def _format_explicit_en(
        self,
        profile: UserProfile,
        include_confidence: bool,
    ) -> list[str]:
        """格式化显式标签（英文）。"""
        lines: list[str] = []
        explicit = profile.explicit
        
        if explicit.role:
            lines.append(f"- Role: {', '.join(explicit.role)}")
        
        if explicit.style:
            lines.append(f"- Response Style: {', '.join(explicit.style)}")
        
        if explicit.forbidden:
            lines.append(f"- Forbidden: {', '.join(explicit.forbidden)}")
        
        if explicit.reference:
            lines.append(f"- Reference Style: {', '.join(explicit.reference)}")
        
        if explicit.intimacy != 50.0:
            intimacy_value = int(round(explicit.intimacy))
            intimacy_label = self._intimacy_label_en(intimacy_value)
            lines.append(f"- Intimacy: {intimacy_label}({intimacy_value})/100")

        if explicit.age is not None:
            age_label = get_age_segment_label(explicit.age) or str(explicit.age)
            lines.append(f"- Age Segment: {age_label}")

        if explicit.gender is not None:
            lines.append(f"- Gender: {explicit.gender}")
        
        if explicit.custom_tags:
            for key, value in explicit.custom_tags.items():
                lines.append(f"- {key}: {value}")
        
        return lines

    def _intimacy_label_en(self, value: int) -> str:
        return intimacy_label_en(value)
    
    def _format_behavioral_zh(
        self,
        profile: UserProfile,
        include_confidence: bool,
    ) -> list[str]:
        """格式化行为偏好（中文）。"""
        lines: list[str] = []
        behavioral = profile.behavioral
        prefs = behavioral.get_all_preferences()
        
        # 偏好名称映射
        pref_names = {
            "depth_preference": "深度偏好",
            "example_need": "示例需求",
            "structure_need": "结构化需求",
            "long_response_preference": "长回复偏好",
            "allusion_preference": "典故偏好",
            "technical_level": "技术水平",
        }
        
        pref_items: list[str] = []
        for key, pref in prefs.items():
            name = pref_names.get(key, key)
            value_desc = self._describe_preference_value(pref.value)
            if include_confidence:
                conf = 1.0 - (pref.upper_bound - pref.lower_bound)
                pref_items.append(f"{name}={value_desc}(置信度:{conf:.0%})")
            else:
                pref_items.append(f"{name}={value_desc}")
        
        if pref_items:
            lines.append(f"- 行为偏好：{', '.join(pref_items)}")
        
        return lines
    
    def _format_behavioral_en(
        self,
        profile: UserProfile,
        include_confidence: bool,
    ) -> list[str]:
        """格式化行为偏好（英文）。"""
        lines: list[str] = []
        behavioral = profile.behavioral
        prefs = behavioral.get_all_preferences()
        
        pref_items: list[str] = []
        for key, pref in prefs.items():
            value_desc = self._describe_preference_value_en(pref.value)
            if include_confidence:
                conf = 1.0 - (pref.upper_bound - pref.lower_bound)
                pref_items.append(f"{key}={value_desc}(conf:{conf:.0%})")
            else:
                pref_items.append(f"{key}={value_desc}")
        
        if pref_items:
            lines.append(f"- Behavioral Preferences: {', '.join(pref_items)}")
        
        return lines
    
    def _describe_preference_value(self, value: float) -> str:
        """描述偏好值（中文）。"""
        if value < 0.3:
            return "低"
        elif value < 0.7:
            return "中"
        else:
            return "高"
    
    def _describe_preference_value_en(self, value: float) -> str:
        """描述偏好值（英文）。"""
        if value < 0.3:
            return "low"
        elif value < 0.7:
            return "medium"
        else:
            return "high"
    
    def _format_session_zh(self, profile: UserProfile) -> list[str]:
        """格式化会话状态（中文）。"""
        lines: list[str] = []
        session = profile.session_state
        
        if session and not session.is_expired():
            if session.current_goal:
                lines.append(f"- 当前目标：{session.current_goal}")
            
            mode_names = {
                "normal": "普通对话",
                "expert": "专家协作",
                "casual": "休闲聊天",
                "task": "任务导向",
            }
            mode_name = mode_names.get(session.interaction_mode.value, session.interaction_mode.value)
            lines.append(f"- 交互模式：{mode_name}")
            
            if session.urgency.value != "low":
                urgency_names = {"medium": "中等", "high": "紧急"}
                lines.append(f"- 紧急程度：{urgency_names.get(session.urgency.value, session.urgency.value)}")
            
            if session.active_topics:
                lines.append(f"- 活跃话题：{', '.join(session.active_topics)}")
        
        return lines
    
    def _format_session_en(self, profile: UserProfile) -> list[str]:
        """格式化会话状态（英文）。"""
        lines: list[str] = []
        session = profile.session_state
        
        if session and not session.is_expired():
            if session.current_goal:
                lines.append(f"- Current Goal: {session.current_goal}")
            
            lines.append(f"- Interaction Mode: {session.interaction_mode.value}")
            
            if session.urgency.value != "low":
                lines.append(f"- Urgency: {session.urgency.value}")
            
            if session.active_topics:
                lines.append(f"- Active Topics: {', '.join(session.active_topics)}")
        
        return lines
    
    def _format_evidence_zh(self, profile: UserProfile) -> list[str]:
        """格式化证据信息（中文）。"""
        lines: list[str] = []
        elements = profile.get_all_elements()
        
        evidence_items: list[str] = []
        for elem in elements.values():
            if elem.evidence:
                evidence_items.append(f"{elem.key}: {elem.evidence[-1]}")
        
        if evidence_items:
            lines.append(f"- 推断依据：{'; '.join(evidence_items[:3])}")  # 最多3条
        
        return lines
    
    def _format_evidence_en(self, profile: UserProfile) -> list[str]:
        """格式化证据信息（英文）。"""
        lines: list[str] = []
        elements = profile.get_all_elements()
        
        evidence_items: list[str] = []
        for elem in elements.values():
            if elem.evidence:
                evidence_items.append(f"{elem.key}: {elem.evidence[-1]}")
        
        if evidence_items:
            lines.append(f"- Evidence: {'; '.join(evidence_items[:3])}")
        
        return lines
    
    def to_tool_schema(
        self,
        profile: UserProfile,
        include_confidence: bool = False,
    ) -> dict:
        """转换为 Tool/Function 调用格式。
        
        Requirement 4.2: 提供结构化 JSON 用于查询
        
        Args:
            profile: 用户画像
            include_confidence: 是否包含置信度
            
        Returns:
            结构化 JSON 字典
        """
        # 构建偏好字典
        preferences: dict[str, Any] = {}
        
        # 显式偏好
        if profile.explicit.style:
            preferences["response_style"] = profile.explicit.style
        if profile.explicit.role:
            preferences["role"] = profile.explicit.role
        if profile.explicit.forbidden:
            preferences["forbidden"] = profile.explicit.forbidden
        
        # 行为偏好
        behavioral_prefs = profile.behavioral.get_all_preferences()
        for key, pref in behavioral_prefs.items():
            if include_confidence:
                preferences[key] = {
                    "value": pref.value,
                    "confidence": 1.0 - (pref.upper_bound - pref.lower_bound),
                }
            else:
                preferences[key] = pref.value
        
        # 构建上下文
        context: dict[str, Any] = {}
        if profile.session_state and not profile.session_state.is_expired():
            session = profile.session_state
            if session.current_goal:
                context["current_goal"] = session.current_goal
            context["interaction_mode"] = session.interaction_mode.value
            context["urgency"] = session.urgency.value
            if session.active_topics:
                context["active_topics"] = session.active_topics
        
        # 构建查询函数列表
        query_functions = [
            "get_preference",
            "check_forbidden",
            "get_role",
            "get_context",
        ]
        
        result = {
            "user_id": profile.user_id,
            "preferences": preferences,
            "query_functions": query_functions,
        }
        
        if context:
            result["context"] = context
        
        return result
    
    def to_memory_format(
        self,
        profile: UserProfile,
        max_tokens: Optional[int] = None,
        language: str = "zh",
    ) -> dict:
        """转换为 Memory/RAG 友好格式。
        
        Requirement 4.3: 返回向量可嵌入的表示
        
        Args:
            profile: 用户画像
            max_tokens: 最大 token 数限制
            language: 输出语言
            
        Returns:
            Memory 格式字典，包含 id, text, metadata
        """
        # 生成文本描述
        text_parts: list[str] = []
        
        if language == "zh":
            text_parts.append(f"用户 {profile.user_id} 的画像。")
            
            if profile.explicit.role:
                text_parts.append(f"角色：{', '.join(profile.explicit.role)}。")
            
            if profile.explicit.style:
                text_parts.append(f"风格偏好：{', '.join(profile.explicit.style)}。")
            
            if profile.explicit.forbidden:
                text_parts.append(f"禁止：{', '.join(profile.explicit.forbidden)}。")
            
            # 行为偏好摘要
            prefs = profile.behavioral.get_all_preferences()
            high_prefs = [k for k, v in prefs.items() if v.value >= 0.7]
            low_prefs = [k for k, v in prefs.items() if v.value <= 0.3]
            
            if high_prefs:
                text_parts.append(f"高偏好：{', '.join(high_prefs)}。")
            if low_prefs:
                text_parts.append(f"低偏好：{', '.join(low_prefs)}。")
            
            if profile.session_state and not profile.session_state.is_expired():
                session = profile.session_state
                if session.current_goal:
                    text_parts.append(f"当前目标：{session.current_goal}。")
        else:
            text_parts.append(f"Profile for user {profile.user_id}.")
            
            if profile.explicit.role:
                text_parts.append(f"Role: {', '.join(profile.explicit.role)}.")
            
            if profile.explicit.style:
                text_parts.append(f"Style preferences: {', '.join(profile.explicit.style)}.")
            
            if profile.explicit.forbidden:
                text_parts.append(f"Forbidden: {', '.join(profile.explicit.forbidden)}.")
            
            prefs = profile.behavioral.get_all_preferences()
            high_prefs = [k for k, v in prefs.items() if v.value >= 0.7]
            low_prefs = [k for k, v in prefs.items() if v.value <= 0.3]
            
            if high_prefs:
                text_parts.append(f"High preferences: {', '.join(high_prefs)}.")
            if low_prefs:
                text_parts.append(f"Low preferences: {', '.join(low_prefs)}.")
            
            if profile.session_state and not profile.session_state.is_expired():
                session = profile.session_state
                if session.current_goal:
                    text_parts.append(f"Current goal: {session.current_goal}.")
        
        text = " ".join(text_parts)
        
        # 应用 token 限制
        if max_tokens:
            text = self._truncate_to_token_limit(text, max_tokens, language)
        
        return {
            "id": f"profile_{profile.user_id}",
            "text": text,
            "metadata": {
                "user_id": profile.user_id,
                "profile_version": profile.version,
                "last_updated": profile.updated_at.isoformat(),
                "last_update_source": profile.last_update_source,
                "last_update_trigger_conversation_id": profile.last_update_trigger_conversation_id,
            },
        }
    
    def _truncate_to_token_limit(
        self,
        text: str,
        max_tokens: int,
        language: str = "zh",
    ) -> str:
        """截断文本以符合 token 限制。
        
        Requirement 4.5: 基于可配置阈值限制输出 token 数
        
        Args:
            text: 原始文本
            max_tokens: 最大 token 数
            language: 语言（影响 token 估算）
            
        Returns:
            截断后的文本
        """
        if max_tokens <= 0:
            return text
        
        # 估算字符数限制
        chars_per_token = (
            self.CHARS_PER_TOKEN_ZH if language == "zh" else self.CHARS_PER_TOKEN_EN
        )
        max_chars = int(max_tokens * chars_per_token)
        
        if len(text) <= max_chars:
            return text
        
        # 截断并添加省略标记
        truncated = text[:max_chars - 3]
        
        # 尝试在句子边界截断
        for sep in ["。", ".", "\n", "，", ","]:
            last_sep = truncated.rfind(sep)
            if last_sep > max_chars * 0.5:  # 至少保留一半内容
                truncated = truncated[:last_sep + 1]
                break
        
        return truncated + "..."
    
    def estimate_tokens(self, text: str, language: str = "zh") -> int:
        """估算文本的 token 数。
        
        Args:
            text: 文本
            language: 语言
            
        Returns:
            估算的 token 数
        """
        chars_per_token = (
            self.CHARS_PER_TOKEN_ZH if language == "zh" else self.CHARS_PER_TOKEN_EN
        )
        return int(len(text) / chars_per_token)
    
    def serialize_merged_view(
        self,
        view: MergedProfileView,
        config: SerializationConfig,
    ) -> str | dict:
        """序列化合并后的画像视图。
        
        Args:
            view: 合并后的画像视图
            config: 序列化配置
            
        Returns:
            序列化结果
        """
        # 从 MergedProfileView 构建临时 UserProfile 用于序列化
        # 这里简化处理，直接使用 view 的数据
        if config.format == OutputFormat.PROMPT:
            return self._merged_view_to_prompt(view, config)
        elif config.format == OutputFormat.TOOL:
            return self._merged_view_to_tool(view, config)
        elif config.format == OutputFormat.MEMORY:
            return self._merged_view_to_memory(view, config)
        else:
            raise ValueError(f"Unsupported format: {config.format}")
    
    def _merged_view_to_prompt(
        self,
        view: MergedProfileView,
        config: SerializationConfig,
    ) -> str:
        """将合并视图转换为 Prompt 格式。"""
        lines: list[str] = []
        language = config.language
        
        if language == "zh":
            lines.append("用户画像摘要：")
        else:
            lines.append("User Profile Summary:")
        
        # 按层级分组元素
        explicit_elements = view.get_elements_by_layer(ProfileLayer.EXPLICIT)
        implicit_elements = view.get_elements_by_layer(ProfileLayer.IMPLICIT)
        contextual_elements = view.get_elements_by_layer(ProfileLayer.CONTEXTUAL)
        
        # 格式化显式层
        for elem in explicit_elements:
            if language == "zh":
                lines.append(f"- {elem.key}：{elem.value}")
            else:
                lines.append(f"- {elem.key}: {elem.value}")
        
        # 格式化隐式层
        for elem in implicit_elements:
            value_desc = self._describe_preference_value(elem.value) if isinstance(elem.value, (int, float)) else str(elem.value)
            if config.include_confidence:
                if language == "zh":
                    lines.append(f"- {elem.key}：{value_desc}（置信度：{elem.confidence:.0%}）")
                else:
                    lines.append(f"- {elem.key}: {value_desc} (confidence: {elem.confidence:.0%})")
            else:
                if language == "zh":
                    lines.append(f"- {elem.key}：{value_desc}")
                else:
                    lines.append(f"- {elem.key}: {value_desc}")
        
        # 格式化上下文层
        if contextual_elements:
            if language == "zh":
                lines.append("当前上下文：")
            else:
                lines.append("Current Context:")
            for elem in contextual_elements:
                if language == "zh":
                    lines.append(f"  - {elem.key}：{elem.value}")
                else:
                    lines.append(f"  - {elem.key}: {elem.value}")
        
        result = "\n".join(lines)
        
        if config.max_tokens:
            result = self._truncate_to_token_limit(result, config.max_tokens, language)
        
        return result
    
    def _merged_view_to_tool(
        self,
        view: MergedProfileView,
        config: SerializationConfig,
    ) -> dict:
        """将合并视图转换为 Tool 格式。"""
        preferences: dict[str, Any] = {}
        context: dict[str, Any] = {}
        
        for elem in view.elements.values():
            if elem.layer == ProfileLayer.CONTEXTUAL:
                context[elem.key] = elem.value
            else:
                if config.include_confidence:
                    preferences[elem.key] = {
                        "value": elem.value,
                        "confidence": elem.confidence,
                        "layer": elem.layer.value,
                    }
                else:
                    preferences[elem.key] = elem.value
        
        result = {
            "user_id": view.user_id,
            "preferences": preferences,
            "query_functions": ["get_preference", "check_forbidden", "get_role", "get_context"],
        }
        
        if context:
            result["context"] = context
        
        return result
    
    def _merged_view_to_memory(
        self,
        view: MergedProfileView,
        config: SerializationConfig,
    ) -> dict:
        """将合并视图转换为 Memory 格式。"""
        text_parts: list[str] = []
        language = config.language
        
        if language == "zh":
            text_parts.append(f"用户 {view.user_id} 的画像。")
        else:
            text_parts.append(f"Profile for user {view.user_id}.")
        
        for elem in view.elements.values():
            if language == "zh":
                text_parts.append(f"{elem.key}：{elem.value}。")
            else:
                text_parts.append(f"{elem.key}: {elem.value}.")
        
        text = " ".join(text_parts)
        
        if config.max_tokens:
            text = self._truncate_to_token_limit(text, config.max_tokens, language)
        
        return {
            "id": f"profile_{view.user_id}",
            "text": text,
            "metadata": {
                "user_id": view.user_id,
                "has_contextual_overlay": view.has_contextual_overlay(),
                "created_at": view.created_at.isoformat(),
            },
        }
