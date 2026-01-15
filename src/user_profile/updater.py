"""Profile updater for real-time profile updates.

提供实时画像更新能力，支持：
- 单个元素更新和批量更新
- 基于时间戳的冲突解决
- 更新事件发布机制
- 可配置的延迟边界

Requirements: 6.1, 6.2, 6.3, 6.4
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Callable, Optional

from .models import ProfileElement, ProfileLayer, UserProfile
from .store import InMemoryProfileStore, ProfileStore


class UpdateType(str, Enum):
    """Update event types."""
    ELEMENT_ADDED = "element_added"
    ELEMENT_UPDATED = "element_updated"
    ELEMENT_REMOVED = "element_removed"


@dataclass
class UpdateEvent:
    """Represents a profile update event.
    
    用于事件发布机制，通知订阅者画像变更。
    
    Requirements: 6.4
    """
    user_id: str
    update_type: UpdateType
    element_key: str
    old_value: Optional[Any] = None
    new_value: Optional[Any] = None
    timestamp: datetime = field(default_factory=datetime.now)
    
    def __post_init__(self) -> None:
        """Ensure timestamp is set."""
        if self.timestamp is None:
            self.timestamp = datetime.now()


class ProfileUpdater:
    """Real-time profile update processor.
    
    处理实时画像更新，支持：
    - 单个更新和批量更新
    - 基于时间戳的冲突解决
    - 事件发布机制
    
    Requirements: 6.1, 6.2, 6.3, 6.4
    """
    
    def __init__(
        self,
        store: Optional[ProfileStore] = None,
        latency_bound_ms: int = 100,
    ) -> None:
        """Initialize the profile updater.
        
        Args:
            store: Profile store for persistence. If None, uses InMemoryProfileStore.
            latency_bound_ms: Target latency bound in milliseconds (default 100ms).
        """
        self.store = store or InMemoryProfileStore()
        self.latency_bound_ms = latency_bound_ms
        self._event_handlers: list[Callable[[UpdateEvent], None]] = []
    
    def apply_update(
        self,
        user_id: str,
        element: ProfileElement,
    ) -> UserProfile:
        """Apply a single profile element update.
        
        如果画像不存在，会创建新画像。
        如果元素已存在，使用时间戳冲突解决。
        
        Args:
            user_id: The user ID to update
            element: The profile element to add/update
            
        Returns:
            The updated user profile
            
        Requirements: 6.1, 6.3
        """
        # Load or create profile
        profile = self.store.load(user_id)
        if profile is None:
            profile = UserProfile(user_id=user_id)
        
        # Get all current elements
        current_elements = profile.get_all_elements()
        
        # Determine update type and resolve conflicts
        old_value: Optional[Any] = None
        update_type: UpdateType
        
        # Normalize key for lookup - behavioral preferences may be stored without prefix
        lookup_key = self._normalize_key_for_lookup(element.key)
        
        if lookup_key in current_elements:
            existing = current_elements[lookup_key]
            old_value = existing.value
            
            # Resolve conflict using timestamp
            resolved = self.resolve_conflict(existing, element)
            
            # Check if value actually changed
            if resolved.value != old_value:
                update_type = UpdateType.ELEMENT_UPDATED
            else:
                # No change, return current profile
                return profile
        else:
            update_type = UpdateType.ELEMENT_ADDED
        
        # Apply the update based on layer
        self._apply_element_to_profile(profile, element)
        
        # Increment version and update timestamp
        profile.increment_version()
        
        # Save the updated profile
        self.store.save(profile)
        
        # Emit update event
        event = UpdateEvent(
            user_id=user_id,
            update_type=update_type,
            element_key=element.key,
            old_value=old_value,
            new_value=element.value,
            timestamp=datetime.now(),
        )
        self._emit_event(event)
        
        return profile
    
    def apply_batch(
        self,
        user_id: str,
        elements: list[ProfileElement],
    ) -> UserProfile:
        """Apply a batch of profile element updates.
        
        批量更新所有元素，只触发一次版本递增。
        
        Args:
            user_id: The user ID to update
            elements: List of profile elements to add/update
            
        Returns:
            The updated user profile
            
        Requirements: 6.2
        """
        if not elements:
            profile = self.store.load(user_id)
            if profile is None:
                profile = UserProfile(user_id=user_id)
            return profile
        
        # Load or create profile
        profile = self.store.load(user_id)
        if profile is None:
            profile = UserProfile(user_id=user_id)
        
        # Get current elements for comparison
        current_elements = profile.get_all_elements()
        
        # Track events to emit
        events: list[UpdateEvent] = []
        
        # Apply each element
        for element in elements:
            old_value: Optional[Any] = None
            update_type: UpdateType
            
            # Normalize key for lookup - behavioral preferences may be stored without prefix
            lookup_key = self._normalize_key_for_lookup(element.key)
            
            if lookup_key in current_elements:
                existing = current_elements[lookup_key]
                old_value = existing.value
                
                # Resolve conflict
                resolved = self.resolve_conflict(existing, element)
                
                if resolved.value != old_value:
                    update_type = UpdateType.ELEMENT_UPDATED
                    # Apply the resolved element
                    self._apply_element_to_profile(profile, resolved)
                    
                    events.append(UpdateEvent(
                        user_id=user_id,
                        update_type=update_type,
                        element_key=element.key,
                        old_value=old_value,
                        new_value=resolved.value,
                        timestamp=datetime.now(),
                    ))
            else:
                update_type = UpdateType.ELEMENT_ADDED
                self._apply_element_to_profile(profile, element)
                
                events.append(UpdateEvent(
                    user_id=user_id,
                    update_type=update_type,
                    element_key=element.key,
                    old_value=None,
                    new_value=element.value,
                    timestamp=datetime.now(),
                ))
            
            # Update current_elements for subsequent conflict resolution
            current_elements[element.key] = element
        
        # Increment version once for the batch
        profile.increment_version()
        
        # Save the updated profile
        self.store.save(profile)
        
        # Emit all events
        for event in events:
            self._emit_event(event)
        
        return profile
    
    def remove_element(
        self,
        user_id: str,
        element_key: str,
    ) -> Optional[UserProfile]:
        """Remove a profile element.
        
        Args:
            user_id: The user ID
            element_key: The key of the element to remove
            
        Returns:
            The updated profile, or None if profile doesn't exist
        """
        profile = self.store.load(user_id)
        if profile is None:
            return None
        
        current_elements = profile.get_all_elements()
        if element_key not in current_elements:
            return profile
        
        old_value = current_elements[element_key].value
        
        # Remove from appropriate layer based on key prefix
        removed = self._remove_element_from_profile(profile, element_key)
        
        if removed:
            profile.increment_version()
            self.store.save(profile)
            
            # Emit removal event
            event = UpdateEvent(
                user_id=user_id,
                update_type=UpdateType.ELEMENT_REMOVED,
                element_key=element_key,
                old_value=old_value,
                new_value=None,
                timestamp=datetime.now(),
            )
            self._emit_event(event)
        
        return profile
    
    def resolve_conflict(
        self,
        existing: ProfileElement,
        incoming: ProfileElement,
    ) -> ProfileElement:
        """Resolve conflict between existing and incoming elements.
        
        使用时间戳排序：较新的更新获胜。
        
        Args:
            existing: The existing profile element
            incoming: The incoming profile element
            
        Returns:
            The winning element (with later timestamp)
            
        Requirements: 6.3
        """
        # Compare updated_at timestamps
        if incoming.updated_at >= existing.updated_at:
            return incoming
        else:
            return existing
    
    def register_event_handler(
        self,
        handler: Callable[[UpdateEvent], None],
    ) -> None:
        """Register an event handler for update events.
        
        Args:
            handler: Callback function to handle update events
            
        Requirements: 6.4
        """
        if handler not in self._event_handlers:
            self._event_handlers.append(handler)
    
    def unregister_event_handler(
        self,
        handler: Callable[[UpdateEvent], None],
    ) -> None:
        """Unregister an event handler.
        
        Args:
            handler: The handler to remove
        """
        if handler in self._event_handlers:
            self._event_handlers.remove(handler)
    
    def _emit_event(self, event: UpdateEvent) -> None:
        """Emit an update event to all registered handlers.
        
        Args:
            event: The update event to emit
        """
        for handler in self._event_handlers:
            try:
                handler(event)
            except Exception:
                # Log error but don't fail the update
                pass
    
    def _apply_element_to_profile(
        self,
        profile: UserProfile,
        element: ProfileElement,
    ) -> None:
        """Apply a profile element to the appropriate layer.
        
        根据元素的 layer 属性和 key 前缀，将元素应用到正确的层。
        
        Args:
            profile: The profile to update
            element: The element to apply
        """
        key = element.key
        layer = element.layer
        
        if layer == ProfileLayer.EXPLICIT:
            self._apply_explicit_element(profile, element)
        elif layer == ProfileLayer.IMPLICIT:
            self._apply_implicit_element(profile, element)
        elif layer == ProfileLayer.CONTEXTUAL:
            self._apply_contextual_element(profile, element)
    
    def _apply_explicit_element(
        self,
        profile: UserProfile,
        element: ProfileElement,
    ) -> None:
        """Apply an explicit layer element.
        
        Args:
            profile: The profile to update
            element: The explicit element to apply
        """
        key = element.key
        value = element.value
        
        # Handle predefined explicit tag categories
        if key == "explicit/role" or key.endswith("/role"):
            if isinstance(value, list):
                profile.explicit.role = value
            else:
                profile.explicit.role = [str(value)]
        elif key == "explicit/style" or key.endswith("/style"):
            if isinstance(value, list):
                profile.explicit.style = value
            else:
                profile.explicit.style = [str(value)]
        elif key == "explicit/forbidden" or key.endswith("/forbidden"):
            if isinstance(value, list):
                profile.explicit.forbidden = value
            else:
                profile.explicit.forbidden = [str(value)]
        elif key == "explicit/reference" or key.endswith("/reference"):
            if isinstance(value, list):
                profile.explicit.reference = value
            else:
                profile.explicit.reference = [str(value)]
        elif key == "explicit/intimacy" or key.endswith("/intimacy"):
            profile.explicit.intimacy = float(value)
        else:
            # Store in custom_tags
            tag_key = key.replace("explicit/", "")
            profile.explicit.custom_tags[tag_key] = value
        
        profile.explicit.updated_at = datetime.now()
    
    def _apply_implicit_element(
        self,
        profile: UserProfile,
        element: ProfileElement,
    ) -> None:
        """Apply an implicit layer element (behavioral preference).
        
        Args:
            profile: The profile to update
            element: The implicit element to apply
        """
        from .models import BehavioralPreference
        
        key = element.key
        value = element.value
        
        # Map to predefined behavioral preferences
        pref_key = key.replace("implicit/", "").replace("behavioral:", "")
        
        # Create or update behavioral preference
        if hasattr(profile.behavioral, pref_key):
            pref = getattr(profile.behavioral, pref_key)
            if isinstance(pref, BehavioralPreference):
                # BehavioralPreference uses value, lower_bound, upper_bound
                # not confidence directly
                new_value = float(value) if isinstance(value, (int, float)) else pref.value
                pref.value = max(pref.lower_bound, min(pref.upper_bound, new_value))
                pref.evidence = element.evidence
                pref.updated_at = datetime.now()
        else:
            # Store in custom preferences
            new_value = float(value) if isinstance(value, (int, float)) else 0.5
            profile.behavioral.custom_preferences[pref_key] = BehavioralPreference(
                key=pref_key,
                value=new_value,
                lower_bound=max(0.0, new_value - 0.2),
                upper_bound=min(1.0, new_value + 0.2),
                evidence=element.evidence,
                created_at=element.created_at,
                updated_at=datetime.now(),
            )
        
        profile.behavioral.updated_at = datetime.now()
    
    def _apply_contextual_element(
        self,
        profile: UserProfile,
        element: ProfileElement,
    ) -> None:
        """Apply a contextual layer element (session state).
        
        Args:
            profile: The profile to update
            element: The contextual element to apply
        """
        from .models import InteractionMode, SessionState
        
        # Ensure session state exists
        if profile.session_state is None:
            profile.session_state = SessionState()
        
        key = element.key
        value = element.value
        
        # Map to session state fields
        if key == "session/goal" or key.endswith("/goal"):
            profile.session_state.current_goal = str(value)
        elif key == "session/interaction_mode" or key.endswith("/interaction_mode"):
            if isinstance(value, InteractionMode):
                profile.session_state.interaction_mode = value
            elif isinstance(value, str):
                try:
                    profile.session_state.interaction_mode = InteractionMode(value)
                except ValueError:
                    profile.session_state.interaction_mode = InteractionMode.NORMAL
        elif key == "session/urgency" or key.endswith("/urgency"):
            from .models import UrgencyLevel
            if isinstance(value, UrgencyLevel):
                profile.session_state.urgency = value
            elif isinstance(value, str):
                try:
                    profile.session_state.urgency = UrgencyLevel(value)
                except ValueError:
                    profile.session_state.urgency = UrgencyLevel.LOW
        else:
            # Store in temporary attributes
            attr_key = key.replace("session/", "").replace("contextual/", "")
            profile.session_state.temporary_attributes[attr_key] = value
        
        profile.session_state.updated_at = datetime.now()
    
    def _remove_element_from_profile(
        self,
        profile: UserProfile,
        element_key: str,
    ) -> bool:
        """Remove an element from the profile.
        
        Args:
            profile: The profile to update
            element_key: The key of the element to remove
            
        Returns:
            True if element was removed, False otherwise
        """
        # Determine layer from key prefix
        if element_key.startswith("explicit/"):
            return self._remove_explicit_element(profile, element_key)
        elif element_key.startswith("session/") or element_key.startswith("contextual/"):
            return self._remove_contextual_element(profile, element_key)
        else:
            # Try implicit/behavioral
            return self._remove_implicit_element(profile, element_key)
    
    def _remove_explicit_element(
        self,
        profile: UserProfile,
        element_key: str,
    ) -> bool:
        """Remove an explicit element."""
        key = element_key.replace("explicit/", "")
        
        if key == "role":
            profile.explicit.role = []
            return True
        elif key == "style":
            profile.explicit.style = []
            return True
        elif key == "forbidden":
            profile.explicit.forbidden = []
            return True
        elif key == "reference":
            profile.explicit.reference = []
            return True
        elif key == "intimacy":
            profile.explicit.intimacy = 50.0  # Reset to default
            return True
        elif key in profile.explicit.custom_tags:
            del profile.explicit.custom_tags[key]
            return True
        
        return False
    
    def _remove_implicit_element(
        self,
        profile: UserProfile,
        element_key: str,
    ) -> bool:
        """Remove an implicit element."""
        key = element_key.replace("implicit/", "").replace("behavioral:", "")
        
        if key in profile.behavioral.custom_preferences:
            del profile.behavioral.custom_preferences[key]
            return True
        
        # Can't remove predefined preferences, just reset them
        if hasattr(profile.behavioral, key):
            from .models import BehavioralPreference
            pref = getattr(profile.behavioral, key)
            if isinstance(pref, BehavioralPreference):
                pref.value = 0.5
                pref.lower_bound = 0.0
                pref.upper_bound = 1.0
                pref.sample_count = 0
                pref.evidence = []
                return True
        
        return False
    
    def _remove_contextual_element(
        self,
        profile: UserProfile,
        element_key: str,
    ) -> bool:
        """Remove a contextual element."""
        if profile.session_state is None:
            return False
        
        key = element_key.replace("session/", "").replace("contextual/", "")
        
        if key == "goal":
            profile.session_state.current_goal = ""
            return True
        elif key == "interaction_mode":
            from .models import InteractionMode
            profile.session_state.interaction_mode = InteractionMode.NORMAL
            return True
        elif key in profile.session_state.temporary_attributes:
            del profile.session_state.temporary_attributes[key]
            return True
        
        return False
    
    def _normalize_key_for_lookup(self, key: str) -> str:
        """Normalize element key for lookup in get_all_elements().
        
        The get_all_elements() method returns behavioral preferences with keys
        like 'depth_preference', but updates may use 'implicit/depth_preference'.
        This method normalizes the key for proper lookup.
        
        Args:
            key: The element key to normalize
            
        Returns:
            The normalized key for lookup
        """
        # Behavioral preferences are stored without prefix in get_all_elements()
        if key.startswith("implicit/"):
            return key.replace("implicit/", "")
        return key
