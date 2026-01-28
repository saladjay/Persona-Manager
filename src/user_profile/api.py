"""API Layer for User Profile Service.

提供统一的 API 入口，包括：
- Profile API: 画像管理接口
- Tag API: 显式标签管理接口
- Context API: 上下文分析接口

支持错误处理和响应格式化。

Requirements: 全部
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Callable, Optional, Union

from .context_analyzer import (
    ContextAnalyzer,
    ContextualOverlay,
    ConversationContext,
    ConversationMessage,
    PersistentInsight,
)
from .config import get_explicit_tag_detail, get_explicit_tag_details
from .explanation import Explanation, ExplanationGenerator
from .manager import ProfileManager
from .models import (
    BehaviorSignals,
    ProfileElement,
    ProfileLayer,
    SessionState,
    UserProfile,
)
from .preference_learner import BehaviorData, LearnedPreference, UserInputPreference
from .profile_merger import MergedProfileView
from .serializer import OutputFormat, SerializationConfig
from .store import (
    ConcurrencyConflictError,
    ProfileNotFoundError,
    ProfileStore,
    ProfileStoreError,
    StorageConnectionError,
    ValidationError,
)
from .tag_manager import ExplicitTag
from .updater import UpdateEvent


# ============== Error Types ==============

class APIErrorCode(str, Enum):
    """API 错误码枚举。"""
    # 通用错误
    INTERNAL_ERROR = "INTERNAL_ERROR"
    VALIDATION_ERROR = "VALIDATION_ERROR"
    
    # 画像相关错误
    PROFILE_NOT_FOUND = "PROFILE_NOT_FOUND"
    PROFILE_ALREADY_EXISTS = "PROFILE_ALREADY_EXISTS"
    PROFILE_VERSION_CONFLICT = "PROFILE_VERSION_CONFLICT"
    
    # 标签相关错误
    TAG_NOT_FOUND = "TAG_NOT_FOUND"
    TAG_ALREADY_EXISTS = "TAG_ALREADY_EXISTS"
    INVALID_TAG_CATEGORY = "INVALID_TAG_CATEGORY"
    
    # 上下文相关错误
    CONTEXT_NOT_FOUND = "CONTEXT_NOT_FOUND"
    CONTEXT_EXPIRED = "CONTEXT_EXPIRED"
    
    # 存储相关错误
    STORAGE_ERROR = "STORAGE_ERROR"
    STORAGE_CONNECTION_ERROR = "STORAGE_CONNECTION_ERROR"
    
    # 序列化相关错误
    SERIALIZATION_ERROR = "SERIALIZATION_ERROR"
    INVALID_FORMAT = "INVALID_FORMAT"


@dataclass
class ErrorResponse:
    """API 错误响应。
    
    统一的错误响应格式，包含错误码、消息、详情和请求ID。
    """
    error_code: APIErrorCode
    message: str
    details: Optional[dict[str, Any]] = None
    timestamp: datetime = field(default_factory=datetime.now)
    request_id: Optional[str] = None
    
    def to_dict(self) -> dict[str, Any]:
        """转换为字典格式。"""
        result = {
            "error_code": self.error_code.value,
            "message": self.message,
            "timestamp": self.timestamp.isoformat(),
        }
        if self.details:
            result["details"] = self.details
        if self.request_id:
            result["request_id"] = self.request_id
        return result


class APIError(Exception):
    """API 异常基类。"""
    
    def __init__(
        self,
        error_code: APIErrorCode,
        message: str,
        details: Optional[dict[str, Any]] = None,
    ) -> None:
        super().__init__(message)
        self.error_code = error_code
        self.message = message
        self.details = details
    
    def to_response(self, request_id: Optional[str] = None) -> ErrorResponse:
        """转换为错误响应。"""
        return ErrorResponse(
            error_code=self.error_code,
            message=self.message,
            details=self.details,
            request_id=request_id,
        )


# ============== Response Types ==============

@dataclass
class APIResponse:
    """API 成功响应。
    
    统一的成功响应格式。
    """
    success: bool = True
    data: Optional[Any] = None
    message: Optional[str] = None
    timestamp: datetime = field(default_factory=datetime.now)
    request_id: Optional[str] = None
    
    def to_dict(self) -> dict[str, Any]:
        """转换为字典格式。"""
        result = {
            "success": self.success,
            "timestamp": self.timestamp.isoformat(),
        }
        if self.data is not None:
            result["data"] = self.data
        if self.message:
            result["message"] = self.message
        if self.request_id:
            result["request_id"] = self.request_id
        return result


def _serialize_profile(profile: UserProfile) -> dict[str, Any]:
    """序列化 UserProfile 为字典。"""
    return {
        "user_id": profile.user_id,
        "version": profile.version,
        "explicit": {
            "role": profile.explicit.role,
            "style": profile.explicit.style,
            "forbidden": profile.explicit.forbidden,
            "reference": profile.explicit.reference,
            "intimacy": profile.explicit.intimacy,
            "age": profile.explicit.age,
            "gender": profile.explicit.gender,
            "custom_tags": profile.explicit.custom_tags,
        },
        "behavioral": profile.behavioral.to_dict(),
        "has_session": profile.session_state is not None,
        "created_at": profile.created_at.isoformat(),
        "updated_at": profile.updated_at.isoformat(),
    }


def _serialize_tag(tag: ExplicitTag) -> dict[str, Any]:
    """序列化 ExplicitTag 为字典。"""
    return {
        "category": tag.category,
        "name": tag.name,
        "value": tag.value,
        "metadata": tag.metadata,
        "full_key": tag.full_key,
        "created_at": tag.created_at.isoformat(),
        "updated_at": tag.updated_at.isoformat(),
    }


def _serialize_overlay(overlay: ContextualOverlay) -> dict[str, Any]:
    """序列化 ContextualOverlay 为字典。"""
    return {
        "relevant_dimensions": overlay.relevant_dimensions,
        "adjusted_weights": overlay.adjusted_weights,
        "temporary_attributes": overlay.temporary_attributes,
        "inferred_intent": overlay.inferred_intent,
        "inferred_topics": overlay.inferred_topics,
        "expires_at": overlay.expires_at.isoformat() if overlay.expires_at else None,
        "is_expired": overlay.is_expired(),
        "created_at": overlay.created_at.isoformat(),
    }


def _serialize_explanation(explanation: Explanation) -> dict[str, Any]:
    """序列化 Explanation 为字典。"""
    return {
        "element_key": explanation.element_key,
        "source_type": explanation.source_type.value,
        "source_description": explanation.source_description,
        "evidence_summary": explanation.evidence_summary,
        "confidence_explanation": explanation.confidence_explanation,
        "human_readable": explanation.human_readable,
    }


# ============== Profile API ==============

class ProfileAPI:
    """画像管理 API。
    
    提供用户画像的完整管理能力：
    - 画像 CRUD 操作
    - 画像序列化输出
    - 画像合并视图
    - 可解释性查询
    - 版本历史管理
    
    Requirements: 1.1-1.5, 2.1-2.5, 3.3, 4.1-4.5, 5.1-5.3, 6.1-6.4, 7.1-7.4
    """
    
    def __init__(
        self,
        manager: Optional[ProfileManager] = None,
        store: Optional[ProfileStore] = None,
    ) -> None:
        """初始化 Profile API。
        
        Args:
            manager: ProfileManager 实例，如果为 None 则创建新实例
            store: ProfileStore 实例，传递给 manager
        """
        self._manager = manager or ProfileManager(store=store)
    
    @property
    def manager(self) -> ProfileManager:
        """获取底层 ProfileManager。"""
        return self._manager
    
    # ==================== 画像 CRUD ====================
    
    def get_profile(self, user_id: str) -> APIResponse:
        """获取用户画像。
        
        Args:
            user_id: 用户ID
            
        Returns:
            APIResponse: 包含画像数据或错误信息
        """
        try:
            profile = self._manager.get_profile(user_id)
            if profile is None:
                raise APIError(
                    APIErrorCode.PROFILE_NOT_FOUND,
                    f"Profile not found for user: {user_id}",
                    {"user_id": user_id},
                )
            return APIResponse(
                data=_serialize_profile(profile),
                message="Profile retrieved successfully",
            )
        except APIError:
            raise
        except Exception as e:
            raise APIError(
                APIErrorCode.INTERNAL_ERROR,
                f"Failed to get profile: {str(e)}",
            )
    
    def create_profile(self, user_id: str) -> APIResponse:
        """创建用户画像。
        
        Args:
            user_id: 用户ID
            
        Returns:
            APIResponse: 包含新创建的画像数据
        """
        try:
            if not user_id or not user_id.strip():
                raise APIError(
                    APIErrorCode.VALIDATION_ERROR,
                    "user_id cannot be empty",
                )
            
            existing = self._manager.get_profile(user_id)
            if existing is not None:
                raise APIError(
                    APIErrorCode.PROFILE_ALREADY_EXISTS,
                    f"Profile already exists for user: {user_id}",
                    {"user_id": user_id},
                )
            
            profile = self._manager.get_or_create_profile(user_id)
            return APIResponse(
                data=_serialize_profile(profile),
                message="Profile created successfully",
            )
        except APIError:
            raise
        except Exception as e:
            raise APIError(
                APIErrorCode.INTERNAL_ERROR,
                f"Failed to create profile: {str(e)}",
            )
    
    def get_or_create_profile(self, user_id: str) -> APIResponse:
        """获取或创建用户画像。
        
        Args:
            user_id: 用户ID
            
        Returns:
            APIResponse: 包含画像数据
        """
        try:
            if not user_id or not user_id.strip():
                raise APIError(
                    APIErrorCode.VALIDATION_ERROR,
                    "user_id cannot be empty",
                )
            
            profile = self._manager.get_or_create_profile(user_id)
            return APIResponse(
                data=_serialize_profile(profile),
                message="Profile retrieved or created successfully",
            )
        except APIError:
            raise
        except Exception as e:
            raise APIError(
                APIErrorCode.INTERNAL_ERROR,
                f"Failed to get or create profile: {str(e)}",
            )
    
    def delete_profile(self, user_id: str) -> APIResponse:
        """删除用户画像。
        
        Args:
            user_id: 用户ID
            
        Returns:
            APIResponse: 删除结果
        """
        try:
            deleted = self._manager.delete_profile(user_id)
            if not deleted:
                raise APIError(
                    APIErrorCode.PROFILE_NOT_FOUND,
                    f"Profile not found for user: {user_id}",
                    {"user_id": user_id},
                )
            return APIResponse(
                data={"deleted": True, "user_id": user_id},
                message="Profile deleted successfully",
            )
        except APIError:
            raise
        except Exception as e:
            raise APIError(
                APIErrorCode.INTERNAL_ERROR,
                f"Failed to delete profile: {str(e)}",
            )
    
    def profile_exists(self, user_id: str) -> APIResponse:
        """检查画像是否存在。
        
        Args:
            user_id: 用户ID
            
        Returns:
            APIResponse: 包含存在状态
        """
        try:
            exists = self._manager.profile_exists(user_id)
            return APIResponse(
                data={"exists": exists, "user_id": user_id},
            )
        except Exception as e:
            raise APIError(
                APIErrorCode.INTERNAL_ERROR,
                f"Failed to check profile existence: {str(e)}",
            )

    
    # ==================== 画像序列化 ====================
    
    def serialize_to_prompt(
        self,
        user_id: str,
        max_tokens: int = 500,
        language: str = "zh",
    ) -> APIResponse:
        """序列化画像为 Prompt 格式。
        
        Requirement 4.1: Prompt 友好的文本表示
        
        Args:
            user_id: 用户ID
            max_tokens: 最大 token 数
            language: 输出语言 (zh/en)
            
        Returns:
            APIResponse: 包含 Prompt 格式字符串
        """
        try:
            result = self._manager.serialize_to_prompt(user_id, max_tokens, language)
            if result is None:
                raise APIError(
                    APIErrorCode.PROFILE_NOT_FOUND,
                    f"Profile not found for user: {user_id}",
                )
            return APIResponse(
                data={"prompt": result, "format": "prompt"},
                message="Profile serialized to prompt format",
            )
        except APIError:
            raise
        except Exception as e:
            raise APIError(
                APIErrorCode.SERIALIZATION_ERROR,
                f"Failed to serialize profile: {str(e)}",
            )
    
    def serialize_to_tool(
        self,
        user_id: str,
        include_confidence: bool = False,
    ) -> APIResponse:
        """序列化画像为 Tool 格式。
        
        Requirement 4.2: 结构化 JSON 用于 Function Calling
        
        Args:
            user_id: 用户ID
            include_confidence: 是否包含置信度
            
        Returns:
            APIResponse: 包含 Tool 格式字典
        """
        try:
            result = self._manager.serialize_to_tool(user_id, include_confidence)
            if result is None:
                raise APIError(
                    APIErrorCode.PROFILE_NOT_FOUND,
                    f"Profile not found for user: {user_id}",
                )
            return APIResponse(
                data={"tool_schema": result, "format": "tool"},
                message="Profile serialized to tool format",
            )
        except APIError:
            raise
        except Exception as e:
            raise APIError(
                APIErrorCode.SERIALIZATION_ERROR,
                f"Failed to serialize profile: {str(e)}",
            )
    
    def serialize_to_memory(
        self,
        user_id: str,
        max_tokens: Optional[int] = None,
        language: str = "zh",
    ) -> APIResponse:
        """序列化画像为 Memory 格式。
        
        Requirement 4.3: 向量可嵌入的表示
        
        Args:
            user_id: 用户ID
            max_tokens: 最大 token 数
            language: 输出语言
            
        Returns:
            APIResponse: 包含 Memory 格式字典
        """
        try:
            result = self._manager.serialize_to_memory(user_id, max_tokens, language)
            if result is None:
                raise APIError(
                    APIErrorCode.PROFILE_NOT_FOUND,
                    f"Profile not found for user: {user_id}",
                )
            return APIResponse(
                data={"memory": result, "format": "memory"},
                message="Profile serialized to memory format",
            )
        except APIError:
            raise
        except Exception as e:
            raise APIError(
                APIErrorCode.SERIALIZATION_ERROR,
                f"Failed to serialize profile: {str(e)}",
            )
    
    def serialize(
        self,
        user_id: str,
        format: str = "prompt",
        max_tokens: Optional[int] = None,
        include_confidence: bool = False,
        include_evidence: bool = False,
        language: str = "zh",
    ) -> APIResponse:
        """通用序列化接口。
        
        Requirement 4.4: 可配置的序列化格式
        
        Args:
            user_id: 用户ID
            format: 输出格式 (prompt/tool/memory)
            max_tokens: 最大 token 数
            include_confidence: 是否包含置信度
            include_evidence: 是否包含证据
            language: 输出语言
            
        Returns:
            APIResponse: 包含序列化结果
        """
        try:
            # 验证格式
            try:
                output_format = OutputFormat(format)
            except ValueError:
                raise APIError(
                    APIErrorCode.INVALID_FORMAT,
                    f"Invalid format: {format}. Must be one of: prompt, tool, memory",
                )
            
            config = SerializationConfig(
                format=output_format,
                max_tokens=max_tokens,
                include_confidence=include_confidence,
                include_evidence=include_evidence,
                language=language,
            )
            
            result = self._manager.serialize(user_id, config)
            if result is None:
                raise APIError(
                    APIErrorCode.PROFILE_NOT_FOUND,
                    f"Profile not found for user: {user_id}",
                )
            
            return APIResponse(
                data={"result": result, "format": format},
                message=f"Profile serialized to {format} format",
            )
        except APIError:
            raise
        except Exception as e:
            raise APIError(
                APIErrorCode.SERIALIZATION_ERROR,
                f"Failed to serialize profile: {str(e)}",
            )

    
    # ==================== 画像合并与视图 ====================
    
    def get_merged_view(
        self,
        user_id: str,
        context: Optional[dict[str, Any]] = None,
    ) -> APIResponse:
        """获取合并后的画像视图。
        
        Requirement 3.3: 持久基础画像和瞬时上下文覆盖层
        
        Args:
            user_id: 用户ID
            context: 可选的上下文字典
            
        Returns:
            APIResponse: 包含合并后的画像视图
        """
        try:
            # 构建 SessionState（如果提供了上下文）
            session_state = None
            if context:
                session_state = SessionState(
                    conversation_id=context.get("conversation_id"),
                    current_goal=context.get("current_goal", ""),
                    active_topics=context.get("active_topics", []),
                    temporary_attributes=context.get("temporary_attributes", {}),
                )
            
            view = self._manager.get_merged_view(user_id, session_state)
            if view is None:
                raise APIError(
                    APIErrorCode.PROFILE_NOT_FOUND,
                    f"Profile not found for user: {user_id}",
                )
            
            # 序列化 MergedProfileView
            view_data = {
                "user_id": view.user_id,
                "elements": {
                    k: {
                        "key": v.key,
                        "value": v.value,
                        "layer": v.layer.value,
                        "confidence": v.confidence,
                    }
                    for k, v in view.elements.items()
                },
                "has_contextual_overlay": view.has_contextual_overlay(),
                "created_at": view.created_at.isoformat(),
            }
            
            return APIResponse(
                data=view_data,
                message="Merged profile view retrieved",
            )
        except APIError:
            raise
        except Exception as e:
            raise APIError(
                APIErrorCode.INTERNAL_ERROR,
                f"Failed to get merged view: {str(e)}",
            )
    
    def get_profile_summary(self, user_id: str) -> APIResponse:
        """获取画像摘要。
        
        Args:
            user_id: 用户ID
            
        Returns:
            APIResponse: 包含画像摘要
        """
        try:
            summary = self._manager.get_profile_summary(user_id)
            if summary is None:
                raise APIError(
                    APIErrorCode.PROFILE_NOT_FOUND,
                    f"Profile not found for user: {user_id}",
                )
            return APIResponse(
                data=summary,
                message="Profile summary retrieved",
            )
        except APIError:
            raise
        except Exception as e:
            raise APIError(
                APIErrorCode.INTERNAL_ERROR,
                f"Failed to get profile summary: {str(e)}",
            )
    
    # ==================== 可解释性 ====================
    
    def explain_element(
        self,
        user_id: str,
        element_key: str,
    ) -> APIResponse:
        """解释单个画像元素。
        
        Requirement 7.4: 人类可读的解释
        
        Args:
            user_id: 用户ID
            element_key: 元素键
            
        Returns:
            APIResponse: 包含解释信息
        """
        try:
            explanation = self._manager.explain_element(user_id, element_key)
            if explanation is None:
                raise APIError(
                    APIErrorCode.PROFILE_NOT_FOUND,
                    f"Element not found: {element_key} for user: {user_id}",
                )
            return APIResponse(
                data=_serialize_explanation(explanation),
                message="Element explanation retrieved",
            )
        except APIError:
            raise
        except Exception as e:
            raise APIError(
                APIErrorCode.INTERNAL_ERROR,
                f"Failed to explain element: {str(e)}",
            )
    
    def explain_profile(self, user_id: str) -> APIResponse:
        """解释整个画像。
        
        Requirement 7.4: 人类可读的解释
        
        Args:
            user_id: 用户ID
            
        Returns:
            APIResponse: 包含所有元素的解释
        """
        try:
            explanations = self._manager.explain_profile(user_id)
            if explanations is None:
                raise APIError(
                    APIErrorCode.PROFILE_NOT_FOUND,
                    f"Profile not found for user: {user_id}",
                )
            return APIResponse(
                data={
                    k: _serialize_explanation(v)
                    for k, v in explanations.items()
                },
                message="Profile explanations retrieved",
            )
        except APIError:
            raise
        except Exception as e:
            raise APIError(
                APIErrorCode.INTERNAL_ERROR,
                f"Failed to explain profile: {str(e)}",
            )
    
    def get_provenance(
        self,
        user_id: str,
        element_key: str,
    ) -> APIResponse:
        """获取元素的数据溯源信息。
        
        Requirement 7.2: 数据溯源追踪
        
        Args:
            user_id: 用户ID
            element_key: 元素键
            
        Returns:
            APIResponse: 包含溯源信息
        """
        try:
            provenance = self._manager.get_provenance(user_id, element_key)
            if provenance is None:
                raise APIError(
                    APIErrorCode.PROFILE_NOT_FOUND,
                    f"Element not found: {element_key} for user: {user_id}",
                )
            return APIResponse(
                data=provenance,
                message="Provenance information retrieved",
            )
        except APIError:
            raise
        except Exception as e:
            raise APIError(
                APIErrorCode.INTERNAL_ERROR,
                f"Failed to get provenance: {str(e)}",
            )

    
    # ==================== 版本历史 ====================
    
    def get_version_history(
        self,
        user_id: str,
        limit: int = 10,
    ) -> APIResponse:
        """获取画像版本历史。
        
        Requirement 5.2: 版本历史管理
        
        Args:
            user_id: 用户ID
            limit: 最大返回数量
            
        Returns:
            APIResponse: 包含版本历史列表
        """
        try:
            history = self._manager.get_version_history(user_id, limit)
            return APIResponse(
                data={
                    "user_id": user_id,
                    "history": [_serialize_profile(p) for p in history],
                    "count": len(history),
                },
                message="Version history retrieved",
            )
        except Exception as e:
            raise APIError(
                APIErrorCode.INTERNAL_ERROR,
                f"Failed to get version history: {str(e)}",
            )
    
    # ==================== 查询 ====================
    
    def query_profiles(
        self,
        filters: Optional[dict[str, Any]] = None,
    ) -> APIResponse:
        """查询画像。
        
        Requirement 5.3: 灵活查询
        
        Args:
            filters: 过滤条件
            
        Returns:
            APIResponse: 包含匹配的画像列表
        """
        try:
            profiles = self._manager.query_profiles(filters or {})
            return APIResponse(
                data={
                    "profiles": [_serialize_profile(p) for p in profiles],
                    "count": len(profiles),
                    "filters": filters,
                },
                message="Profiles queried successfully",
            )
        except Exception as e:
            raise APIError(
                APIErrorCode.INTERNAL_ERROR,
                f"Failed to query profiles: {str(e)}",
            )
    
    # ==================== 快捷设置 ====================
    
    def quick_setup_profile(
        self,
        user_id: str,
        role: Optional[list[str]] = None,
        style: Optional[list[str]] = None,
        forbidden: Optional[list[str]] = None,
        age: Optional[int] = None,
        gender: Optional[str] = None,
        intimacy: float = 50.0,
    ) -> APIResponse:
        """快速设置用户画像。
        
        Args:
            user_id: 用户ID
            role: 角色人设标签
            style: 回复风格标签
            forbidden: 禁止事项标签
            age: 年龄（数字）
            gender: 性别（male/female/unknown）
            intimacy: 亲密度
            
        Returns:
            APIResponse: 包含设置后的画像
        """
        try:
            profile = self._manager.quick_setup_profile(
                user_id, role, style, forbidden, age, gender, intimacy
            )
            return APIResponse(
                data=_serialize_profile(profile),
                message="Profile setup completed",
            )
        except Exception as e:
            raise APIError(
                APIErrorCode.INTERNAL_ERROR,
                f"Failed to setup profile: {str(e)}",
            )
    
    # ==================== 更新事件 ====================
    
    def register_update_handler(
        self,
        handler: Callable[[UpdateEvent], None],
    ) -> APIResponse:
        """注册更新事件处理器。
        
        Requirement 6.4: 事件发布机制
        
        Args:
            handler: 事件处理回调
            
        Returns:
            APIResponse: 注册结果
        """
        try:
            self._manager.register_update_handler(handler)
            return APIResponse(
                data={"registered": True},
                message="Update handler registered",
            )
        except Exception as e:
            raise APIError(
                APIErrorCode.INTERNAL_ERROR,
                f"Failed to register handler: {str(e)}",
            )


# ============== Tag API ==============

class TagAPI:
    """显式标签管理 API。
    
    提供显式标签的完整管理能力：
    - 标签 CRUD 操作
    - 层级类别组织
    - 标签查询
    
    Requirements: 1.1, 1.2, 1.3, 1.4, 1.5
    """
    
    def __init__(
        self,
        manager: Optional[ProfileManager] = None,
        store: Optional[ProfileStore] = None,
    ) -> None:
        """初始化 Tag API。
        
        Args:
            manager: ProfileManager 实例
            store: ProfileStore 实例
        """
        self._manager = manager or ProfileManager(store=store)
    
    @property
    def manager(self) -> ProfileManager:
        """获取底层 ProfileManager。"""
        return self._manager
    
    def create_tag(
        self,
        user_id: str,
        category: str,
        name: str,
        value: Any,
        metadata: Optional[dict[str, Any]] = None,
    ) -> APIResponse:
        """创建显式标签。
        
        Requirement 1.1: 存储标签的 category, value, timestamp
        
        Args:
            user_id: 用户ID
            category: 标签类别
            name: 标签名称
            value: 标签值
            metadata: 可选的元数据
            
        Returns:
            APIResponse: 包含创建的标签
        """
        try:
            # 验证输入
            if not user_id or not user_id.strip():
                raise APIError(
                    APIErrorCode.VALIDATION_ERROR,
                    "user_id cannot be empty",
                )
            if not category or not category.strip():
                raise APIError(
                    APIErrorCode.VALIDATION_ERROR,
                    "category cannot be empty",
                )
            if not name or not name.strip():
                raise APIError(
                    APIErrorCode.VALIDATION_ERROR,
                    "name cannot be empty",
                )
            
            tag = self._manager.add_tag(user_id, category, name, value, metadata)
            return APIResponse(
                data=_serialize_tag(tag),
                message="Tag created successfully",
            )
        except APIError:
            raise
        except Exception as e:
            raise APIError(
                APIErrorCode.INTERNAL_ERROR,
                f"Failed to create tag: {str(e)}",
            )
    
    def update_tag(
        self,
        user_id: str,
        category: str,
        name: str,
        value: Any,
        metadata: Optional[dict[str, Any]] = None,
    ) -> APIResponse:
        """更新显式标签。
        
        Requirement 1.2: 更新 value 并记录 modification timestamp
        
        Args:
            user_id: 用户ID
            category: 标签类别
            name: 标签名称
            value: 新的标签值
            metadata: 可选的新元数据
            
        Returns:
            APIResponse: 包含更新后的标签
        """
        try:
            tag = self._manager.update_tag(user_id, category, name, value, metadata)
            if tag is None:
                raise APIError(
                    APIErrorCode.TAG_NOT_FOUND,
                    f"Tag not found: {category}/{name} for user: {user_id}",
                    {"user_id": user_id, "category": category, "name": name},
                )
            return APIResponse(
                data=_serialize_tag(tag),
                message="Tag updated successfully",
            )
        except APIError:
            raise
        except Exception as e:
            raise APIError(
                APIErrorCode.INTERNAL_ERROR,
                f"Failed to update tag: {str(e)}",
            )
    
    def delete_tag(
        self,
        user_id: str,
        category: str,
        name: str,
    ) -> APIResponse:
        """删除显式标签。
        
        Requirement 1.3: 从用户画像中移除标签
        
        Args:
            user_id: 用户ID
            category: 标签类别
            name: 标签名称
            
        Returns:
            APIResponse: 删除结果
        """
        try:
            deleted = self._manager.delete_tag(user_id, category, name)
            if not deleted:
                raise APIError(
                    APIErrorCode.TAG_NOT_FOUND,
                    f"Tag not found: {category}/{name} for user: {user_id}",
                    {"user_id": user_id, "category": category, "name": name},
                )
            return APIResponse(
                data={
                    "deleted": True,
                    "user_id": user_id,
                    "category": category,
                    "name": name,
                },
                message="Tag deleted successfully",
            )
        except APIError:
            raise
        except Exception as e:
            raise APIError(
                APIErrorCode.INTERNAL_ERROR,
                f"Failed to delete tag: {str(e)}",
            )
    
    def get_tag(
        self,
        user_id: str,
        category: str,
        name: str,
    ) -> APIResponse:
        """获取单个标签。
        
        Args:
            user_id: 用户ID
            category: 标签类别
            name: 标签名称
            
        Returns:
            APIResponse: 包含标签数据
        """
        try:
            tag = self._manager.get_tag(user_id, category, name)
            if tag is None:
                raise APIError(
                    APIErrorCode.TAG_NOT_FOUND,
                    f"Tag not found: {category}/{name} for user: {user_id}",
                    {"user_id": user_id, "category": category, "name": name},
                )
            return APIResponse(
                data=_serialize_tag(tag),
                message="Tag retrieved successfully",
            )
        except APIError:
            raise
        except Exception as e:
            raise APIError(
                APIErrorCode.INTERNAL_ERROR,
                f"Failed to get tag: {str(e)}",
            )
    
    def list_tags(
        self,
        user_id: str,
        category: Optional[str] = None,
    ) -> APIResponse:
        """列出用户标签。
        
        Requirement 1.4: 返回所有标签及其元数据
        
        Args:
            user_id: 用户ID
            category: 可选的类别过滤
            
        Returns:
            APIResponse: 包含标签列表
        """
        try:
            tags = self._manager.list_tags(user_id, category)
            return APIResponse(
                data={
                    "tags": [_serialize_tag(t) for t in tags],
                    "count": len(tags),
                    "user_id": user_id,
                    "category_filter": category,
                },
                message="Tags listed successfully",
            )
        except Exception as e:
            raise APIError(
                APIErrorCode.INTERNAL_ERROR,
                f"Failed to list tags: {str(e)}",
            )
    
    def get_tag_hierarchy(self, user_id: str) -> APIResponse:
        """获取标签层级结构。
        
        Requirement 1.5: 支持层级标签类别组织
        
        Args:
            user_id: 用户ID
            
        Returns:
            APIResponse: 包含层级结构
        """
        try:
            hierarchy = self._manager.get_tag_hierarchy(user_id)
            return APIResponse(
                data={
                    "hierarchy": hierarchy,
                    "user_id": user_id,
                },
                message="Tag hierarchy retrieved successfully",
            )
        except Exception as e:
            raise APIError(
                APIErrorCode.INTERNAL_ERROR,
                f"Failed to get tag hierarchy: {str(e)}",
            )

    def list_explicit_tag_definitions(
        self,
        category: Optional[str] = None,
    ) -> APIResponse:
        """获取显式标签定义列表（配置）。

        Args:
            category: 可选的类别过滤

        Returns:
            APIResponse: 标签定义列表（包含 id/code/name/category）
        """
        try:
            details = get_explicit_tag_details(category)
            return APIResponse(
                data={
                    "tags": [
                        {
                            "id": tag.id,
                            "code": tag.code,
                            "name": tag.name,
                            "category": tag.category,
                        }
                        for tag in details
                    ],
                    "count": len(details),
                    "category_filter": category,
                },
                message="Explicit tag definitions retrieved",
            )
        except Exception as e:
            raise APIError(
                APIErrorCode.INTERNAL_ERROR,
                f"Failed to list explicit tag definitions: {str(e)}",
            )

    def get_explicit_tag_definition(self, code: str) -> APIResponse:
        """获取显式标签定义详情（配置）。

        Args:
            code: 标签 code

        Returns:
            APIResponse: 标签定义详情
        """
        try:
            detail = get_explicit_tag_detail(code)
            if detail is None:
                raise APIError(
                    APIErrorCode.TAG_NOT_FOUND,
                    f"Tag definition not found for code: {code}",
                    {"code": code},
                )
            return APIResponse(
                data={
                    "id": detail.id,
                    "code": detail.code,
                    "name": detail.name,
                    "category": detail.category,
                },
                message="Explicit tag definition retrieved",
            )
        except APIError:
            raise
        except Exception as e:
            raise APIError(
                APIErrorCode.INTERNAL_ERROR,
                f"Failed to get explicit tag definition: {str(e)}",
            )


# ============== Context API ==============

class ContextAPI:
    """上下文分析 API。
    
    提供上下文分析和管理能力：
    - 分析对话上下文
    - 管理上下文覆盖层
    - 提取可持久化洞察
    
    Requirements: 3.1, 3.2, 3.3, 3.4
    """
    
    def __init__(
        self,
        manager: Optional[ProfileManager] = None,
        analyzer: Optional[ContextAnalyzer] = None,
        store: Optional[ProfileStore] = None,
    ) -> None:
        """初始化 Context API。
        
        Args:
            manager: ProfileManager 实例
            analyzer: ContextAnalyzer 实例
            store: ProfileStore 实例
        """
        self._manager = manager or ProfileManager(store=store)
        self._analyzer = analyzer or ContextAnalyzer()
    
    @property
    def manager(self) -> ProfileManager:
        """获取底层 ProfileManager。"""
        return self._manager
    
    @property
    def analyzer(self) -> ContextAnalyzer:
        """获取底层 ContextAnalyzer。"""
        return self._analyzer
    
    def analyze_context(
        self,
        user_id: str,
        conversation_id: str,
        messages: list[dict[str, Any]],
        current_intent: Optional[str] = None,
        active_topics: Optional[list[str]] = None,
    ) -> APIResponse:
        """分析对话上下文。
        
        Requirement 3.1: 识别相关画像维度
        Requirement 3.2: 动态调整活跃画像视图
        
        Args:
            user_id: 用户ID
            conversation_id: 会话ID
            messages: 对话消息列表
            current_intent: 当前意图
            active_topics: 活跃话题
            
        Returns:
            APIResponse: 包含上下文覆盖层
        """
        try:
            # 构建 ConversationContext
            conv_messages = [
                ConversationMessage(
                    role=msg.get("role", "user"),
                    content=msg.get("content", ""),
                    timestamp=datetime.fromisoformat(msg["timestamp"])
                    if "timestamp" in msg
                    else datetime.now(),
                    metadata=msg.get("metadata", {}),
                )
                for msg in messages
            ]
            
            context = ConversationContext(
                conversation_id=conversation_id,
                messages=conv_messages,
                current_intent=current_intent,
                active_topics=active_topics or [],
            )
            
            # 获取用户画像（如果存在）
            profile = self._manager.get_profile(user_id)
            
            # 分析上下文
            overlay = self._analyzer.analyze_context(context, profile)
            
            return APIResponse(
                data=_serialize_overlay(overlay),
                message="Context analyzed successfully",
            )
        except Exception as e:
            raise APIError(
                APIErrorCode.INTERNAL_ERROR,
                f"Failed to analyze context: {str(e)}",
            )
    
    def get_overlay(self, conversation_id: str) -> APIResponse:
        """获取上下文覆盖层。
        
        Requirement 3.3: 管理上下文覆盖层
        
        Args:
            conversation_id: 会话ID
            
        Returns:
            APIResponse: 包含上下文覆盖层
        """
        try:
            overlay = self._analyzer.get_overlay(conversation_id)
            if overlay is None:
                raise APIError(
                    APIErrorCode.CONTEXT_NOT_FOUND,
                    f"Context overlay not found for conversation: {conversation_id}",
                    {"conversation_id": conversation_id},
                )
            
            if overlay.is_expired():
                raise APIError(
                    APIErrorCode.CONTEXT_EXPIRED,
                    f"Context overlay expired for conversation: {conversation_id}",
                    {"conversation_id": conversation_id},
                )
            
            return APIResponse(
                data=_serialize_overlay(overlay),
                message="Context overlay retrieved",
            )
        except APIError:
            raise
        except Exception as e:
            raise APIError(
                APIErrorCode.INTERNAL_ERROR,
                f"Failed to get overlay: {str(e)}",
            )
    
    def remove_overlay(self, conversation_id: str) -> APIResponse:
        """移除上下文覆盖层。
        
        Requirement 3.3: 管理上下文覆盖层生命周期
        
        Args:
            conversation_id: 会话ID
            
        Returns:
            APIResponse: 移除结果
        """
        try:
            removed = self._analyzer.remove_overlay(conversation_id)
            if not removed:
                raise APIError(
                    APIErrorCode.CONTEXT_NOT_FOUND,
                    f"Context overlay not found for conversation: {conversation_id}",
                    {"conversation_id": conversation_id},
                )
            return APIResponse(
                data={
                    "removed": True,
                    "conversation_id": conversation_id,
                },
                message="Context overlay removed",
            )
        except APIError:
            raise
        except Exception as e:
            raise APIError(
                APIErrorCode.INTERNAL_ERROR,
                f"Failed to remove overlay: {str(e)}",
            )
    
    def identify_relevant_dimensions(
        self,
        conversation_id: str,
        messages: list[dict[str, Any]],
        active_topics: Optional[list[str]] = None,
    ) -> APIResponse:
        """识别相关画像维度。
        
        Requirement 3.1: 识别相关画像维度
        
        Args:
            conversation_id: 会话ID
            messages: 对话消息列表
            active_topics: 活跃话题
            
        Returns:
            APIResponse: 包含相关维度列表
        """
        try:
            conv_messages = [
                ConversationMessage(
                    role=msg.get("role", "user"),
                    content=msg.get("content", ""),
                )
                for msg in messages
            ]
            
            context = ConversationContext(
                conversation_id=conversation_id,
                messages=conv_messages,
                active_topics=active_topics or [],
            )
            
            dimensions = self._analyzer.identify_relevant_dimensions(context)
            
            return APIResponse(
                data={
                    "dimensions": dimensions,
                    "count": len(dimensions),
                    "conversation_id": conversation_id,
                },
                message="Relevant dimensions identified",
            )
        except Exception as e:
            raise APIError(
                APIErrorCode.INTERNAL_ERROR,
                f"Failed to identify dimensions: {str(e)}",
            )
    
    def extract_persistent_insights(
        self,
        conversation_id: str,
        min_confidence: float = 0.6,
    ) -> APIResponse:
        """提取可持久化的洞察。
        
        Requirement 3.4: 选择性持久化上下文洞察
        
        Args:
            conversation_id: 会话ID
            min_confidence: 最小置信度阈值
            
        Returns:
            APIResponse: 包含可持久化的洞察列表
        """
        try:
            overlay = self._analyzer.get_overlay(conversation_id)
            if overlay is None:
                raise APIError(
                    APIErrorCode.CONTEXT_NOT_FOUND,
                    f"Context overlay not found for conversation: {conversation_id}",
                )
            
            # 需要原始 context 来提取洞察
            # 这里创建一个简化的 context
            context = ConversationContext(
                conversation_id=conversation_id,
                messages=[],
            )
            
            insights = self._analyzer.extract_persistent_insights(
                overlay, context, min_confidence
            )
            
            return APIResponse(
                data={
                    "insights": [
                        {
                            "key": i.key,
                            "value": i.value,
                            "confidence": i.confidence,
                            "evidence": i.evidence,
                            "source_conversation_id": i.source_conversation_id,
                        }
                        for i in insights
                    ],
                    "count": len(insights),
                    "min_confidence": min_confidence,
                },
                message="Persistent insights extracted",
            )
        except APIError:
            raise
        except Exception as e:
            raise APIError(
                APIErrorCode.INTERNAL_ERROR,
                f"Failed to extract insights: {str(e)}",
            )
    
    def update_session_state(
        self,
        user_id: str,
        conversation_id: str,
        current_goal: Optional[str] = None,
        interaction_mode: Optional[str] = None,
        urgency: Optional[str] = None,
        active_topics: Optional[list[str]] = None,
    ) -> APIResponse:
        """更新用户的会话状态。
        
        Args:
            user_id: 用户ID
            conversation_id: 会话ID
            current_goal: 当前目标
            interaction_mode: 交互模式
            urgency: 紧急程度
            active_topics: 活跃话题
            
        Returns:
            APIResponse: 包含更新后的画像
        """
        try:
            from .models import InteractionMode, UrgencyLevel
            
            # 构建 SessionState
            session_state = SessionState(
                conversation_id=conversation_id,
                current_goal=current_goal or "",
                active_topics=active_topics or [],
            )
            
            if interaction_mode:
                try:
                    session_state.interaction_mode = InteractionMode(interaction_mode)
                except ValueError:
                    raise APIError(
                        APIErrorCode.VALIDATION_ERROR,
                        f"Invalid interaction_mode: {interaction_mode}",
                    )
            
            if urgency:
                try:
                    session_state.urgency = UrgencyLevel(urgency)
                except ValueError:
                    raise APIError(
                        APIErrorCode.VALIDATION_ERROR,
                        f"Invalid urgency: {urgency}",
                    )
            
            profile = self._manager.update_session_state(user_id, session_state)
            
            return APIResponse(
                data=_serialize_profile(profile),
                message="Session state updated",
            )
        except APIError:
            raise
        except Exception as e:
            raise APIError(
                APIErrorCode.INTERNAL_ERROR,
                f"Failed to update session state: {str(e)}",
            )
    
    def clear_session_state(self, user_id: str) -> APIResponse:
        """清除用户的会话状态。
        
        Args:
            user_id: 用户ID
            
        Returns:
            APIResponse: 包含更新后的画像
        """
        try:
            profile = self._manager.clear_session_state(user_id)
            if profile is None:
                raise APIError(
                    APIErrorCode.PROFILE_NOT_FOUND,
                    f"Profile not found for user: {user_id}",
                )
            return APIResponse(
                data=_serialize_profile(profile),
                message="Session state cleared",
            )
        except APIError:
            raise
        except Exception as e:
            raise APIError(
                APIErrorCode.INTERNAL_ERROR,
                f"Failed to clear session state: {str(e)}",
            )
    
    def cleanup_expired_overlays(self) -> APIResponse:
        """清理所有过期的覆盖层。
        
        Returns:
            APIResponse: 包含清理数量
        """
        try:
            count = self._analyzer.cleanup_expired_overlays()
            return APIResponse(
                data={"cleaned_count": count},
                message=f"Cleaned up {count} expired overlays",
            )
        except Exception as e:
            raise APIError(
                APIErrorCode.INTERNAL_ERROR,
                f"Failed to cleanup overlays: {str(e)}",
            )


# ============== Unified API ==============

class UserProfileAPI:
    """统一的用户画像服务 API。
    
    聚合 Profile API、Tag API、Context API，提供完整的用户画像服务能力。
    
    Usage:
        api = UserProfileAPI()
        
        # Profile 操作
        response = api.profile.get_profile("user_123")
        
        # Tag 操作
        response = api.tag.create_tag("user_123", "preference", "food", "中餐")
        
        # Context 操作
        response = api.context.analyze_context(...)
    """
    
    def __init__(
        self,
        store: Optional[ProfileStore] = None,
    ) -> None:
        """初始化统一 API。
        
        Args:
            store: ProfileStore 实例，所有子 API 共享
        """
        # 创建共享的 ProfileManager
        self._manager = ProfileManager(store=store)
        self._analyzer = ContextAnalyzer()
        
        # 初始化子 API，共享 manager
        self._profile_api = ProfileAPI(manager=self._manager)
        self._tag_api = TagAPI(manager=self._manager)
        self._context_api = ContextAPI(
            manager=self._manager,
            analyzer=self._analyzer,
        )
    
    @property
    def profile(self) -> ProfileAPI:
        """获取 Profile API。"""
        return self._profile_api
    
    @property
    def tag(self) -> TagAPI:
        """获取 Tag API。"""
        return self._tag_api
    
    @property
    def context(self) -> ContextAPI:
        """获取 Context API。"""
        return self._context_api
    
    @property
    def manager(self) -> ProfileManager:
        """获取底层 ProfileManager。"""
        return self._manager


# ============== Helper Functions ==============

def handle_api_error(func: Callable) -> Callable:
    """API 错误处理装饰器。
    
    将 APIError 转换为 ErrorResponse，其他异常转换为内部错误。
    
    Usage:
        @handle_api_error
        def my_api_method(...):
            ...
    """
    def wrapper(*args, **kwargs) -> Union[APIResponse, ErrorResponse]:
        try:
            return func(*args, **kwargs)
        except APIError as e:
            return e.to_response()
        except Exception as e:
            return ErrorResponse(
                error_code=APIErrorCode.INTERNAL_ERROR,
                message=f"Internal error: {str(e)}",
            )
    return wrapper


def create_api(store: Optional[ProfileStore] = None) -> UserProfileAPI:
    """创建用户画像服务 API 实例。
    
    便捷函数，用于快速创建 API 实例。
    
    Args:
        store: 可选的 ProfileStore 实例
        
    Returns:
        UserProfileAPI: API 实例
    """
    return UserProfileAPI(store=store)
