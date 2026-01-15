"""Explanation Generator for User Profile Service.

生成画像数据的可解释性说明，支持：
- 单个元素解释
- 完整画像解释
- 数据溯源信息

Requirements: 7.1, 7.3, 7.4
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from .models import ProfileElement, ProfileLayer, UserProfile


@dataclass
class Explanation:
    """画像元素的解释说明。
    
    包含来源类型、来源描述、证据摘要、置信度解释和人类可读文本。
    """
    element_key: str
    source_type: ProfileLayer
    source_description: str
    evidence_summary: str
    confidence_explanation: str
    human_readable: str


class ExplanationGenerator:
    """生成画像数据的可解释性说明。
    
    提供三个核心方法：
    - explain_element: 解释单个画像元素
    - explain_profile: 解释整个画像
    - get_provenance: 获取数据溯源信息
    """
    
    # 层级描述映射
    LAYER_DESCRIPTIONS = {
        ProfileLayer.EXPLICIT: "用户显式定义",
        ProfileLayer.IMPLICIT: "从行为数据学习推断",
        ProfileLayer.CONTEXTUAL: "从当前对话上下文派生",
    }
    
    # 置信度等级描述
    CONFIDENCE_LEVELS = [
        (0.9, "非常高", "该信息具有很高的可信度"),
        (0.7, "较高", "该信息可信度较高"),
        (0.5, "中等", "该信息具有中等可信度，可能需要更多数据验证"),
        (0.3, "较低", "该信息可信度较低，建议用户确认"),
        (0.0, "低", "该信息可信度较低，仅供参考"),
    ]
    
    def explain_element(self, element: ProfileElement) -> Explanation:
        """解释单个画像元素。
        
        Args:
            element: 要解释的画像元素
            
        Returns:
            Explanation: 包含完整解释信息的对象
        """
        # 获取来源类型描述
        source_type = element.layer
        source_description = self._get_source_description(element)
        
        # 生成证据摘要
        evidence_summary = self._generate_evidence_summary(element)
        
        # 生成置信度解释
        confidence_explanation = self._generate_confidence_explanation(element.confidence)
        
        # 生成人类可读解释
        human_readable = self._generate_human_readable(element)
        
        return Explanation(
            element_key=element.key,
            source_type=source_type,
            source_description=source_description,
            evidence_summary=evidence_summary,
            confidence_explanation=confidence_explanation,
            human_readable=human_readable,
        )
    
    def explain_profile(self, profile: UserProfile) -> dict[str, Explanation]:
        """解释整个画像。
        
        Args:
            profile: 用户画像
            
        Returns:
            dict[str, Explanation]: 键为元素key，值为对应的解释
        """
        explanations = {}
        all_elements = profile.get_all_elements()
        
        for key, element in all_elements.items():
            explanations[key] = self.explain_element(element)
        
        return explanations
    
    def get_provenance(self, element: ProfileElement) -> dict[str, Any]:
        """获取数据溯源信息。
        
        Args:
            element: 画像元素
            
        Returns:
            dict: 包含完整溯源信息的字典
        """
        return {
            "element_key": element.key,
            "layer": element.layer.value,
            "layer_description": self.LAYER_DESCRIPTIONS.get(
                element.layer, "未知来源"
            ),
            "source": element.source,
            "evidence": element.evidence,
            "confidence": element.confidence,
            "created_at": element.created_at.isoformat(),
            "updated_at": element.updated_at.isoformat(),
            "provenance_type": self._classify_provenance_type(element),
        }
    
    def _get_source_description(self, element: ProfileElement) -> str:
        """获取来源的详细描述。"""
        layer_desc = self.LAYER_DESCRIPTIONS.get(element.layer, "未知来源")
        
        # 根据 source 字段提供更详细的描述
        source = element.source
        if source.startswith("user_explicit"):
            return f"{layer_desc}：用户主动设置的偏好或标签"
        elif source.startswith("behavioral:"):
            method = source.split(":", 1)[1] if ":" in source else "unknown"
            return f"{layer_desc}：通过 {method} 方法从用户行为中学习"
        elif source.startswith("session"):
            return f"{layer_desc}：从当前会话对话内容推断"
        else:
            return f"{layer_desc}：来源为 {source}"
    
    def _generate_evidence_summary(self, element: ProfileElement) -> str:
        """生成证据摘要。"""
        if not element.evidence:
            if element.layer == ProfileLayer.EXPLICIT:
                return "用户直接定义，无需额外证据"
            return "暂无记录的支撑证据"
        
        # 限制证据数量，生成摘要
        evidence_list = element.evidence[:5]  # 最多显示5条
        total_count = len(element.evidence)
        
        if total_count == 1:
            return f"基于以下证据：{evidence_list[0]}"
        elif total_count <= 5:
            evidence_text = "；".join(evidence_list)
            return f"基于 {total_count} 条证据：{evidence_text}"
        else:
            evidence_text = "；".join(evidence_list)
            return f"基于 {total_count} 条证据（显示前5条）：{evidence_text}"
    
    def _generate_confidence_explanation(self, confidence: float) -> str:
        """生成置信度解释。"""
        for threshold, level, description in self.CONFIDENCE_LEVELS:
            if confidence >= threshold:
                return f"置信度{level}（{confidence:.0%}）：{description}"
        
        # 默认返回
        return f"置信度：{confidence:.0%}"
    
    def _generate_human_readable(self, element: ProfileElement) -> str:
        """生成人类可读的完整解释。"""
        # 获取各部分信息
        layer_desc = self.LAYER_DESCRIPTIONS.get(element.layer, "未知来源")
        source_desc = self._get_source_description(element)
        
        # 格式化值
        value_str = self._format_value(element.value)
        
        # 构建人类可读文本
        parts = [
            f"【{element.key}】的值为 {value_str}。",
            f"来源：{source_desc}。",
        ]
        
        # 添加证据信息
        if element.evidence:
            if len(element.evidence) == 1:
                parts.append(f"依据：{element.evidence[0]}。")
            else:
                parts.append(f"依据：共 {len(element.evidence)} 条证据支撑。")
        
        # 添加置信度信息
        confidence_desc = self._generate_confidence_explanation(element.confidence)
        parts.append(confidence_desc)
        
        return " ".join(parts)
    
    def _format_value(self, value: Any) -> str:
        """格式化值为可读字符串。"""
        if isinstance(value, list):
            if not value:
                return "空列表"
            if len(value) <= 3:
                return "、".join(str(v) for v in value)
            return f"{value[0]}、{value[1]} 等 {len(value)} 项"
        elif isinstance(value, dict):
            if not value:
                return "空字典"
            return f"包含 {len(value)} 个键值对"
        elif isinstance(value, bool):
            return "是" if value else "否"
        elif isinstance(value, float):
            return f"{value:.2f}"
        else:
            return str(value)
    
    def _classify_provenance_type(self, element: ProfileElement) -> str:
        """分类溯源类型。"""
        if element.layer == ProfileLayer.EXPLICIT:
            return "explicit_input"
        elif element.layer == ProfileLayer.IMPLICIT:
            return "learned_inference"
        elif element.layer == ProfileLayer.CONTEXTUAL:
            return "context_derivation"
        else:
            return "unknown"
