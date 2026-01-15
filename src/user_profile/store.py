"""Profile storage layer for User Profile Service.

提供画像数据持久化能力，支持：
- ACID 保证的存储操作
- 版本历史管理
- 按 user_id、tag category、preference type 查询
- 错误处理和数据一致性保证

Requirements: 5.1, 5.2, 5.3
"""

import copy
import threading
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any, Optional

from .models import UserProfile


class ProfileStoreError(Exception):
    """Base exception for profile store errors."""
    pass


class ProfileNotFoundError(ProfileStoreError):
    """Raised when a requested profile does not exist."""
    pass


class StorageConnectionError(ProfileStoreError):
    """Raised when storage connection fails."""
    pass


class ConcurrencyConflictError(ProfileStoreError):
    """Raised when optimistic lock conflict occurs."""
    pass


class ValidationError(ProfileStoreError):
    """Raised when input data does not conform to schema."""
    pass


class ProfileStore(ABC):
    """Abstract base class for profile storage.
    
    定义画像存储层的标准接口，支持：
    - 基本 CRUD 操作
    - 版本历史管理
    - 灵活查询
    
    Requirements: 5.1, 5.2, 5.3
    """
    
    @abstractmethod
    def save(self, profile: UserProfile) -> None:
        """Save a user profile.
        
        保存画像，如果已存在则更新并保留版本历史。
        
        Args:
            profile: The user profile to save
            
        Raises:
            ValidationError: If profile data is invalid
            StorageConnectionError: If storage is unavailable
            ConcurrencyConflictError: If version conflict occurs
            
        Requirements: 5.1, 5.2
        """
        pass
    
    @abstractmethod
    def load(self, user_id: str) -> Optional[UserProfile]:
        """Load a user profile by user_id.
        
        Args:
            user_id: The unique identifier of the user
            
        Returns:
            The user profile if found, None otherwise
            
        Raises:
            StorageConnectionError: If storage is unavailable
            
        Requirements: 5.1
        """
        pass
    
    @abstractmethod
    def delete(self, user_id: str) -> bool:
        """Delete a user profile.
        
        Args:
            user_id: The unique identifier of the user
            
        Returns:
            True if profile was deleted, False if not found
            
        Raises:
            StorageConnectionError: If storage is unavailable
            
        Requirements: 5.1
        """
        pass
    
    @abstractmethod
    def query(self, filters: dict[str, Any]) -> list[UserProfile]:
        """Query profiles by filters.
        
        支持的过滤条件：
        - user_id: 精确匹配用户ID
        - tag_category: 匹配包含指定标签类别的画像
        - preference_type: 匹配包含指定偏好类型的画像
        
        Args:
            filters: Dictionary of filter criteria
            
        Returns:
            List of matching profiles
            
        Raises:
            StorageConnectionError: If storage is unavailable
            ValidationError: If filter criteria are invalid
            
        Requirements: 5.3
        """
        pass
    
    @abstractmethod
    def get_version_history(self, user_id: str, limit: int = 10) -> list[UserProfile]:
        """Get version history for a user profile.
        
        Args:
            user_id: The unique identifier of the user
            limit: Maximum number of versions to return (default 10)
            
        Returns:
            List of profile versions, newest first
            
        Raises:
            StorageConnectionError: If storage is unavailable
            
        Requirements: 5.2
        """
        pass
    
    @abstractmethod
    def exists(self, user_id: str) -> bool:
        """Check if a profile exists.
        
        Args:
            user_id: The unique identifier of the user
            
        Returns:
            True if profile exists, False otherwise
        """
        pass


class InMemoryProfileStore(ProfileStore):
    """In-memory implementation of ProfileStore for testing.
    
    线程安全的内存存储实现，支持：
    - 完整的 CRUD 操作
    - 版本历史管理
    - 灵活的查询过滤
    
    注意：数据仅存储在内存中，进程结束后丢失。
    
    Requirements: 5.1, 5.2, 5.3
    """
    
    def __init__(self) -> None:
        """Initialize the in-memory store."""
        self._profiles: dict[str, UserProfile] = {}
        self._version_history: dict[str, list[UserProfile]] = {}
        self._lock = threading.RLock()
    
    def save(self, profile: UserProfile) -> None:
        """Save a user profile to memory.
        
        如果画像已存在，会保存当前版本到历史记录，
        然后更新为新版本。
        
        Args:
            profile: The user profile to save
            
        Raises:
            ValidationError: If profile data is invalid
            ConcurrencyConflictError: If version conflict occurs
        """
        if not profile.user_id:
            raise ValidationError("Profile must have a valid user_id")
        
        with self._lock:
            user_id = profile.user_id
            
            # Check for version conflict
            if user_id in self._profiles:
                existing = self._profiles[user_id]
                if profile.version <= existing.version:
                    raise ConcurrencyConflictError(
                        f"Version conflict: incoming version {profile.version} "
                        f"<= existing version {existing.version}"
                    )
                
                # Save current version to history before updating
                if user_id not in self._version_history:
                    self._version_history[user_id] = []
                
                # Deep copy to preserve the historical state
                historical_copy = self._deep_copy_profile(existing)
                self._version_history[user_id].append(historical_copy)
            
            # Save the new profile (deep copy to prevent external mutations)
            self._profiles[user_id] = self._deep_copy_profile(profile)
    
    def load(self, user_id: str) -> Optional[UserProfile]:
        """Load a user profile from memory.
        
        Args:
            user_id: The unique identifier of the user
            
        Returns:
            The user profile if found, None otherwise
        """
        with self._lock:
            if user_id in self._profiles:
                # Return a deep copy to prevent external mutations
                return self._deep_copy_profile(self._profiles[user_id])
            return None
    
    def delete(self, user_id: str) -> bool:
        """Delete a user profile from memory.
        
        Also removes version history for the user.
        
        Args:
            user_id: The unique identifier of the user
            
        Returns:
            True if profile was deleted, False if not found
        """
        with self._lock:
            if user_id in self._profiles:
                del self._profiles[user_id]
                # Also remove version history
                if user_id in self._version_history:
                    del self._version_history[user_id]
                return True
            return False
    
    def query(self, filters: dict[str, Any]) -> list[UserProfile]:
        """Query profiles by filters.
        
        支持的过滤条件：
        - user_id: 精确匹配用户ID
        - tag_category: 匹配显式标签中包含指定类别的画像
        - preference_type: 匹配行为偏好中包含指定类型的画像
        - has_session: 匹配有/无会话状态的画像 (bool)
        
        Args:
            filters: Dictionary of filter criteria
            
        Returns:
            List of matching profiles (deep copies)
        """
        with self._lock:
            results: list[UserProfile] = []
            
            for profile in self._profiles.values():
                if self._matches_filters(profile, filters):
                    results.append(self._deep_copy_profile(profile))
            
            return results
    
    def get_version_history(self, user_id: str, limit: int = 10) -> list[UserProfile]:
        """Get version history for a user profile.
        
        Args:
            user_id: The unique identifier of the user
            limit: Maximum number of versions to return (default 10)
            
        Returns:
            List of profile versions, newest first (deep copies)
        """
        with self._lock:
            if user_id not in self._version_history:
                return []
            
            # Get history, newest first
            history = self._version_history[user_id][-limit:]
            history = list(reversed(history))
            
            # Return deep copies
            return [self._deep_copy_profile(p) for p in history]
    
    def exists(self, user_id: str) -> bool:
        """Check if a profile exists.
        
        Args:
            user_id: The unique identifier of the user
            
        Returns:
            True if profile exists, False otherwise
        """
        with self._lock:
            return user_id in self._profiles
    
    def clear(self) -> None:
        """Clear all stored profiles and history.
        
        Useful for testing.
        """
        with self._lock:
            self._profiles.clear()
            self._version_history.clear()
    
    def count(self) -> int:
        """Get the number of stored profiles.
        
        Returns:
            Number of profiles in the store
        """
        with self._lock:
            return len(self._profiles)
    
    def _matches_filters(self, profile: UserProfile, filters: dict[str, Any]) -> bool:
        """Check if a profile matches the given filters.
        
        Args:
            profile: The profile to check
            filters: The filter criteria
            
        Returns:
            True if profile matches all filters
        """
        # Empty filters match everything
        if not filters:
            return True
        
        # user_id filter: exact match
        if "user_id" in filters:
            if profile.user_id != filters["user_id"]:
                return False
        
        # tag_category filter: check if any explicit tag matches
        if "tag_category" in filters:
            category = filters["tag_category"]
            if not self._has_tag_category(profile, category):
                return False
        
        # preference_type filter: check if behavioral preference exists
        if "preference_type" in filters:
            pref_type = filters["preference_type"]
            if not self._has_preference_type(profile, pref_type):
                return False
        
        # has_session filter: check session state presence
        if "has_session" in filters:
            has_session = filters["has_session"]
            profile_has_session = profile.session_state is not None
            if has_session != profile_has_session:
                return False
        
        return True
    
    def _has_tag_category(self, profile: UserProfile, category: str) -> bool:
        """Check if profile has tags in the specified category.
        
        Args:
            profile: The profile to check
            category: The tag category to look for
            
        Returns:
            True if profile has tags in the category
        """
        explicit = profile.explicit
        
        # Check predefined tag categories
        category_lower = category.lower()
        if category_lower == "role" and explicit.role:
            return True
        if category_lower == "reference" and explicit.reference:
            return True
        if category_lower == "style" and explicit.style:
            return True
        if category_lower == "forbidden" and explicit.forbidden:
            return True
        
        # Check custom tags
        if category in explicit.custom_tags:
            return True
        
        return False
    
    def _has_preference_type(self, profile: UserProfile, pref_type: str) -> bool:
        """Check if profile has the specified preference type.
        
        Args:
            profile: The profile to check
            pref_type: The preference type to look for
            
        Returns:
            True if profile has the preference type
        """
        all_prefs = profile.behavioral.get_all_preferences()
        return pref_type in all_prefs
    
    def _deep_copy_profile(self, profile: UserProfile) -> UserProfile:
        """Create a deep copy of a profile.
        
        Uses Pydantic's model_copy for proper deep copying.
        
        Args:
            profile: The profile to copy
            
        Returns:
            A deep copy of the profile
        """
        # Use model_copy with deep=True for Pydantic v2
        return profile.model_copy(deep=True)
