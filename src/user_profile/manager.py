"""Profile Manager for User Profile Service.

统一的画像管理接口，集成：
- ExplicitTagManager: 显式标签管理
- PreferenceLearner: 隐式偏好学习
- ProfileMerger: 画像合并与冲突解决
- ProfileStore: 画像存储
- ProfileUpdater: 实时更新处理
- ProfileSerializer: 画像序列化
- ExplanationGenerator: 可解释性生成

Requirements: 1.1-1.5, 2.1-2.5, 3.3
"""

from datetime import datetime
from typing import Any, Callable, Optional

from .explanation import Explanation, ExplanationGenerator
from .config import validate_explicit_tag_codes, normalize_explicit_tag_codes, validate_explicit_tag_value
from .models import (
    BehavioralPreference,
    BehavioralTraits,
    BehaviorSignals,
    ExplicitTags,
    ProfileElement,
    ProfileLayer,
    SessionState,
    TraitVector,
    UserProfile,
)
from .preference_learner import (
    BehaviorData,
    LearnedPreference,
    PreferenceLearner,
    ResponseClusterFeatures,
    UserInputPreference,
)
from .profile_merger import BaseProfile, MergedProfileView, ProfileMerger
from .serializer import OutputFormat, ProfileSerializer, SerializationConfig
from .store import InMemoryProfileStore, ProfileStore
from .tag_manager import ExplicitTag, ExplicitTagManager
from .updater import ProfileUpdater, UpdateEvent
from .trait_schema import GLOBAL_RULES, SCHEMA_VERSION, STANDARD_TRAITS


class ProfileManager:
    """统一的用户画像管理器。
    
    提供完整的画像管理能力，包括：
    - 显式标签的 CRUD 操作 (Requirements 1.1-1.5)
    - 隐式偏好学习与合并 (Requirements 2.1-2.5)
    - 上下文敏感的画像视图 (Requirement 3.3)
    - 画像存储与版本管理
    - 实时更新与事件发布
    - 多格式序列化输出
    - 可解释性查询
    
    Usage:
        manager = ProfileManager()
        
        # 创建或获取画像
        profile = manager.get_or_create_profile("user_123")
        
        # 添加显式标签
        manager.add_tag("user_123", "preference", "food", "中餐")
        
        # 从行为数据学习偏好
        manager.learn_from_behavior("user_123", behavior_data)
        
        # 获取合并后的画像视图
        merged = manager.get_merged_view("user_123", context)
        
        # 序列化为 LLM 友好格式
        prompt = manager.serialize_to_prompt("user_123")
    """
    
    def __init__(
        self,
        store: Optional[ProfileStore] = None,
        latency_bound_ms: int = 100,
        trait_rules: Optional[dict[str, Any]] = None,
    ) -> None:
        """初始化画像管理器。
        
        Args:
            store: 画像存储实现，默认使用内存存储
            latency_bound_ms: 更新延迟边界（毫秒）
        """
        # 初始化存储层
        self._store = store or InMemoryProfileStore()
        
        # 初始化各组件
        self._tag_manager = ExplicitTagManager()
        self._preference_learner = PreferenceLearner()
        self._profile_merger = ProfileMerger()
        self._serializer = ProfileSerializer()
        self._explanation_generator = ExplanationGenerator()
        self._updater = ProfileUpdater(
            store=self._store,
            latency_bound_ms=latency_bound_ms,
        )

        self._trait_rules: dict[str, Any] = dict(GLOBAL_RULES)
        if trait_rules:
            self._trait_rules.update(trait_rules)
    
    # ==================== 画像基础操作 ====================
    
    def get_profile(self, user_id: str) -> Optional[UserProfile]:
        """获取用户画像。
        
        Args:
            user_id: 用户ID
            
        Returns:
            用户画像，不存在则返回 None
        """
        return self._store.load(user_id)
    
    def get_or_create_profile(self, user_id: str) -> UserProfile:
        """获取或创建用户画像。
        
        Args:
            user_id: 用户ID
            
        Returns:
            用户画像（已存在或新创建）
        """
        profile = self._store.load(user_id)
        if profile is None:
            profile = UserProfile(user_id=user_id)
            self._store.save(profile)
        return profile
    
    def save_profile(self, profile: UserProfile) -> None:
        """保存用户画像。
        
        Args:
            profile: 用户画像
        """
        profile.increment_version()
        self._store.save(profile)
    
    def delete_profile(self, user_id: str) -> bool:
        """删除用户画像。
        
        Args:
            user_id: 用户ID
            
        Returns:
            是否成功删除
        """
        # 同时清理标签管理器和偏好学习器中的数据
        self._tag_manager.clear_user_tags(user_id)
        self._preference_learner.clear_user_preferences(user_id)
        return self._store.delete(user_id)
    
    def profile_exists(self, user_id: str) -> bool:
        """检查画像是否存在。
        
        Args:
            user_id: 用户ID
            
        Returns:
            是否存在
        """
        return self._store.exists(user_id)
    
    # ==================== 显式标签管理 (Requirements 1.1-1.5) ====================
    
    def add_tag(
        self,
        user_id: str,
        category: str,
        name: str,
        value: Any,
        metadata: Optional[dict[str, Any]] = None,
    ) -> ExplicitTag:
        """添加显式标签。
        
        Requirement 1.1: 创建标签时存储 category, value, timestamp
        
        Args:
            user_id: 用户ID
            category: 标签类别（支持层级如 "preference/food"）
            name: 标签名称
            value: 标签值
            metadata: 可选的元数据
            
        Returns:
            创建的标签
        """
        validate_explicit_tag_value(category, value)
        tag = ExplicitTag(
            category=category,
            name=name,
            value=value,
            metadata=metadata or {},
        )
        created_tag = self._tag_manager.create_tag(user_id, tag)
        
        # 同步到用户画像的显式层
        self._sync_tags_to_profile(user_id)
        
        return created_tag
    
    def update_tag(
        self,
        user_id: str,
        category: str,
        name: str,
        value: Any,
        metadata: Optional[dict[str, Any]] = None,
    ) -> Optional[ExplicitTag]:
        """更新显式标签。
        
        Requirement 1.2: 更新 value 并记录 modification timestamp
        
        Args:
            user_id: 用户ID
            category: 标签类别
            name: 标签名称
            value: 新的标签值
            metadata: 可选的新元数据
            
        Returns:
            更新后的标签，不存在则返回 None
        """
        validate_explicit_tag_value(category, value)
        updated_tag = self._tag_manager.update_tag(
            user_id, category, name, value, metadata
        )
        
        if updated_tag:
            self._sync_tags_to_profile(user_id)
        
        return updated_tag
    
    def delete_tag(self, user_id: str, category: str, name: str) -> bool:
        """删除显式标签。
        
        Requirement 1.3: 从用户画像中移除标签
        
        Args:
            user_id: 用户ID
            category: 标签类别
            name: 标签名称
            
        Returns:
            是否成功删除
        """
        deleted = self._tag_manager.delete_tag(user_id, category, name)
        
        if deleted:
            self._sync_tags_to_profile(user_id)
        
        return deleted
    
    def get_tag(
        self,
        user_id: str,
        category: str,
        name: str,
    ) -> Optional[ExplicitTag]:
        """获取单个标签。
        
        Args:
            user_id: 用户ID
            category: 标签类别
            name: 标签名称
            
        Returns:
            标签对象，不存在则返回 None
        """
        return self._tag_manager.get_tag(user_id, category, name)
    
    def list_tags(
        self,
        user_id: str,
        category: Optional[str] = None,
    ) -> list[ExplicitTag]:
        """列出用户标签。
        
        Requirement 1.4: 返回所有标签及其元数据
        
        Args:
            user_id: 用户ID
            category: 可选的类别过滤
            
        Returns:
            标签列表
        """
        return self._tag_manager.list_tags(user_id, category)

    def upsert_tag(
        self,
        user_id: str,
        category: str,
        name: str,
        value: Any,
        metadata: Optional[dict[str, Any]] = None,
    ) -> ExplicitTag:
        existing = self.get_tag(user_id, category, name)
        if existing is None:
            return self.add_tag(user_id, category, name, value, metadata)

        updated = self.update_tag(user_id, category, name, value, metadata)
        if updated is None:
            return self.add_tag(user_id, category, name, value, metadata)
        return updated

    def upsert_tag_with_incrementing_counter(
        self,
        user_id: str,
        category: str,
        name: str,
        value: dict[str, Any],
        *,
        counter_key: str = "count",
        delta: int = 1,
        metadata: Optional[dict[str, Any]] = None,
    ) -> ExplicitTag:
        existing = self.get_tag(user_id, category, name)
        current_count = 0
        if existing is not None and isinstance(existing.value, dict):
            try:
                current_count = int(existing.value.get(counter_key, 0))
            except Exception:
                current_count = 0

        payload = dict(value)
        payload[counter_key] = current_count + delta
        return self.upsert_tag(user_id, category, name, payload, metadata)

    def update_trait_vector_from_mappings(
        self,
        user_id: str,
        mappings: list[dict[str, Any]],
        *,
        source: str = "trait_mapping",
    ) -> UserProfile:
        profile = self.get_or_create_profile(user_id)

        trigger_conversation_id: str | None = None

        if profile.trait_vector is None:
            profile.trait_vector = TraitVector(schema_version=SCHEMA_VERSION)

        default_value = float(self._trait_rules.get("default_value", 0.5))
        max_update_delta = float(self._trait_rules.get("max_update_delta", 0.05))
        ema_alpha = float(self._trait_rules.get("ema_alpha", 0.9))
        min_evidence_count = int(self._trait_rules.get("min_evidence_count", 3))
        min_consistent_direction_count = int(
            self._trait_rules.get("min_consistent_direction_count", 3)
        )
        direction_epsilon = float(self._trait_rules.get("direction_epsilon", 0.01))
        min_confidence_to_count = float(self._trait_rules.get("min_confidence_to_count", 0.7))

        now = datetime.now()
        vec = profile.trait_vector

        for m in mappings:
            if trigger_conversation_id is None:
                conv = m.get("trigger_conversation_id") or m.get("conversation_id")
                if isinstance(conv, str) and conv.strip():
                    trigger_conversation_id = conv.strip()

            action = str(m.get("action") or "").upper()
            if action != "MAP":
                continue

            target = m.get("target_trait") or m.get("mapped_to")
            if not target:
                continue

            target_trait = str(target)
            if target_trait not in STANDARD_TRAITS:
                continue

            state = vec.get_or_create(target_trait, default_value)
            if state.frozen:
                continue

            conf_value = m.get("confidence")
            conf: float | None
            if isinstance(conf_value, (int, float)):
                conf = float(conf_value)
                state.confidence = max(state.confidence, conf)
            else:
                conf = None

            countable = True
            if conf is not None:
                countable = conf >= min_confidence_to_count

            original_trait_name = m.get("original_trait_name") or m.get("trait_name") or ""
            reason = str(m.get("reason") or "").strip()
            if reason:
                state.evidence.append(f"{source}: {original_trait_name} -> {target_trait}: {reason}")
            else:
                state.evidence.append(f"{source}: {original_trait_name} -> {target_trait}")
            state.evidence = state.evidence[-10:]

            if not countable:
                state.last_updated_at = now
                continue

            state.evidence_count += 1

            inferred_value = m.get("inferred_value")
            if isinstance(inferred_value, (int, float)):
                inferred = max(0.0, min(1.0, float(inferred_value)))
                old = float(state.value)
                diff = inferred - old
                if diff > direction_epsilon:
                    direction = 1
                elif diff < -direction_epsilon:
                    direction = -1
                else:
                    direction = 0

                if direction == 0:
                    state.last_direction = 0
                    state.direction_streak = 0
                else:
                    if int(getattr(state, "last_direction", 0)) == direction:
                        state.direction_streak = int(getattr(state, "direction_streak", 0)) + 1
                    else:
                        state.direction_streak = 1
                    state.last_direction = direction

                if (
                    state.evidence_count >= min_evidence_count
                    and direction != 0
                    and state.direction_streak >= min_consistent_direction_count
                ):
                    ema = ema_alpha * old + (1.0 - ema_alpha) * inferred
                    delta = ema - old
                    if delta > max_update_delta:
                        delta = max_update_delta
                    elif delta < -max_update_delta:
                        delta = -max_update_delta
                    state.value = max(0.0, min(1.0, old + delta))

            state.last_updated_at = now

        vec.updated_at = now

        profile.last_update_source = source
        profile.last_update_trigger_conversation_id = trigger_conversation_id
        self.save_profile(profile)
        return profile

    def set_trait_frozen(
        self,
        user_id: str,
        trait_name: str,
        frozen: bool = True,
    ) -> UserProfile:
        profile = self.get_or_create_profile(user_id)

        if profile.trait_vector is None:
            profile.trait_vector = TraitVector(schema_version=SCHEMA_VERSION)

        default_value = float(self._trait_rules.get("default_value", 0.5))
        state = profile.trait_vector.get_or_create(str(trait_name), default_value)
        state.frozen = bool(frozen)
        state.last_updated_at = datetime.now()
        profile.trait_vector.updated_at = datetime.now()

        profile.last_update_source = "manual_override"
        profile.last_update_trigger_conversation_id = None

        self.save_profile(profile)
        return profile

    def rollback_profile(self, user_id: str, steps: int = 1) -> Optional[UserProfile]:
        if steps <= 0:
            return self.get_profile(user_id)

        current = self.get_profile(user_id)
        if current is None:
            return None

        history = self.get_version_history(user_id, limit=steps)
        if len(history) < steps:
            return None

        target = history[steps - 1]
        target.version = current.version

        target.last_update_source = "rollback"
        target.last_update_trigger_conversation_id = None

        self._reset_user_tags_from_profile(user_id, target)
        self.save_profile(target)
        return self.get_profile(user_id)

    def rollback_profile_to_version(
        self,
        user_id: str,
        target_version: int,
        *,
        search_limit: int = 100,
    ) -> Optional[UserProfile]:
        if target_version <= 0:
            return None

        current = self.get_profile(user_id)
        if current is None:
            return None
        if current.version == target_version:
            return current

        history = self.get_version_history(user_id, limit=search_limit)
        target: UserProfile | None = None
        for p in history:
            if p.version == target_version:
                target = p
                break

        if target is None:
            return None

        target.version = current.version

        target.last_update_source = "rollback"
        target.last_update_trigger_conversation_id = None
        self._reset_user_tags_from_profile(user_id, target)
        self.save_profile(target)
        return self.get_profile(user_id)

    def _reset_user_tags_from_profile(self, user_id: str, profile: UserProfile) -> None:
        self._tag_manager.clear_user_tags(user_id)

        explicit = profile.explicit
        if explicit.role:
            self._tag_manager.create_tag(
                user_id,
                ExplicitTag(category="role", name="role", value=list(explicit.role)),
            )
        if explicit.style:
            self._tag_manager.create_tag(
                user_id,
                ExplicitTag(category="style", name="style", value=list(explicit.style)),
            )
        if explicit.forbidden:
            self._tag_manager.create_tag(
                user_id,
                ExplicitTag(category="forbidden", name="forbidden", value=list(explicit.forbidden)),
            )
        if explicit.reference:
            self._tag_manager.create_tag(
                user_id,
                ExplicitTag(category="reference", name="reference", value=list(explicit.reference)),
            )
        if explicit.age is not None:
            self._tag_manager.create_tag(
                user_id,
                ExplicitTag(category="age", name="age", value=explicit.age),
            )
        if explicit.gender is not None:
            self._tag_manager.create_tag(
                user_id,
                ExplicitTag(category="gender", name="gender", value=explicit.gender),
            )

        for full_key, value in (explicit.custom_tags or {}).items():
            category = "custom"
            name = str(full_key)
            if "/" in str(full_key):
                category, name = str(full_key).rsplit("/", 1)
            self._tag_manager.create_tag(
                user_id,
                ExplicitTag(category=str(category), name=str(name), value=value),
            )
    
    def get_tag_hierarchy(self, user_id: str) -> dict:
        """获取标签层级结构。
        
        Requirement 1.5: 支持层级标签类别组织
        
        Args:
            user_id: 用户ID
            
        Returns:
            层级结构字典
        """
        return self._tag_manager.get_tag_hierarchy(user_id)
    
    def _sync_tags_to_profile(self, user_id: str) -> None:
        """将标签管理器中的标签同步到用户画像。"""
        profile = self.get_or_create_profile(user_id)
        tags = self._tag_manager.list_tags(user_id)
        
        # 按类别分组标签
        role_tags: list[str] = []
        style_tags: list[str] = []
        forbidden_tags: list[str] = []
        reference_tags: list[str] = []
        custom_tags: dict[str, Any] = {}
        age_value: Optional[int] = None
        gender_value: Optional[str] = None
        
        for tag in tags:
            category_lower = tag.category.lower()
            if category_lower == "role" or category_lower.endswith("/role"):
                if isinstance(tag.value, list):
                    role_tags.extend(tag.value)
                else:
                    role_tags.append(str(tag.value))
            elif category_lower == "style" or category_lower.endswith("/style"):
                if isinstance(tag.value, list):
                    style_tags.extend(tag.value)
                else:
                    style_tags.append(str(tag.value))
            elif category_lower == "forbidden" or category_lower.endswith("/forbidden"):
                if isinstance(tag.value, list):
                    forbidden_tags.extend(tag.value)
                else:
                    forbidden_tags.append(str(tag.value))
            elif category_lower == "reference" or category_lower.endswith("/reference"):
                if isinstance(tag.value, list):
                    reference_tags.extend(tag.value)
                else:
                    reference_tags.append(str(tag.value))
            elif category_lower == "intimacy":
                try:
                    profile.explicit.intimacy = float(tag.value)
                except (ValueError, TypeError):
                    pass
            elif category_lower == "age":
                try:
                    age_value = int(tag.value)
                except (ValueError, TypeError):
                    age_value = None
            elif category_lower == "gender":
                gender_value = str(tag.value)
            else:
                # 存储为自定义标签
                custom_tags[tag.full_key] = tag.value
        
        # 更新画像的显式层
        if role_tags:
            profile.explicit.role = role_tags
        if style_tags:
            profile.explicit.style = style_tags
        if forbidden_tags:
            profile.explicit.forbidden = forbidden_tags
        if reference_tags:
            profile.explicit.reference = reference_tags
        if age_value is not None:
            profile.explicit.age = age_value
        if gender_value is not None:
            profile.explicit.gender = gender_value
        if custom_tags:
            profile.explicit.custom_tags.update(custom_tags)
        
        profile.explicit.updated_at = datetime.now()
        self.save_profile(profile)
    
    # ==================== 隐式偏好学习 (Requirements 2.1-2.5) ====================
    
    def learn_from_behavior(
        self,
        user_id: str,
        data: BehaviorData,
    ) -> list[LearnedPreference]:
        """从行为数据学习偏好。
        
        Requirement 2.1: 从结构化行为数据提取隐式偏好
        
        Args:
            user_id: 用户ID
            data: 行为数据
            
        Returns:
            学习到的偏好列表
        """
        # 从数据中学习偏好
        learned = self._preference_learner.learn_from_structured(user_id, data)
        
        if learned:
            # 与现有偏好合并
            self._preference_learner.update_user_preferences(user_id, learned)
            
            # 同步到用户画像
            self._sync_preferences_to_profile(user_id)
        
        return learned
    
    def learn_from_response_clusters(
        self,
        user_id: str,
        cluster_features: ResponseClusterFeatures,
    ) -> list[LearnedPreference]:
        """从 AI 回复聚类特征学习偏好。
        
        Args:
            user_id: 用户ID
            cluster_features: LLM 生成的聚类特征
            
        Returns:
            学习到的偏好列表
        """
        learned = self._preference_learner.learn_from_response_clusters(
            user_id, cluster_features
        )
        
        if learned:
            self._preference_learner.update_user_preferences(user_id, learned)
            self._sync_preferences_to_profile(user_id)
        
        return learned
    
    def learn_from_user_input(
        self,
        user_id: str,
        preferences: list[UserInputPreference],
    ) -> list[LearnedPreference]:
        """从用户直接输入学习偏好。
        
        用户直接输入的偏好具有最高置信度。
        
        Args:
            user_id: 用户ID
            preferences: 用户输入的偏好列表
            
        Returns:
            学习到的偏好列表
        """
        learned = self._preference_learner.learn_from_user_input(user_id, preferences)
        
        if learned:
            self._preference_learner.update_user_preferences(user_id, learned)
            self._sync_preferences_to_profile(user_id)
        
        return learned
    
    def update_from_signals(
        self,
        user_id: str,
        signals: BehaviorSignals,
    ) -> UserProfile:
        """根据行为信号更新画像。
        
        Args:
            user_id: 用户ID
            signals: 行为信号
            
        Returns:
            更新后的画像
        """
        profile = self.get_or_create_profile(user_id)
        profile.update_behavioral_from_signals(signals)
        self.save_profile(profile)
        return profile
    
    def get_learned_preferences(self, user_id: str) -> list[LearnedPreference]:
        """获取用户的所有学习偏好。
        
        Args:
            user_id: 用户ID
            
        Returns:
            偏好列表
        """
        return self._preference_learner.get_user_preferences(user_id)
    
    def _sync_preferences_to_profile(self, user_id: str) -> None:
        """将学习到的偏好同步到用户画像。"""
        profile = self.get_or_create_profile(user_id)
        preferences = self._preference_learner.get_user_preferences(user_id)
        
        # 更新行为偏好
        for pref in preferences:
            behavioral_pref = pref.to_behavioral_preference()
            
            # 检查是否是预定义偏好
            if hasattr(profile.behavioral, pref.key):
                existing = getattr(profile.behavioral, pref.key)
                if isinstance(existing, BehavioralPreference):
                    # 更新现有偏好
                    existing.value = behavioral_pref.value
                    existing.lower_bound = behavioral_pref.lower_bound
                    existing.upper_bound = behavioral_pref.upper_bound
                    existing.sample_count = behavioral_pref.sample_count
                    existing.evidence = behavioral_pref.evidence
                    existing.updated_at = datetime.now()
            else:
                # 添加到自定义偏好
                profile.behavioral.custom_preferences[pref.key] = behavioral_pref
        
        profile.behavioral.updated_at = datetime.now()
        self.save_profile(profile)
    
    # ==================== 画像合并与视图 (Requirement 3.3) ====================
    
    def get_merged_view(
        self,
        user_id: str,
        context: Optional[SessionState] = None,
    ) -> Optional[MergedProfileView]:
        """获取合并后的画像视图。
        
        Requirement 3.3: 维护持久基础画像和瞬时上下文覆盖层
        
        Args:
            user_id: 用户ID
            context: 可选的上下文状态
            
        Returns:
            合并后的画像视图，画像不存在则返回 None
        """
        profile = self.get_profile(user_id)
        if profile is None:
            return None
        
        return self._profile_merger.merge(profile, context)
    
    def update_session_state(
        self,
        user_id: str,
        session_state: SessionState,
    ) -> UserProfile:
        """更新用户的会话状态。
        
        Args:
            user_id: 用户ID
            session_state: 新的会话状态
            
        Returns:
            更新后的画像
        """
        profile = self.get_or_create_profile(user_id)
        profile.session_state = session_state
        self.save_profile(profile)
        return profile
    
    def clear_session_state(self, user_id: str) -> Optional[UserProfile]:
        """清除用户的会话状态。
        
        Args:
            user_id: 用户ID
            
        Returns:
            更新后的画像，画像不存在则返回 None
        """
        profile = self.get_profile(user_id)
        if profile is None:
            return None
        
        profile.session_state = None
        self.save_profile(profile)
        return profile
    
    def get_base_profile(self, user_id: str) -> Optional[BaseProfile]:
        """获取基础画像（不含上下文层）。
        
        Args:
            user_id: 用户ID
            
        Returns:
            基础画像，画像不存在则返回 None
        """
        profile = self.get_profile(user_id)
        if profile is None:
            return None
        
        return self._profile_merger.extract_base_profile(profile)
    
    def detect_conflicts(self, user_id: str) -> list[dict[str, Any]]:
        """检测画像中的潜在冲突。
        
        Requirement 2.5: 显式标签优先于隐式偏好
        
        Args:
            user_id: 用户ID
            
        Returns:
            冲突列表
        """
        profile = self.get_profile(user_id)
        if profile is None:
            return []
        
        return self._profile_merger.detect_conflicts(profile)
    
    # ==================== 实时更新 ====================
    
    def apply_element_update(
        self,
        user_id: str,
        element: ProfileElement,
    ) -> UserProfile:
        """应用单个画像元素更新。
        
        Args:
            user_id: 用户ID
            element: 要更新的元素
            
        Returns:
            更新后的画像
        """
        return self._updater.apply_update(user_id, element)
    
    def apply_batch_update(
        self,
        user_id: str,
        elements: list[ProfileElement],
    ) -> UserProfile:
        """批量更新画像元素。
        
        Args:
            user_id: 用户ID
            elements: 要更新的元素列表
            
        Returns:
            更新后的画像
        """
        return self._updater.apply_batch(user_id, elements)
    
    def register_update_handler(
        self,
        handler: Callable[[UpdateEvent], None],
    ) -> None:
        """注册更新事件处理器。
        
        Args:
            handler: 事件处理回调函数
        """
        self._updater.register_event_handler(handler)
    
    def unregister_update_handler(
        self,
        handler: Callable[[UpdateEvent], None],
    ) -> None:
        """取消注册更新事件处理器。
        
        Args:
            handler: 要移除的处理器
        """
        self._updater.unregister_event_handler(handler)
    
    # ==================== 序列化输出 ====================
    
    def serialize_to_prompt(
        self,
        user_id: str,
        max_tokens: int = 500,
        language: str = "zh",
    ) -> Optional[str]:
        """序列化画像为 Prompt 格式。
        
        Args:
            user_id: 用户ID
            max_tokens: 最大 token 数
            language: 输出语言
            
        Returns:
            Prompt 格式字符串，画像不存在则返回 None
        """
        profile = self.get_profile(user_id)
        if profile is None:
            return None
        
        return self._serializer.to_prompt(profile, max_tokens, language=language)
    
    def serialize_to_tool(
        self,
        user_id: str,
        include_confidence: bool = False,
    ) -> Optional[dict]:
        """序列化画像为 Tool 格式。
        
        Args:
            user_id: 用户ID
            include_confidence: 是否包含置信度
            
        Returns:
            Tool 格式字典，画像不存在则返回 None
        """
        profile = self.get_profile(user_id)
        if profile is None:
            return None
        
        return self._serializer.to_tool_schema(profile, include_confidence)
    
    def serialize_to_memory(
        self,
        user_id: str,
        max_tokens: Optional[int] = None,
        language: str = "zh",
    ) -> Optional[dict]:
        """序列化画像为 Memory 格式。
        
        Args:
            user_id: 用户ID
            max_tokens: 最大 token 数
            language: 输出语言
            
        Returns:
            Memory 格式字典，画像不存在则返回 None
        """
        profile = self.get_profile(user_id)
        if profile is None:
            return None
        
        return self._serializer.to_memory_format(profile, max_tokens, language)
    
    def serialize(
        self,
        user_id: str,
        config: SerializationConfig,
    ) -> Optional[str | dict]:
        """使用配置序列化画像。
        
        Args:
            user_id: 用户ID
            config: 序列化配置
            
        Returns:
            序列化结果，画像不存在则返回 None
        """
        profile = self.get_profile(user_id)
        if profile is None:
            return None
        
        return self._serializer.serialize(profile, config)
    
    # ==================== 可解释性 ====================
    
    def explain_element(
        self,
        user_id: str,
        element_key: str,
    ) -> Optional[Explanation]:
        """解释单个画像元素。
        
        Args:
            user_id: 用户ID
            element_key: 元素键
            
        Returns:
            解释对象，元素不存在则返回 None
        """
        profile = self.get_profile(user_id)
        if profile is None:
            return None
        
        elements = profile.get_all_elements()
        if element_key not in elements:
            return None
        
        return self._explanation_generator.explain_element(elements[element_key])
    
    def explain_profile(self, user_id: str) -> Optional[dict[str, Explanation]]:
        """解释整个画像。
        
        Args:
            user_id: 用户ID
            
        Returns:
            解释字典，画像不存在则返回 None
        """
        profile = self.get_profile(user_id)
        if profile is None:
            return None
        
        return self._explanation_generator.explain_profile(profile)
    
    def get_provenance(
        self,
        user_id: str,
        element_key: str,
    ) -> Optional[dict[str, Any]]:
        """获取元素的数据溯源信息。
        
        Args:
            user_id: 用户ID
            element_key: 元素键
            
        Returns:
            溯源信息字典，元素不存在则返回 None
        """
        profile = self.get_profile(user_id)
        if profile is None:
            return None
        
        elements = profile.get_all_elements()
        if element_key not in elements:
            return None
        
        return self._explanation_generator.get_provenance(elements[element_key])
    
    # ==================== 版本历史 ====================
    
    def get_version_history(
        self,
        user_id: str,
        limit: int = 10,
    ) -> list[UserProfile]:
        """获取画像版本历史。
        
        Args:
            user_id: 用户ID
            limit: 最大返回数量
            
        Returns:
            版本历史列表（最新在前）
        """
        return self._store.get_version_history(user_id, limit)
    
    # ==================== 查询 ====================
    
    def query_profiles(self, filters: dict[str, Any]) -> list[UserProfile]:
        """查询画像。
        
        支持的过滤条件：
        - user_id: 精确匹配用户ID
        - tag_category: 匹配包含指定标签类别的画像
        - preference_type: 匹配包含指定偏好类型的画像
        - has_session: 匹配有/无会话状态的画像
        
        Args:
            filters: 过滤条件字典
            
        Returns:
            匹配的画像列表
        """
        return self._store.query(filters)
    
    # ==================== 便捷方法 ====================
    
    def quick_setup_profile(
        self,
        user_id: str,
        role: Optional[list[str]] = None,
        style: Optional[list[str]] = None,
        forbidden: Optional[list[str]] = None,
        age: Optional[int] = None,
        gender: Optional[str] = None,
        intimacy: float = 50.0,
    ) -> UserProfile:
        """快速设置用户画像的显式标签。
        
        Args:
            user_id: 用户ID
            role: 角色人设标签
            style: 回复风格标签
            forbidden: 禁止事项标签
            age: 年龄（数字）
            gender: 性别（male/female/unknown）
            intimacy: 亲密度
            
        Returns:
            设置后的画像
        """
        if role is not None:
            role = normalize_explicit_tag_codes(role)
        if style is not None:
            style = normalize_explicit_tag_codes(style)
        if forbidden is not None:
            forbidden = normalize_explicit_tag_codes(forbidden)
        if age is not None:
            validate_explicit_tag_value("age", age)
        if gender is not None:
            validate_explicit_tag_value("gender", gender)
        profile = self.get_or_create_profile(user_id)
        
        if role is not None:
            profile.explicit.role = role
        if style is not None:
            profile.explicit.style = style
        if forbidden is not None:
            profile.explicit.forbidden = forbidden
        if age is not None:
            profile.explicit.age = age
        if gender is not None:
            profile.explicit.gender = gender
        profile.explicit.intimacy = intimacy
        profile.explicit.updated_at = datetime.now()
        
        self.save_profile(profile)
        self._reset_user_tags_from_profile(user_id, profile)
        return profile
    
    def get_profile_summary(self, user_id: str) -> Optional[dict[str, Any]]:
        """获取画像摘要信息。
        
        Args:
            user_id: 用户ID
            
        Returns:
            摘要字典，画像不存在则返回 None
        """
        profile = self.get_profile(user_id)
        if profile is None:
            return None
        
        return {
            "user_id": profile.user_id,
            "version": profile.version,
            "explicit_tags_count": len(profile.explicit.role) + len(profile.explicit.style) + len(profile.explicit.forbidden),
            "custom_tags_count": len(profile.explicit.custom_tags),
            "has_session": profile.session_state is not None,
            "created_at": profile.created_at.isoformat(),
            "updated_at": profile.updated_at.isoformat(),
        }

