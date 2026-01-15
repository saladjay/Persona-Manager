"""Profile Merger for User Profile Service.

实现用户画像的三层合并逻辑：
- 显式层（Explicit）：用户定义，优先级最高
- 上下文层（Contextual）：当前会话状态，优先级中等
- 隐式层（Implicit）：行为学习，优先级最低

合并规则：
- 显式标签始终覆盖隐式偏好（Requirement 2.5）
- 维护持久基础画像和瞬时上下文覆盖层（Requirement 3.3）

Requirements: 2.5, 3.3
"""

from datetime import datetime
from typing import Any, Optional

from .models import (
    BehavioralPreference,
    BehavioralTraits,
    ExplicitTags,
    ProfileElement,
    ProfileLayer,
    SessionState,
    UserProfile,
)


class MergedProfileView:
    """合并后的画像视图。
    
    包含合并后的所有画像元素，以及基础画像和上下文覆盖层的引用。
    """
    
    def __init__(
        self,
        user_id: str,
        elements: dict[str, ProfileElement],
        base_profile: "BaseProfile",
        contextual_overlay: Optional[SessionState] = None,
    ) -> None:
        """初始化合并画像视图。
        
        Args:
            user_id: 用户ID
            elements: 合并后的画像元素字典
            base_profile: 基础画像（显式+隐式）
            contextual_overlay: 上下文覆盖层（可选）
        """
        self.user_id = user_id
        self.elements = elements
        self.base_profile = base_profile
        self.contextual_overlay = contextual_overlay
        self.created_at = datetime.now()
    
    def get_element(self, key: str) -> Optional[ProfileElement]:
        """获取指定键的画像元素。"""
        return self.elements.get(key)
    
    def get_elements_by_layer(self, layer: ProfileLayer) -> list[ProfileElement]:
        """获取指定层级的所有元素。"""
        return [elem for elem in self.elements.values() if elem.layer == layer]
    
    def has_contextual_overlay(self) -> bool:
        """检查是否有上下文覆盖层。"""
        return self.contextual_overlay is not None
    
    def to_dict(self) -> dict[str, Any]:
        """转换为字典格式。"""
        return {
            "user_id": self.user_id,
            "elements": {
                key: {
                    "key": elem.key,
                    "value": elem.value,
                    "layer": elem.layer.value,
                    "confidence": elem.confidence,
                    "source": elem.source,
                }
                for key, elem in self.elements.items()
            },
            "has_contextual_overlay": self.has_contextual_overlay(),
            "created_at": self.created_at.isoformat(),
        }


class BaseProfile:
    """基础画像（持久层）。
    
    包含显式标签和隐式偏好，不包含瞬时上下文。
    Requirement 3.3: 维护持久基础画像
    """
    
    def __init__(
        self,
        user_id: str,
        explicit: Optional[ExplicitTags] = None,
        behavioral: Optional[BehavioralTraits] = None,
    ) -> None:
        """初始化基础画像。
        
        Args:
            user_id: 用户ID
            explicit: 显式标签
            behavioral: 行为偏好
        """
        self.user_id = user_id
        self.explicit = explicit or ExplicitTags()
        self.behavioral = behavioral or BehavioralTraits()
        self.created_at = datetime.now()
        self.updated_at = datetime.now()
    
    def get_explicit_elements(self) -> list[ProfileElement]:
        """获取显式层元素。"""
        return self.explicit.to_profile_elements()
    
    def get_implicit_elements(self) -> list[ProfileElement]:
        """获取隐式层元素。"""
        return self.behavioral.to_profile_elements()
    
    def get_all_elements(self) -> dict[str, ProfileElement]:
        """获取所有基础画像元素（显式覆盖隐式）。"""
        elements: dict[str, ProfileElement] = {}
        
        # 先添加隐式层（低优先级）
        for elem in self.get_implicit_elements():
            elements[elem.key] = elem
        
        # 再添加显式层（高优先级，覆盖隐式）
        for elem in self.get_explicit_elements():
            elements[elem.key] = elem
        
        return elements


class ProfileMerger:
    """画像合并器。
    
    实现三层画像合并逻辑和冲突解决。
    
    优先级（从高到低）：
    1. 显式层（Explicit）- 用户定义
    2. 上下文层（Contextual）- 当前会话状态
    3. 隐式层（Implicit）- 行为学习
    
    Requirements:
    - 2.5: 显式标签优先于隐式偏好
    - 3.3: 维护持久基础画像和瞬时上下文覆盖层
    """
    
    # 语义键映射：将不同层的键映射到统一的语义键
    # 用于检测跨层冲突
    SEMANTIC_KEY_MAPPING: dict[str, list[str]] = {
        "response_style": [
            "explicit/style",
            "depth_preference",
            "long_response_preference",
            "structure_need",
        ],
        "technical_level": [
            "technical_level",
        ],
        "example_preference": [
            "example_need",
        ],
        "interaction_mode": [
            "session/interaction_mode",
        ],
    }
    
    def __init__(self) -> None:
        """初始化画像合并器。"""
        # 构建反向映射：原始键 -> 语义键
        self._reverse_semantic_map: dict[str, str] = {}
        for semantic_key, original_keys in self.SEMANTIC_KEY_MAPPING.items():
            for orig_key in original_keys:
                self._reverse_semantic_map[orig_key] = semantic_key
    
    def merge(
        self,
        profile: UserProfile,
        context: Optional[SessionState] = None,
    ) -> MergedProfileView:
        """合并用户画像的三层数据。
        
        按优先级合并：显式 > 上下文 > 隐式
        
        Args:
            profile: 用户画像
            context: 可选的上下文状态（覆盖 profile 中的 session_state）
            
        Returns:
            合并后的画像视图
        """
        # 使用传入的 context 或 profile 中的 session_state
        contextual = context or profile.session_state
        
        # 构建基础画像
        base_profile = BaseProfile(
            user_id=profile.user_id,
            explicit=profile.explicit,
            behavioral=profile.behavioral,
        )
        
        # 执行三层合并
        merged_elements = self._merge_three_layers(
            explicit=profile.explicit,
            behavioral=profile.behavioral,
            contextual=contextual,
        )
        
        return MergedProfileView(
            user_id=profile.user_id,
            elements=merged_elements,
            base_profile=base_profile,
            contextual_overlay=contextual,
        )
    
    def _merge_three_layers(
        self,
        explicit: ExplicitTags,
        behavioral: BehavioralTraits,
        contextual: Optional[SessionState],
    ) -> dict[str, ProfileElement]:
        """执行三层合并。
        
        合并顺序（按优先级从低到高）：
        1. 隐式层（Implicit）
        2. 上下文层（Contextual）
        3. 显式层（Explicit）
        
        后添加的层会覆盖先添加的层中相同键的元素。
        """
        merged: dict[str, ProfileElement] = {}
        
        # 1. 添加隐式层（最低优先级）
        for elem in behavioral.to_profile_elements():
            merged[elem.key] = elem
        
        # 2. 添加上下文层（中等优先级）
        if contextual and not contextual.is_expired():
            for elem in contextual.to_profile_elements():
                merged[elem.key] = elem
        
        # 3. 添加显式层（最高优先级）
        for elem in explicit.to_profile_elements():
            merged[elem.key] = elem
        
        return merged
    
    def resolve_conflict(
        self,
        explicit_element: ProfileElement,
        implicit_element: ProfileElement,
    ) -> ProfileElement:
        """解决显式与隐式元素的冲突。
        
        Requirement 2.5: 显式标签优先于隐式偏好
        
        Args:
            explicit_element: 显式层元素
            implicit_element: 隐式层元素
            
        Returns:
            解决冲突后的元素（始终返回显式元素）
        """
        # 显式始终优先
        return explicit_element
    
    def get_semantic_key(self, element_key: str) -> Optional[str]:
        """获取元素键对应的语义键。
        
        用于检测跨层的语义冲突。
        
        Args:
            element_key: 元素键
            
        Returns:
            语义键，如果没有映射则返回 None
        """
        return self._reverse_semantic_map.get(element_key)
    
    def detect_conflicts(
        self,
        profile: UserProfile,
    ) -> list[dict[str, Any]]:
        """检测画像中的潜在冲突。
        
        检测显式层和隐式层之间的语义冲突。
        
        Args:
            profile: 用户画像
            
        Returns:
            冲突列表，每个冲突包含 semantic_key, explicit_element, implicit_element
        """
        conflicts: list[dict[str, Any]] = []
        
        # 获取各层元素
        explicit_elements = {
            elem.key: elem for elem in profile.explicit.to_profile_elements()
        }
        implicit_elements = {
            elem.key: elem for elem in profile.behavioral.to_profile_elements()
        }
        
        # 按语义键分组
        semantic_groups: dict[str, dict[str, list[ProfileElement]]] = {}
        
        for key, elem in explicit_elements.items():
            semantic_key = self.get_semantic_key(key)
            if semantic_key:
                if semantic_key not in semantic_groups:
                    semantic_groups[semantic_key] = {"explicit": [], "implicit": []}
                semantic_groups[semantic_key]["explicit"].append(elem)
        
        for key, elem in implicit_elements.items():
            semantic_key = self.get_semantic_key(key)
            if semantic_key:
                if semantic_key not in semantic_groups:
                    semantic_groups[semantic_key] = {"explicit": [], "implicit": []}
                semantic_groups[semantic_key]["implicit"].append(elem)
        
        # 检测冲突
        for semantic_key, groups in semantic_groups.items():
            if groups["explicit"] and groups["implicit"]:
                conflicts.append({
                    "semantic_key": semantic_key,
                    "explicit_elements": groups["explicit"],
                    "implicit_elements": groups["implicit"],
                    "resolution": "explicit_wins",
                })
        
        return conflicts
    
    def merge_with_new_context(
        self,
        current_view: MergedProfileView,
        new_context: SessionState,
    ) -> MergedProfileView:
        """使用新上下文更新合并视图。
        
        Requirement 3.3: 支持瞬时上下文覆盖层
        
        Args:
            current_view: 当前合并视图
            new_context: 新的上下文状态
            
        Returns:
            更新后的合并视图
        """
        # 从基础画像重新构建
        base = current_view.base_profile
        
        # 重新执行三层合并
        merged_elements = self._merge_three_layers(
            explicit=base.explicit,
            behavioral=base.behavioral,
            contextual=new_context,
        )
        
        return MergedProfileView(
            user_id=current_view.user_id,
            elements=merged_elements,
            base_profile=base,
            contextual_overlay=new_context,
        )
    
    def extract_base_profile(self, profile: UserProfile) -> BaseProfile:
        """从完整画像中提取基础画像。
        
        Requirement 3.3: 维护持久基础画像
        
        Args:
            profile: 完整用户画像
            
        Returns:
            基础画像（不含上下文层）
        """
        return BaseProfile(
            user_id=profile.user_id,
            explicit=profile.explicit,
            behavioral=profile.behavioral,
        )
    
    def apply_contextual_overlay(
        self,
        base: BaseProfile,
        overlay: SessionState,
    ) -> MergedProfileView:
        """将上下文覆盖层应用到基础画像。
        
        Requirement 3.3: 支持瞬时上下文覆盖层
        
        Args:
            base: 基础画像
            overlay: 上下文覆盖层
            
        Returns:
            合并后的画像视图
        """
        merged_elements = self._merge_three_layers(
            explicit=base.explicit,
            behavioral=base.behavioral,
            contextual=overlay,
        )
        
        return MergedProfileView(
            user_id=base.user_id,
            elements=merged_elements,
            base_profile=base,
            contextual_overlay=overlay,
        )
    
    def create_empty_overlay(self) -> SessionState:
        """创建空的上下文覆盖层。
        
        Requirement 3.3: 即使覆盖层为空，也应支持
        
        Returns:
            空的会话状态
        """
        return SessionState()

