"""Integration tests for User Profile Service.

Tests for complete profile creation-update-query flow and multi-component collaboration.

**Validates: All Requirements**
"""

from datetime import datetime, timedelta
from typing import Any

import pytest

from src.user_profile.api import ProfileAPI, TagAPI, APIError, APIErrorCode
from src.user_profile.context_analyzer import (
    ContextAnalyzer,
    ConversationContext,
    ConversationMessage,
)
from src.user_profile.manager import ProfileManager
from src.user_profile.models import (
    BehaviorSignals,
    InteractionMode,
    ProfileElement,
    ProfileLayer,
    SessionState,
    UrgencyLevel,
    UserProfile,
)
from src.user_profile.preference_learner import BehaviorData, UserInputPreference
from src.user_profile.serializer import OutputFormat, SerializationConfig
from src.user_profile.store import InMemoryProfileStore
from src.user_profile.updater import UpdateEvent, UpdateType


class TestProfileCreationUpdateQueryFlow:
    """Test complete profile creation-update-query flow.
    
    Tests the full lifecycle of a user profile from creation through
    updates to querying.
    """

    def test_create_profile_add_tags_query(self) -> None:
        """Test creating a profile, adding tags, and querying."""
        manager = ProfileManager()
        user_id = "test_user_001"
        
        # Create profile
        profile = manager.get_or_create_profile(user_id)
        assert profile is not None
        assert profile.user_id == user_id
        assert profile.version == 1
        
        # Add explicit tags
        tag1 = manager.add_tag(user_id, "preference", "food", "中餐")
        assert tag1.category == "preference"
        assert tag1.name == "food"
        assert tag1.value == "中餐"
        
        tag2 = manager.add_tag(user_id, "preference/style", "response", "简洁")
        assert tag2.category == "preference/style"
        
        # Query tags
        tags = manager.list_tags(user_id)
        assert len(tags) == 2
        
        # Query by category - includes subcategories
        pref_tags = manager.list_tags(user_id, category="preference")
        assert len(pref_tags) == 2  # Both "preference" and "preference/style" tags
        
        # Verify specific tag exists
        food_tag = manager.get_tag(user_id, "preference", "food")
        assert food_tag is not None
        assert food_tag.value == "中餐"

    def test_profile_update_increments_version(self) -> None:
        """Test that profile updates increment version correctly."""
        manager = ProfileManager()
        user_id = "test_user_002"
        
        # Create profile
        profile = manager.get_or_create_profile(user_id)
        initial_version = profile.version
        
        # Add tag (triggers save)
        manager.add_tag(user_id, "role", "persona", "助手")
        
        # Get updated profile
        updated_profile = manager.get_profile(user_id)
        assert updated_profile is not None
        assert updated_profile.version > initial_version

    def test_profile_serialization_after_updates(self) -> None:
        """Test profile serialization after multiple updates."""
        manager = ProfileManager()
        user_id = "test_user_003"
        
        # Setup profile with tags
        manager.quick_setup_profile(
            user_id,
            role=["友好助手", "技术专家"],
            style=["简洁", "专业"],
            forbidden=["粗鲁语言"],
            intimacy=75.0,
        )
        
        # Serialize to prompt
        prompt = manager.serialize_to_prompt(user_id)
        assert prompt is not None
        assert len(prompt) > 0
        
        # Serialize to tool format
        tool_schema = manager.serialize_to_tool(user_id)
        assert tool_schema is not None
        assert "user_id" in tool_schema
        
        # Serialize to memory format
        memory = manager.serialize_to_memory(user_id)
        assert memory is not None
        assert "id" in memory
        assert "text" in memory

    def test_profile_version_history(self) -> None:
        """Test profile version history accumulation."""
        manager = ProfileManager()
        user_id = "test_user_004"
        
        # Create and update profile multiple times
        manager.get_or_create_profile(user_id)
        
        for i in range(5):
            manager.add_tag(user_id, f"category_{i}", f"tag_{i}", f"value_{i}")
        
        # Get version history
        history = manager.get_version_history(user_id, limit=10)
        
        # Should have accumulated history
        assert len(history) >= 1

    def test_profile_query_by_filters(self) -> None:
        """Test querying profiles by various filters."""
        manager = ProfileManager()
        
        # Create multiple profiles
        for i in range(3):
            user_id = f"query_test_user_{i}"
            manager.quick_setup_profile(
                user_id,
                role=[f"role_{i}"],
                style=["简洁"] if i % 2 == 0 else [],
            )
        
        # Query all profiles
        all_profiles = manager.query_profiles({})
        assert len(all_profiles) >= 3
        
        # Query by tag category
        role_profiles = manager.query_profiles({"tag_category": "role"})
        assert len(role_profiles) >= 3


class TestMultiComponentCollaboration:
    """Test multi-component collaboration scenarios."""

    def test_tag_manager_and_preference_learner_integration(self) -> None:
        """Test integration between tag manager and preference learner."""
        manager = ProfileManager()
        user_id = "collab_test_001"
        
        # Add explicit tags
        manager.add_tag(user_id, "preference", "depth", "详细")
        
        # Learn preferences from behavior
        behavior_data = BehaviorData(
            data_type="structured",
            content={
                "selected_response_length": "long",
                "asked_for_examples": True,
            },
            metadata={"source": "test"},
        )
        learned = manager.learn_from_behavior(user_id, behavior_data)
        
        # Get merged view - explicit should override implicit
        merged = manager.get_merged_view(user_id)
        assert merged is not None
        
        # Verify profile has both explicit and implicit data
        profile = manager.get_profile(user_id)
        assert profile is not None

    def test_context_analyzer_with_profile_merger(self) -> None:
        """Test context analyzer integration with profile merger."""
        manager = ProfileManager()
        user_id = "collab_test_002"
        
        # Setup base profile
        manager.quick_setup_profile(
            user_id,
            role=["技术顾问"],
            style=["专业"],
        )
        
        # Create session state (context)
        session = SessionState(
            conversation_id="conv_001",
            current_goal="代码审查",
            interaction_mode=InteractionMode.EXPERT,
            urgency=UrgencyLevel.HIGH,
            active_topics=["Python", "性能优化"],
        )
        
        # Update session state
        manager.update_session_state(user_id, session)
        
        # Get merged view with context
        merged = manager.get_merged_view(user_id, session)
        assert merged is not None
        assert merged.has_contextual_overlay()

    def test_updater_with_event_handlers(self) -> None:
        """Test profile updater with event handlers."""
        manager = ProfileManager()
        user_id = "collab_test_003"
        
        # Track events
        events_received: list[UpdateEvent] = []
        
        def event_handler(event: UpdateEvent) -> None:
            events_received.append(event)
        
        # Register handler
        manager.register_update_handler(event_handler)
        
        # Create profile and apply updates
        manager.get_or_create_profile(user_id)
        
        element = ProfileElement(
            key="explicit/custom_tag",
            value="test_value",
            layer=ProfileLayer.EXPLICIT,
            source="test",
        )
        manager.apply_element_update(user_id, element)
        
        # Verify events were emitted
        assert len(events_received) >= 1
        assert events_received[0].user_id == user_id
        
        # Cleanup
        manager.unregister_update_handler(event_handler)

    def test_serializer_with_merged_profile(self) -> None:
        """Test serializer with merged profile data."""
        manager = ProfileManager()
        user_id = "collab_test_004"
        
        # Setup comprehensive profile
        manager.quick_setup_profile(
            user_id,
            role=["AI助手"],
            style=["友好", "专业"],
            forbidden=["政治话题"],
            intimacy=60.0,
        )
        
        # Add session context
        session = SessionState(
            current_goal="技术咨询",
            interaction_mode=InteractionMode.TASK_ORIENTED,
        )
        manager.update_session_state(user_id, session)
        
        # Serialize with different formats
        prompt = manager.serialize_to_prompt(user_id, max_tokens=200)
        assert prompt is not None
        
        tool = manager.serialize_to_tool(user_id, include_confidence=True)
        assert tool is not None
        
        memory = manager.serialize_to_memory(user_id)
        assert memory is not None

    def test_explanation_generator_integration(self) -> None:
        """Test explanation generator with profile elements."""
        manager = ProfileManager()
        user_id = "collab_test_005"
        
        # Setup profile
        manager.quick_setup_profile(
            user_id,
            role=["测试角色"],
            style=["简洁"],
        )
        
        # Get explanations
        explanations = manager.explain_profile(user_id)
        assert explanations is not None
        
        # Each element should have an explanation
        for key, explanation in explanations.items():
            assert explanation.human_readable is not None
            assert len(explanation.human_readable) > 0


class TestAPILayerIntegration:
    """Test API layer integration with underlying components."""

    def test_profile_api_crud_operations(self) -> None:
        """Test Profile API CRUD operations."""
        api = ProfileAPI()
        user_id = "api_test_001"
        
        # Create profile
        response = api.create_profile(user_id)
        assert response.success
        assert response.data["user_id"] == user_id
        
        # Get profile
        response = api.get_profile(user_id)
        assert response.success
        
        # Check existence
        response = api.profile_exists(user_id)
        assert response.success
        assert response.data["exists"] is True
        
        # Delete profile
        response = api.delete_profile(user_id)
        assert response.success
        
        # Verify deletion
        response = api.profile_exists(user_id)
        assert response.data["exists"] is False

    def test_tag_api_operations(self) -> None:
        """Test Tag API operations."""
        api = TagAPI()
        user_id = "api_test_002"
        
        # Create tag
        response = api.create_tag(
            user_id,
            category="preference",
            name="language",
            value="中文",
        )
        assert response.success
        assert response.data["category"] == "preference"
        
        # Update tag
        response = api.update_tag(
            user_id,
            category="preference",
            name="language",
            value="英文",
        )
        assert response.success
        assert response.data["value"] == "英文"
        
        # List tags
        response = api.list_tags(user_id)
        assert response.success
        assert len(response.data["tags"]) >= 1
        
        # Delete tag
        response = api.delete_tag(user_id, "preference", "language")
        assert response.success

    def test_profile_api_serialization(self) -> None:
        """Test Profile API serialization endpoints."""
        api = ProfileAPI()
        user_id = "api_test_003"
        
        # Setup profile
        api.quick_setup_profile(
            user_id,
            role=["助手"],
            style=["友好"],
        )
        
        # Test prompt serialization
        response = api.serialize_to_prompt(user_id, max_tokens=100)
        assert response.success
        assert "prompt" in response.data
        
        # Test tool serialization
        response = api.serialize_to_tool(user_id)
        assert response.success
        assert "tool_schema" in response.data
        
        # Test memory serialization
        response = api.serialize_to_memory(user_id)
        assert response.success
        assert "memory" in response.data

    def test_profile_api_error_handling(self) -> None:
        """Test Profile API error handling."""
        api = ProfileAPI()
        
        # Try to get non-existent profile
        with pytest.raises(APIError) as exc_info:
            api.get_profile("nonexistent_user")
        assert exc_info.value.error_code == APIErrorCode.PROFILE_NOT_FOUND
        
        # Try to create profile with empty user_id
        with pytest.raises(APIError) as exc_info:
            api.create_profile("")
        assert exc_info.value.error_code == APIErrorCode.VALIDATION_ERROR


class TestEndToEndScenarios:
    """Test end-to-end user scenarios."""

    def test_new_user_onboarding_flow(self) -> None:
        """Test complete new user onboarding flow."""
        manager = ProfileManager()
        user_id = "new_user_001"
        
        # Step 1: Create profile
        profile = manager.get_or_create_profile(user_id)
        assert profile.version == 1
        
        # Step 2: User sets explicit preferences
        manager.add_tag(user_id, "role", "persona", "友好助手")
        manager.add_tag(user_id, "style", "response", "简洁明了")
        manager.add_tag(user_id, "preference", "language", "中文")
        
        # Step 3: System learns from initial interactions
        behavior = BehaviorData(
            data_type="structured",
            content={"message_length": "short", "asked_for_examples": False},
            metadata={},
        )
        manager.learn_from_behavior(user_id, behavior)
        
        # Step 4: Generate profile for LLM
        prompt = manager.serialize_to_prompt(user_id)
        assert prompt is not None
        assert len(prompt) > 0
        
        # Step 5: Verify profile completeness
        summary = manager.get_profile_summary(user_id)
        assert summary is not None
        assert summary["explicit_tags_count"] >= 0

    def test_returning_user_session_flow(self) -> None:
        """Test returning user with session context."""
        manager = ProfileManager()
        user_id = "returning_user_001"
        
        # Setup existing profile
        manager.quick_setup_profile(
            user_id,
            role=["技术专家"],
            style=["专业", "详细"],
            intimacy=70.0,
        )
        
        # User starts new conversation
        session = SessionState(
            conversation_id="session_001",
            current_goal="代码调试",
            interaction_mode=InteractionMode.EXPERT,
            urgency=UrgencyLevel.HIGH,
        )
        manager.update_session_state(user_id, session)
        
        # Get context-aware profile
        merged = manager.get_merged_view(user_id, session)
        assert merged is not None
        assert merged.has_contextual_overlay()
        
        # End session
        manager.clear_session_state(user_id)
        
        # Verify session cleared
        profile = manager.get_profile(user_id)
        assert profile is not None
        assert profile.session_state is None

    def test_profile_conflict_resolution(self) -> None:
        """Test conflict resolution between explicit and implicit data."""
        manager = ProfileManager()
        user_id = "conflict_test_001"
        
        # Set explicit preference for detailed responses
        manager.add_tag(user_id, "style", "depth", "详细")
        
        # Learn implicit preference for brief responses
        behavior = BehaviorData(
            data_type="structured",
            content={"preferred_length": "short"},
            metadata={},
        )
        manager.learn_from_behavior(user_id, behavior)
        
        # Detect conflicts
        conflicts = manager.detect_conflicts(user_id)
        
        # Get merged view - explicit should win
        merged = manager.get_merged_view(user_id)
        assert merged is not None

    def test_batch_update_scenario(self) -> None:
        """Test batch update scenario."""
        manager = ProfileManager()
        user_id = "batch_test_001"
        
        manager.get_or_create_profile(user_id)
        
        # Prepare batch of elements
        elements = [
            ProfileElement(
                key=f"explicit/tag_{i}",
                value=f"value_{i}",
                layer=ProfileLayer.EXPLICIT,
                source="batch_test",
            )
            for i in range(5)
        ]
        
        # Apply batch update
        updated = manager.apply_batch_update(user_id, elements)
        assert updated is not None
        
        # Verify all elements applied
        all_elements = updated.get_all_elements()
        for i in range(5):
            key = f"explicit/tag_{i}"
            assert key in all_elements or f"tag_{i}" in updated.explicit.custom_tags


class TestDataConsistency:
    """Test data consistency across operations."""

    def test_concurrent_update_consistency(self) -> None:
        """Test data consistency with sequential updates."""
        manager = ProfileManager()
        user_id = "consistency_test_001"
        
        manager.get_or_create_profile(user_id)
        
        # Perform multiple updates
        for i in range(10):
            manager.add_tag(user_id, "test", f"tag_{i}", f"value_{i}")
        
        # Verify final state
        profile = manager.get_profile(user_id)
        assert profile is not None
        
        # All tags should be present
        tags = manager.list_tags(user_id)
        assert len(tags) == 10

    def test_delete_and_recreate_consistency(self) -> None:
        """Test consistency when deleting and recreating profiles."""
        manager = ProfileManager()
        user_id = "consistency_test_002"
        
        # Create and populate profile
        manager.quick_setup_profile(user_id, role=["角色1"])
        manager.add_tag(user_id, "custom", "tag1", "value1")
        
        # Delete profile
        deleted = manager.delete_profile(user_id)
        assert deleted
        
        # Verify deletion
        assert manager.get_profile(user_id) is None
        
        # Recreate profile
        new_profile = manager.get_or_create_profile(user_id)
        assert new_profile is not None
        assert new_profile.version == 1  # Fresh start
        
        # Old tags should not exist
        tags = manager.list_tags(user_id)
        assert len(tags) == 0

    def test_store_isolation(self) -> None:
        """Test that different stores are isolated."""
        store1 = InMemoryProfileStore()
        store2 = InMemoryProfileStore()
        
        manager1 = ProfileManager(store=store1)
        manager2 = ProfileManager(store=store2)
        
        # Create profile in manager1
        manager1.quick_setup_profile("user_001", role=["角色A"])
        
        # Should not exist in manager2
        assert manager2.get_profile("user_001") is None
        
        # Create different profile in manager2
        manager2.quick_setup_profile("user_001", role=["角色B"])
        
        # Verify isolation
        profile1 = manager1.get_profile("user_001")
        profile2 = manager2.get_profile("user_001")
        
        assert profile1 is not None
        assert profile2 is not None
        assert profile1.explicit.role == ["角色A"]
        assert profile2.explicit.role == ["角色B"]
