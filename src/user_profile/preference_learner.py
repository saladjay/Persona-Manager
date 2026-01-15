"""Preference Learner for User Profile Service.

从用户行为数据中学习隐式偏好，支持：
- 用户直接输入的偏好
- 从用户选择的AI回复聚类特征中学习偏好
- 置信度加权的偏好合并

Requirements: 2.1, 2.3, 2.4
"""

from datetime import datetime
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field

from .models import BehavioralPreference, BehaviorSignals


class PreferenceSource(str, Enum):
    """偏好来源类型。"""
    USER_INPUT = "user_input"           # 用户直接输入
    RESPONSE_CLUSTER = "response_cluster"  # AI回复聚类特征
    BEHAVIOR_SIGNAL = "behavior_signal"    # 行为信号推断
    RULE_BASED = "rule_based"              # 规则提取


class BehaviorData(BaseModel):
    """行为数据模型。
    
    用于传递结构化或非结构化的用户行为数据。
    """
    data_type: str = Field(..., description="数据类型: 'structured' | 'unstructured'")
    content: Any = Field(..., description="行为数据内容")
    timestamp: datetime = Field(default_factory=datetime.now)
    metadata: dict[str, Any] = Field(default_factory=dict, description="附加元数据")

    model_config = {"validate_assignment": True}


class ResponseClusterFeatures(BaseModel):
    """AI回复聚类特征。
    
    由 LLM 分析用户选择的多个AI回复文本后生成的聚类汇总特征。
    特征维度完全由 LLM 动态生成，不预定义。
    
    Example:
        features = ResponseClusterFeatures(
            cluster_id="cluster_001",
            sample_count=15,
            features={
                "formality": 0.7,
                "detail_level": 0.8,
                "humor": 0.3,
                "emoji_usage": 0.1,
                # ... LLM 可以生成任意维度
            },
            description="用户偏好正式、详细的回复风格"
        )
    """
    cluster_id: str = Field(default="", description="聚类ID")
    sample_count: int = Field(default=1, ge=1, description="分析的回复样本数量")
    
    # LLM 生成的特征维度 (key: 特征名, value: 0.0-1.0)
    features: dict[str, float] = Field(
        default_factory=dict, 
        description="LLM 生成的特征维度，值范围 0.0-1.0"
    )
    
    # LLM 生成的描述
    description: Optional[str] = Field(
        default=None, 
        description="LLM 对用户偏好的自然语言描述"
    )
    
    timestamp: datetime = Field(default_factory=datetime.now)

    model_config = {"validate_assignment": True}

    def get_feature(self, key: str, default: float = 0.5) -> float:
        """获取特征值。"""
        return self.features.get(key, default)


class UserInputPreference(BaseModel):
    """用户直接输入的偏好。"""
    key: str = Field(..., min_length=1, description="偏好键")
    value: float = Field(..., ge=0.0, le=1.0, description="偏好值")
    description: Optional[str] = Field(default=None, description="用户描述")
    timestamp: datetime = Field(default_factory=datetime.now)

    model_config = {"validate_assignment": True}


class LearnedPreference(BaseModel):
    """学习到的偏好。
    
    从行为数据中推断出的用户偏好。
    """
    key: str = Field(..., min_length=1, description="偏好标识符")
    value: float = Field(..., ge=0.0, le=1.0, description="偏好值 (0.0-1.0)")
    confidence: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description="置信度 (0.0-1.0)"
    )
    source: PreferenceSource = Field(
        default=PreferenceSource.RULE_BASED,
        description="偏好来源"
    )
    evidence: list[str] = Field(default_factory=list, description="推断依据")
    inference_method: str = Field(default="rule_based", description="推断方法")
    sample_count: int = Field(default=1, ge=1, description="样本数量")
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)

    model_config = {"validate_assignment": True}

    def to_behavioral_preference(self) -> BehavioralPreference:
        """转换为 BehavioralPreference。"""
        return BehavioralPreference(
            key=self.key,
            value=self.value,
            lower_bound=max(0.0, self.value - (1.0 - self.confidence) * 0.5),
            upper_bound=min(1.0, self.value + (1.0 - self.confidence) * 0.5),
            sample_count=self.sample_count,
            evidence=self.evidence,
            inference_method=self.inference_method,
            created_at=self.created_at,
            updated_at=self.updated_at,
        )


class PreferenceLearner:
    """偏好学习器。
    
    从用户行为数据中学习隐式偏好。
    
    Requirements:
    - 2.1: 从结构化行为数据中使用预定义规则提取隐式偏好
    - 2.3: 使用置信度加权方法合并新旧偏好
    - 2.4: 为每个隐式偏好维护置信度分数
    """

    # 预定义的偏好提取规则
    EXTRACTION_RULES: dict[str, dict[str, Any]] = {
        # 消息长度 -> 长回复偏好
        "message_length": {
            "target_key": "long_response_preference",
            "mapping": {
                "short": 0.2,
                "medium": 0.5,
                "long": 0.8,
            },
            "confidence_base": 0.6,
        },
        # 是否要求示例 -> 示例需求
        "asked_for_examples": {
            "target_key": "example_need",
            "mapping": {
                True: 0.8,
                False: 0.3,
            },
            "confidence_base": 0.7,
        },
        # 是否追问原因 -> 深度偏好
        "asked_why": {
            "target_key": "depth_preference",
            "mapping": {
                True: 0.8,
                False: 0.4,
            },
            "confidence_base": 0.7,
        },
        # 响应时间 -> 耐心程度（间接影响结构化需求）
        "response_time_category": {
            "target_key": "structure_need",
            "mapping": {
                "fast": 0.7,    # 快速响应可能偏好结构化
                "normal": 0.5,
                "slow": 0.3,    # 慢响应可能偏好详细段落
            },
            "confidence_base": 0.5,
        },
        # 技术术语使用
        "technical_terms_used": {
            "target_key": "technical_level",
            "mapping": {
                "none": 0.2,
                "some": 0.5,
                "many": 0.8,
            },
            "confidence_base": 0.6,
        },
    }

    def __init__(self) -> None:
        """初始化偏好学习器。"""
        # 存储结构: {user_id: {preference_key: LearnedPreference}}
        self._preferences: dict[str, dict[str, LearnedPreference]] = {}

    def _get_user_preferences(self, user_id: str) -> dict[str, LearnedPreference]:
        """获取用户的偏好字典，不存在则创建。"""
        if user_id not in self._preferences:
            self._preferences[user_id] = {}
        return self._preferences[user_id]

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
        learned: list[LearnedPreference] = []
        now = datetime.now()
        
        for pref in preferences:
            evidence = [f"用户直接输入 at {pref.timestamp.isoformat()}"]
            if pref.description:
                evidence.append(f"用户描述: {pref.description}")
            
            learned_pref = LearnedPreference(
                key=pref.key,
                value=pref.value,
                confidence=1.0,  # 用户输入置信度最高
                source=PreferenceSource.USER_INPUT,
                evidence=evidence,
                inference_method="user_input",
                sample_count=1,
                created_at=now,
                updated_at=now,
            )
            learned.append(learned_pref)
        
        return learned

    def learn_from_response_clusters(
        self,
        user_id: str,
        cluster_features: ResponseClusterFeatures,
    ) -> list[LearnedPreference]:
        """从AI回复聚类特征学习偏好。
        
        基于 LLM 分析用户选择的AI回复生成的聚类特征推断偏好。
        特征维度由 LLM 动态生成，置信度与样本数量相关。
        
        Args:
            user_id: 用户ID
            cluster_features: LLM 生成的AI回复聚类特征
            
        Returns:
            学习到的偏好列表
        """
        learned: list[LearnedPreference] = []
        now = datetime.now()
        
        # 根据样本数量计算置信度
        # 样本越多，置信度越高，但有上限
        base_confidence = min(0.9, 0.5 + 0.05 * cluster_features.sample_count)
        
        # 构建证据
        base_evidence = [
            f"从 {cluster_features.sample_count} 个选择的回复聚类特征推断",
            f"时间: {cluster_features.timestamp.isoformat()}",
        ]
        if cluster_features.cluster_id:
            base_evidence.append(f"聚类ID: {cluster_features.cluster_id}")
        if cluster_features.description:
            base_evidence.append(f"LLM描述: {cluster_features.description}")
        
        # 从 LLM 生成的特征创建偏好
        for key, value in cluster_features.features.items():
            # 确保值在有效范围内
            value = max(0.0, min(1.0, value))
            
            learned_pref = LearnedPreference(
                key=key,
                value=value,
                confidence=base_confidence,
                source=PreferenceSource.RESPONSE_CLUSTER,
                evidence=base_evidence.copy(),
                inference_method="llm_response_clustering",
                sample_count=cluster_features.sample_count,
                created_at=now,
                updated_at=now,
            )
            learned.append(learned_pref)
        
        return learned

    def learn_from_structured(
        self, 
        user_id: str, 
        data: BehaviorData
    ) -> list[LearnedPreference]:
        """从结构化数据学习偏好。
        
        Requirement 2.1: 使用预定义规则从结构化行为数据提取隐式偏好
        
        Args:
            user_id: 用户ID
            data: 结构化行为数据
            
        Returns:
            学习到的偏好列表
        """
        if data.data_type != "structured":
            return []
        
        content = data.content
        if not isinstance(content, dict):
            return []
        
        learned: list[LearnedPreference] = []
        now = datetime.now()
        
        # 应用提取规则
        for signal_key, rule in self.EXTRACTION_RULES.items():
            if signal_key not in content:
                continue
            
            signal_value = content[signal_key]
            mapping = rule["mapping"]
            
            # 查找映射值
            if signal_value in mapping:
                preference_value = mapping[signal_value]
                target_key = rule["target_key"]
                confidence = rule["confidence_base"]
                
                # 根据数据质量调整置信度
                if "quality" in data.metadata:
                    quality = data.metadata["quality"]
                    if quality == "high":
                        confidence = min(1.0, confidence + 0.2)
                    elif quality == "low":
                        confidence = max(0.1, confidence - 0.2)
                
                pref = LearnedPreference(
                    key=target_key,
                    value=preference_value,
                    confidence=confidence,
                    evidence=[
                        f"从 {signal_key}={signal_value} 推断",
                        f"时间: {data.timestamp.isoformat()}",
                    ],
                    inference_method="rule_based",
                    created_at=now,
                    updated_at=now,
                )
                learned.append(pref)
        
        # 处理 BehaviorSignals 格式的数据
        if isinstance(content, dict) and "signals" in content:
            signals_data = content["signals"]
            if isinstance(signals_data, BehaviorSignals):
                learned.extend(self._extract_from_signals(signals_data, now))
            elif isinstance(signals_data, dict):
                # 尝试从字典构建 BehaviorSignals
                try:
                    signals = BehaviorSignals(**signals_data)
                    learned.extend(self._extract_from_signals(signals, now))
                except Exception:
                    pass
        
        return learned

    def _extract_from_signals(
        self, 
        signals: BehaviorSignals, 
        timestamp: datetime
    ) -> list[LearnedPreference]:
        """从 BehaviorSignals 提取偏好。"""
        learned: list[LearnedPreference] = []
        
        if signals.asked_for_examples:
            learned.append(LearnedPreference(
                key="example_need",
                value=0.8,
                confidence=0.7,
                evidence=[f"用户要求示例 at {timestamp.isoformat()}"],
                inference_method="signal_based",
                created_at=timestamp,
                updated_at=timestamp,
            ))
        
        if signals.asked_why:
            learned.append(LearnedPreference(
                key="depth_preference",
                value=0.8,
                confidence=0.7,
                evidence=[f"用户追问原因 at {timestamp.isoformat()}"],
                inference_method="signal_based",
                created_at=timestamp,
                updated_at=timestamp,
            ))
        
        # 消息长度映射
        length_mapping = {"short": 0.2, "medium": 0.5, "long": 0.8}
        if signals.message_length in length_mapping:
            learned.append(LearnedPreference(
                key="long_response_preference",
                value=length_mapping[signals.message_length],
                confidence=0.6,
                evidence=[f"消息长度: {signals.message_length}"],
                inference_method="signal_based",
                created_at=timestamp,
                updated_at=timestamp,
            ))
        
        return learned

    def merge_preferences(
        self,
        existing: list[LearnedPreference],
        new: list[LearnedPreference],
    ) -> list[LearnedPreference]:
        """合并偏好（置信度加权）。
        
        Requirement 2.3: 使用置信度加权方法合并新旧偏好
        Requirement 2.4: 维护置信度分数在 0.0-1.0 范围内
        
        合并公式：
        - merged_value = (existing_value * existing_confidence + new_value * new_confidence) 
                        / (existing_confidence + new_confidence)
        - merged_confidence = min(1.0, (existing_confidence + new_confidence) / 2 + 0.1)
        
        Args:
            existing: 现有偏好列表
            new: 新学习的偏好列表
            
        Returns:
            合并后的偏好列表
        """
        # 构建现有偏好的字典
        existing_map: dict[str, LearnedPreference] = {
            pref.key: pref for pref in existing
        }
        
        # 处理新偏好
        for new_pref in new:
            if new_pref.key in existing_map:
                # 合并同键偏好
                old_pref = existing_map[new_pref.key]
                merged = self._merge_single_preference(old_pref, new_pref)
                existing_map[new_pref.key] = merged
            else:
                # 添加新偏好
                existing_map[new_pref.key] = new_pref
        
        return list(existing_map.values())

    def _merge_single_preference(
        self,
        existing: LearnedPreference,
        new: LearnedPreference,
    ) -> LearnedPreference:
        """合并单个偏好。
        
        使用置信度加权平均合并值，并更新置信度。
        用户输入的偏好优先级最高。
        """
        # 如果新偏好是用户直接输入，直接覆盖
        if new.source == PreferenceSource.USER_INPUT:
            return LearnedPreference(
                key=new.key,
                value=new.value,
                confidence=1.0,
                source=PreferenceSource.USER_INPUT,
                evidence=new.evidence + [f"覆盖旧值: {existing.value:.2f}"],
                inference_method="user_input",
                sample_count=new.sample_count,
                created_at=existing.created_at,
                updated_at=datetime.now(),
            )
        
        # 如果现有偏好是用户输入，保持不变（除非新的也是用户输入）
        if existing.source == PreferenceSource.USER_INPUT:
            return existing
        
        # 置信度加权平均
        total_confidence = existing.confidence + new.confidence
        if total_confidence == 0:
            merged_value = (existing.value + new.value) / 2
        else:
            merged_value = (
                existing.value * existing.confidence + 
                new.value * new.confidence
            ) / total_confidence
        
        # 确保值在有效范围内
        merged_value = max(0.0, min(1.0, merged_value))
        
        # 更新置信度：取平均并略微增加（因为有更多证据）
        merged_confidence = min(1.0, (existing.confidence + new.confidence) / 2 + 0.1)
        
        # 合并样本数量
        merged_sample_count = existing.sample_count + new.sample_count
        
        # 合并证据
        merged_evidence = existing.evidence.copy()
        for ev in new.evidence:
            if ev not in merged_evidence:
                merged_evidence.append(ev)
        # 限制证据数量
        merged_evidence = merged_evidence[-10:]
        
        # 确定来源（优先保留聚类来源）
        merged_source = (
            PreferenceSource.RESPONSE_CLUSTER 
            if new.source == PreferenceSource.RESPONSE_CLUSTER 
            else existing.source
        )
        
        now = datetime.now()
        return LearnedPreference(
            key=existing.key,
            value=merged_value,
            confidence=merged_confidence,
            source=merged_source,
            evidence=merged_evidence,
            inference_method=f"merged:{existing.inference_method}+{new.inference_method}",
            sample_count=merged_sample_count,
            created_at=existing.created_at,
            updated_at=now,
        )

    def get_user_preferences(self, user_id: str) -> list[LearnedPreference]:
        """获取用户的所有学习偏好。
        
        Args:
            user_id: 用户ID
            
        Returns:
            偏好列表
        """
        return list(self._get_user_preferences(user_id).values())

    def update_user_preferences(
        self,
        user_id: str,
        new_preferences: list[LearnedPreference],
    ) -> list[LearnedPreference]:
        """更新用户偏好（与现有偏好合并）。
        
        Args:
            user_id: 用户ID
            new_preferences: 新学习的偏好
            
        Returns:
            合并后的偏好列表
        """
        existing = self.get_user_preferences(user_id)
        merged = self.merge_preferences(existing, new_preferences)
        
        # 更新存储
        user_prefs = self._get_user_preferences(user_id)
        for pref in merged:
            user_prefs[pref.key] = pref
        
        return merged

    def clear_user_preferences(self, user_id: str) -> None:
        """清除用户的所有偏好。
        
        Args:
            user_id: 用户ID
        """
        if user_id in self._preferences:
            self._preferences[user_id] = {}
