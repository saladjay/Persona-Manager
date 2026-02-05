"""User Profile Service - 用户画像微服务

基于结构化与非结构化数据的用户画像服务，支持：
- 显式标签（用户定义，权重最高）
- 行为偏好（历史学习，带探索/利用更新）
- 会话状态（瞬时画像，上下文敏感）
- LLM/VLM 友好输出（Prompt/Tool/Memory）
"""

__version__ = "0.1.0"

from .models import (
    # 枚举类型
    ProfileLayer,
    InteractionMode,
    UrgencyLevel,
    ConfidenceLevel,
    
    # 场景相关枚举
    ScenarioRiskLevel,
    SafeStrategy,
    BalancedStrategy,
    RiskyStrategy,
    RecoveryStrategy,
    NegativePattern,
    
    # 基础元素
    ProfileElement,
    
    # 显式标签层
    ExplicitTags,
    
    # 行为偏好层
    BehavioralPreference,
    BehavioralTraits,
    
    # 场景分析
    ScenarioAnalysis,
    
    # 会话状态层
    SessionState,
    
    # 行为信号
    BehaviorSignals,

    # Trait Vector（Stage3）
    TraitState,
    TraitVector,
    
    # 完整画像
    UserProfile,
    MultiProfileUser,
    
    # 兼容别名
    ExplicitTag,
    LearnedPreference,
    ContextualOverlay,
)

from .tag_manager import (
    ExplicitTag as ExplicitTagModel,
    ExplicitTagManager,
)

from .preference_learner import (
    PreferenceSource,
    BehaviorData,
    ResponseClusterFeatures,
    UserInputPreference,
    LearnedPreference as LearnedPreferenceModel,
    PreferenceLearner,
)

from .profile_merger import (
    MergedProfileView,
    BaseProfile,
    ProfileMerger,
)

from .serializer import (
    OutputFormat,
    SerializationConfig,
    ProfileSerializer,
)

from .explanation import (
    Explanation,
    ExplanationGenerator,
)

from .store import (
    ProfileStore,
    InMemoryProfileStore,
    ProfileStoreError,
    ProfileNotFoundError,
    StorageConnectionError,
    ConcurrencyConflictError,
    ValidationError,
)

from .updater import (
    UpdateType,
    UpdateEvent,
    ProfileUpdater,
)

from .manager import ProfileManager

from .trait_schema import (
    SCHEMA_VERSION,
    GLOBAL_RULES,
    TRAIT_DIMENSIONS,
    TRAITS,
    STANDARD_TRAITS,
    TRAIT_SCHEMA,
)

from .policy import (
    PolicyResult,
    discretize,
    load_rule_table,
    compile_trait_vector_to_policy,
    format_policy_instructions,
)

from .context_analyzer import (
    ConversationMessage,
    ConversationContext,
    ContextualOverlay as ContextualOverlayModel,
    PersistentInsight,
    ContextAnalyzer,
)

from .api import (
    # 错误类型
    APIErrorCode,
    ErrorResponse,
    APIError,
    
    # 响应类型
    APIResponse,
    
    # API 类
    ProfileAPI,
    TagAPI,
    ContextAPI,
    UserProfileAPI,
    
    # 辅助函数
    handle_api_error,
    create_api,
)

from .config import (
    ExplicitTagInfo,
    ExplicitTagsConfig,
    ExplicitTagValidationError,
    load_explicit_tags_config,
    get_explicit_tags,
    get_explicit_tag_codes,
    get_explicit_tag_detail,
    get_explicit_tag_details,
    get_age_segment_code,
    get_age_segment_label,
    validate_explicit_tag_codes,
    normalize_explicit_tag_codes,
    validate_explicit_tag_value,
)

__all__ = [
    # 枚举
    "ProfileLayer",
    "InteractionMode",
    "UrgencyLevel",
    "ConfidenceLevel",
    
    # 场景枚举
    "ScenarioRiskLevel",
    "SafeStrategy",
    "BalancedStrategy",
    "RiskyStrategy",
    "RecoveryStrategy",
    "NegativePattern",
    
    # 基础
    "ProfileElement",
    
    # 三层画像
    "ExplicitTags",
    "BehavioralPreference",
    "BehavioralTraits",
    "ScenarioAnalysis",
    "SessionState",
    
    # 信号
    "BehaviorSignals",

    # Trait Vector
    "TraitState",
    "TraitVector",
    
    # 画像
    "UserProfile",
    "MultiProfileUser",
    
    # 兼容
    "ExplicitTag",
    "LearnedPreference",
    "ContextualOverlay",
    
    # 标签管理
    "ExplicitTagModel",
    "ExplicitTagManager",
    
    # 偏好学习
    "PreferenceSource",
    "BehaviorData",
    "ResponseClusterFeatures",
    "UserInputPreference",
    "LearnedPreferenceModel",
    "PreferenceLearner",
    
    # 画像合并
    "MergedProfileView",
    "BaseProfile",
    "ProfileMerger",
    
    # 序列化
    "OutputFormat",
    "SerializationConfig",
    "ProfileSerializer",
    
    # 可解释性
    "Explanation",
    "ExplanationGenerator",
    
    # 存储层
    "ProfileStore",
    "InMemoryProfileStore",
    "ProfileStoreError",
    "ProfileNotFoundError",
    "StorageConnectionError",
    "ConcurrencyConflictError",
    "ValidationError",
    
    # 实时更新
    "UpdateType",
    "UpdateEvent",
    "ProfileUpdater",
    
    # 统一管理器
    "ProfileManager",

    # Trait schema
    "SCHEMA_VERSION",
    "GLOBAL_RULES",
    "TRAIT_DIMENSIONS",
    "TRAITS",
    "STANDARD_TRAITS",
    "TRAIT_SCHEMA",

    # Policy layer
    "PolicyResult",
    "discretize",
    "load_rule_table",
    "compile_trait_vector_to_policy",
    "format_policy_instructions",
    
    # 上下文分析
    "ConversationMessage",
    "ConversationContext",
    "ContextualOverlayModel",
    "PersistentInsight",
    "ContextAnalyzer",
    
    # API 层
    "APIErrorCode",
    "ErrorResponse",
    "APIError",
    "APIResponse",
    "ProfileAPI",
    "TagAPI",
    "ContextAPI",
    "UserProfileAPI",
    "handle_api_error",
    "create_api",
    # 显式标签配置
    "ExplicitTagInfo",
    "ExplicitTagsConfig",
    "ExplicitTagValidationError",
    "load_explicit_tags_config",
    "get_explicit_tags",
    "get_explicit_tag_codes",
    "get_explicit_tag_detail",
    "get_explicit_tag_details",
    "get_age_segment_code",
    "get_age_segment_label",
    "validate_explicit_tag_codes",
    "normalize_explicit_tag_codes",
    "validate_explicit_tag_value",
]
