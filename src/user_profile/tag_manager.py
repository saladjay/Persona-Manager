"""Explicit Tag Manager for User Profile Service.

管理用户显式定义的标签，支持：
- 标签的 CRUD 操作
- 层级类别组织（如 "preference/food/cuisine"）
- 标签元数据管理

Requirements: 1.1, 1.2, 1.3, 1.4, 1.5
"""

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field


class ExplicitTag(BaseModel):
    """显式标签数据模型。
    
    支持层级类别（如 "preference/food/cuisine"）。
    """
    category: str = Field(..., min_length=1, description="标签类别，支持层级如 'preference/food'")
    name: str = Field(..., min_length=1, description="标签名称")
    value: Any = Field(..., description="标签值")
    metadata: dict[str, Any] = Field(default_factory=dict, description="标签元数据")
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)

    model_config = {"validate_assignment": True}

    @property
    def full_key(self) -> str:
        """获取完整的标签键（category/name）。"""
        return f"{self.category}/{self.name}"

    def get_category_parts(self) -> list[str]:
        """获取类别的层级部分。"""
        return self.category.split("/")


class ExplicitTagManager:
    """显式标签管理器。
    
    管理用户显式定义的标签，支持 CRUD 操作和层级类别组织。
    
    Requirements:
    - 1.1: 创建标签时存储 category, value, timestamp
    - 1.2: 更新标签时更新 value 和 modification timestamp
    - 1.3: 删除标签时从用户画像中移除
    - 1.4: 查询时返回所有标签及其元数据
    - 1.5: 支持层级标签类别组织
    """

    def __init__(self) -> None:
        """初始化标签管理器。"""
        # 存储结构: {user_id: {full_key: ExplicitTag}}
        self._tags: dict[str, dict[str, ExplicitTag]] = {}

    def _get_user_tags(self, user_id: str) -> dict[str, ExplicitTag]:
        """获取用户的标签字典，不存在则创建。"""
        if user_id not in self._tags:
            self._tags[user_id] = {}
        return self._tags[user_id]

    def create_tag(self, user_id: str, tag: ExplicitTag) -> ExplicitTag:
        """创建显式标签。
        
        Requirement 1.1: 存储标签的 category, value, timestamp
        
        Args:
            user_id: 用户ID
            tag: 要创建的标签
            
        Returns:
            创建的标签（带时间戳）
        """
        user_tags = self._get_user_tags(user_id)
        full_key = tag.full_key
        
        # 设置创建时间
        now = datetime.now()
        tag.created_at = now
        tag.updated_at = now
        
        user_tags[full_key] = tag
        return tag

    def update_tag(
        self, 
        user_id: str, 
        category: str, 
        name: str, 
        value: Any,
        metadata: Optional[dict[str, Any]] = None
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
            更新后的标签，如果标签不存在则返回 None
        """
        user_tags = self._get_user_tags(user_id)
        full_key = f"{category}/{name}"
        
        if full_key not in user_tags:
            return None
        
        tag = user_tags[full_key]
        tag.value = value
        tag.updated_at = datetime.now()
        
        if metadata is not None:
            tag.metadata = metadata
        
        return tag

    def delete_tag(self, user_id: str, category: str, name: str) -> bool:
        """删除显式标签。
        
        Requirement 1.3: 从用户画像中移除标签
        
        Args:
            user_id: 用户ID
            category: 标签类别
            name: 标签名称
            
        Returns:
            是否成功删除（标签存在则为 True）
        """
        user_tags = self._get_user_tags(user_id)
        full_key = f"{category}/{name}"
        
        if full_key in user_tags:
            del user_tags[full_key]
            return True
        return False

    def get_tag(self, user_id: str, category: str, name: str) -> Optional[ExplicitTag]:
        """获取单个标签。
        
        Args:
            user_id: 用户ID
            category: 标签类别
            name: 标签名称
            
        Returns:
            标签对象，不存在则返回 None
        """
        user_tags = self._get_user_tags(user_id)
        full_key = f"{category}/{name}"
        return user_tags.get(full_key)

    def list_tags(
        self, 
        user_id: str, 
        category: Optional[str] = None
    ) -> list[ExplicitTag]:
        """列出用户标签。
        
        Requirement 1.4: 返回所有标签及其元数据
        
        Args:
            user_id: 用户ID
            category: 可选的类别过滤（支持前缀匹配）
            
        Returns:
            标签列表
        """
        user_tags = self._get_user_tags(user_id)
        
        if category is None:
            return list(user_tags.values())
        
        # 支持类别前缀匹配
        result = []
        for tag in user_tags.values():
            if tag.category == category or tag.category.startswith(f"{category}/"):
                result.append(tag)
        
        return result

    def get_tag_hierarchy(self, user_id: str) -> dict:
        """获取标签层级结构。
        
        Requirement 1.5: 支持层级标签类别组织
        
        将扁平的标签列表转换为树形结构。
        例如：
        - preference/food/cuisine -> {"preference": {"food": {"cuisine": {...}}}}
        
        Args:
            user_id: 用户ID
            
        Returns:
            层级结构字典，叶子节点包含 "_tags" 键存储该层级的标签
        """
        user_tags = self._get_user_tags(user_id)
        hierarchy: dict = {}
        
        for tag in user_tags.values():
            # 解析类别层级
            parts = tag.get_category_parts()
            current = hierarchy
            
            # 遍历类别层级，构建树结构
            for part in parts:
                if part not in current:
                    current[part] = {}
                current = current[part]
            
            # 在当前层级添加标签
            if "_tags" not in current:
                current["_tags"] = []
            current["_tags"].append({
                "name": tag.name,
                "value": tag.value,
                "metadata": tag.metadata,
                "created_at": tag.created_at.isoformat(),
                "updated_at": tag.updated_at.isoformat(),
            })
        
        return hierarchy

    def clear_user_tags(self, user_id: str) -> None:
        """清除用户的所有标签。
        
        Args:
            user_id: 用户ID
        """
        if user_id in self._tags:
            self._tags[user_id] = {}

    def get_tags_count(self, user_id: str) -> int:
        """获取用户标签数量。
        
        Args:
            user_id: 用户ID
            
        Returns:
            标签数量
        """
        return len(self._get_user_tags(user_id))
