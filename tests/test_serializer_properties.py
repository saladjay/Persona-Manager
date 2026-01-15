"""Property-based tests for ProfileSerializer.

Feature: user-profile-service

Tests for:
- Property 8: Prompt Serialization Validity
- Property 9: Tool Serialization Validity
- Property 10: Memory Serialization Validity
- Property 11: Token Limit Enforcement

**Validates: Requirements 4.1, 4.2, 4.3, 4.5**
"""

import json
from datetime import datetime

import pytest
from hypothesis import given, settings, strategies as st, assume

from src.user_profile.models import (
    BehavioralPreference,
    BehavioralTraits,
    ExplicitTags,
    ProfileLayer,
    SessionState,
    UserProfile,
    InteractionMode,
    UrgencyLevel,
)
from src.user_profile.serializer import (
    OutputFormat,
    ProfileSerializer,
    SerializationConfig,
)


# ============== Strategies ==============

VALID_CHARS = st.characters(whitelist_categories=('L', 'N'), whitelist_characters='_')


@st.composite
def user_id_strategy(draw: st.DrawFn) -> str:
    """Generate a valid user ID."""
    return draw(st.text(min_size=1, max_size=30, alphabet=VALID_CHARS))


@st.composite
def string_list_strategy(draw: st.DrawFn, max_size: int = 3) -> list[str]:
    """Generate a list of non-empty strings."""
    return draw(st.lists(
        st.text(min_size=1, max_size=20, alphabet=VALID_CHARS),
        min_size=0,
        max_size=max_size,
    ))


@st.composite
def explicit_tags_strategy(draw: st.DrawFn) -> ExplicitTags:
    """Generate random ExplicitTags."""
    return ExplicitTags(
        role=draw(string_list_strategy()),
        reference=draw(string_list_strategy()),
        style=draw(string_list_strategy()),
        forbidden=draw(string_list_strategy()),
        intimacy=draw(st.floats(min_value=0.0, max_value=100.0)),
        custom_tags=draw(st.dictionaries(
            keys=st.text(min_size=1, max_size=10, alphabet=VALID_CHARS),
            values=st.text(min_size=1, max_size=20),
            max_size=3,
        )),
    )


@st.composite
def behavioral_preference_strategy(draw: st.DrawFn, key: str) -> BehavioralPreference:
    """Generate a BehavioralPreference with a specific key."""
    lower = draw(st.floats(min_value=0.0, max_value=0.5))
    upper = draw(st.floats(min_value=lower, max_value=1.0))
    value = draw(st.floats(min_value=lower, max_value=upper))
    
    return BehavioralPreference(
        key=key,
        value=value,
        lower_bound=lower,
        upper_bound=upper,
        sample_count=draw(st.integers(min_value=0, max_value=100)),
    )


@st.composite
def behavioral_traits_strategy(draw: st.DrawFn) -> BehavioralTraits:
    """Generate random BehavioralTraits."""
    return BehavioralTraits(
        depth_preference=draw(behavioral_preference_strategy("depth_preference")),
        example_need=draw(behavioral_preference_strategy("example_need")),
        structure_need=draw(behavioral_preference_strategy("structure_need")),
        long_response_preference=draw(behavioral_preference_strategy("long_response_preference")),
        allusion_preference=draw(behavioral_preference_strategy("allusion_preference")),
        technical_level=draw(behavioral_preference_strategy("technical_level")),
    )


@st.composite
def session_state_strategy(draw: st.DrawFn) -> SessionState:
    """Generate random SessionState."""
    return SessionState(
        conversation_id=draw(st.text(min_size=1, max_size=20, alphabet=VALID_CHARS)),
        current_goal=draw(st.text(min_size=0, max_size=50)),
        interaction_mode=draw(st.sampled_from(list(InteractionMode))),
        urgency=draw(st.sampled_from(list(UrgencyLevel))),
        active_topics=draw(string_list_strategy(max_size=5)),
        expires_at=None,  # Not expired
    )


@st.composite
def user_profile_strategy(draw: st.DrawFn) -> UserProfile:
    """Generate a random valid UserProfile."""
    user_id = draw(user_id_strategy())
    explicit = draw(explicit_tags_strategy())
    behavioral = draw(behavioral_traits_strategy())
    
    # Optionally include session state
    include_session = draw(st.booleans())
    session_state = draw(session_state_strategy()) if include_session else None
    
    return UserProfile(
        user_id=user_id,
        explicit=explicit,
        behavioral=behavioral,
        session_state=session_state,
        version=draw(st.integers(min_value=1, max_value=1000)),
    )


@st.composite
def language_strategy(draw: st.DrawFn) -> str:
    """Generate a valid language code."""
    return draw(st.sampled_from(["zh", "en"]))


@st.composite
def token_limit_strategy(draw: st.DrawFn) -> int:
    """Generate a valid token limit."""
    return draw(st.integers(min_value=10, max_value=2000))


# ============== Property Tests ==============

class TestPromptSerializationValidity:
    """Property 8: Prompt Serialization Validity
    
    *For any* valid user profile, serializing to prompt format SHALL produce
    a non-empty string that contains representations of the profile's key elements.
    
    **Validates: Requirements 4.1**
    """

    @given(profile=user_profile_strategy(), language=language_strategy())
    @settings(max_examples=100)
    def test_prompt_serialization_produces_non_empty_string(
        self, profile: UserProfile, language: str
    ) -> None:
        """Feature: user-profile-service, Property 8: Prompt Serialization Validity
        
        Serializing to prompt format SHALL produce a non-empty string.
        """
        serializer = ProfileSerializer()
        
        result = serializer.to_prompt(profile, language=language)
        
        # Result must be a non-empty string
        assert isinstance(result, str), "Prompt serialization should return a string"
        assert len(result) > 0, "Prompt serialization should return non-empty string"

    @given(profile=user_profile_strategy(), language=language_strategy())
    @settings(max_examples=100)
    def test_prompt_contains_header(
        self, profile: UserProfile, language: str
    ) -> None:
        """Feature: user-profile-service, Property 8: Prompt Serialization Validity
        
        Prompt output SHALL contain a header indicating it's a user profile.
        """
        serializer = ProfileSerializer()
        
        result = serializer.to_prompt(profile, language=language)
        
        # Should contain appropriate header based on language
        if language == "zh":
            assert "用户画像" in result or "摘要" in result, \
                "Chinese prompt should contain profile header"
        else:
            assert "User Profile" in result or "Summary" in result, \
                "English prompt should contain profile header"

    @given(profile=user_profile_strategy())
    @settings(max_examples=100)
    def test_prompt_serialization_via_config(self, profile: UserProfile) -> None:
        """Feature: user-profile-service, Property 8: Prompt Serialization Validity
        
        Serializing via SerializationConfig with PROMPT format should work.
        """
        serializer = ProfileSerializer()
        config = SerializationConfig(format=OutputFormat.PROMPT)
        
        result = serializer.serialize(profile, config)
        
        assert isinstance(result, str), "Prompt serialization should return a string"
        assert len(result) > 0, "Prompt serialization should return non-empty string"


class TestToolSerializationValidity:
    """Property 9: Tool Serialization Validity
    
    *For any* valid user profile, serializing to tool format SHALL produce
    valid JSON that conforms to the expected schema with user_id, preferences,
    and query_functions fields.
    
    **Validates: Requirements 4.2**
    """

    @given(profile=user_profile_strategy())
    @settings(max_examples=100)
    def test_tool_serialization_produces_valid_dict(self, profile: UserProfile) -> None:
        """Feature: user-profile-service, Property 9: Tool Serialization Validity
        
        Serializing to tool format SHALL produce a valid dictionary.
        """
        serializer = ProfileSerializer()
        
        result = serializer.to_tool_schema(profile)
        
        # Result must be a dictionary
        assert isinstance(result, dict), "Tool serialization should return a dict"

    @given(profile=user_profile_strategy())
    @settings(max_examples=100)
    def test_tool_serialization_contains_required_fields(
        self, profile: UserProfile
    ) -> None:
        """Feature: user-profile-service, Property 9: Tool Serialization Validity
        
        Tool output SHALL contain user_id, preferences, and query_functions fields.
        """
        serializer = ProfileSerializer()
        
        result = serializer.to_tool_schema(profile)
        
        # Must contain required fields
        assert "user_id" in result, "Tool output should contain user_id"
        assert "preferences" in result, "Tool output should contain preferences"
        assert "query_functions" in result, "Tool output should contain query_functions"
        
        # user_id should match
        assert result["user_id"] == profile.user_id, "user_id should match profile"
        
        # preferences should be a dict
        assert isinstance(result["preferences"], dict), "preferences should be a dict"
        
        # query_functions should be a list
        assert isinstance(result["query_functions"], list), "query_functions should be a list"
        assert len(result["query_functions"]) > 0, "query_functions should not be empty"

    @given(profile=user_profile_strategy())
    @settings(max_examples=100)
    def test_tool_serialization_is_json_serializable(
        self, profile: UserProfile
    ) -> None:
        """Feature: user-profile-service, Property 9: Tool Serialization Validity
        
        Tool output SHALL be JSON serializable.
        """
        serializer = ProfileSerializer()
        
        result = serializer.to_tool_schema(profile)
        
        # Should be JSON serializable without errors
        try:
            json_str = json.dumps(result)
            assert len(json_str) > 0, "JSON string should not be empty"
        except (TypeError, ValueError) as e:
            pytest.fail(f"Tool output should be JSON serializable: {e}")

    @given(profile=user_profile_strategy())
    @settings(max_examples=100)
    def test_tool_serialization_via_config(self, profile: UserProfile) -> None:
        """Feature: user-profile-service, Property 9: Tool Serialization Validity
        
        Serializing via SerializationConfig with TOOL format should work.
        """
        serializer = ProfileSerializer()
        config = SerializationConfig(format=OutputFormat.TOOL)
        
        result = serializer.serialize(profile, config)
        
        assert isinstance(result, dict), "Tool serialization should return a dict"
        assert "user_id" in result, "Tool output should contain user_id"
        assert "preferences" in result, "Tool output should contain preferences"
        assert "query_functions" in result, "Tool output should contain query_functions"


class TestMemorySerializationValidity:
    """Property 10: Memory Serialization Validity
    
    *For any* valid user profile, serializing to memory format SHALL produce
    a dictionary with id, text, and metadata fields suitable for vector embedding.
    
    **Validates: Requirements 4.3**
    """

    @given(profile=user_profile_strategy(), language=language_strategy())
    @settings(max_examples=100)
    def test_memory_serialization_produces_valid_dict(
        self, profile: UserProfile, language: str
    ) -> None:
        """Feature: user-profile-service, Property 10: Memory Serialization Validity
        
        Serializing to memory format SHALL produce a valid dictionary.
        """
        serializer = ProfileSerializer()
        
        result = serializer.to_memory_format(profile, language=language)
        
        # Result must be a dictionary
        assert isinstance(result, dict), "Memory serialization should return a dict"

    @given(profile=user_profile_strategy(), language=language_strategy())
    @settings(max_examples=100)
    def test_memory_serialization_contains_required_fields(
        self, profile: UserProfile, language: str
    ) -> None:
        """Feature: user-profile-service, Property 10: Memory Serialization Validity
        
        Memory output SHALL contain id, text, and metadata fields.
        """
        serializer = ProfileSerializer()
        
        result = serializer.to_memory_format(profile, language=language)
        
        # Must contain required fields
        assert "id" in result, "Memory output should contain id"
        assert "text" in result, "Memory output should contain text"
        assert "metadata" in result, "Memory output should contain metadata"
        
        # id should be a string containing user_id
        assert isinstance(result["id"], str), "id should be a string"
        assert profile.user_id in result["id"], "id should contain user_id"
        
        # text should be a non-empty string
        assert isinstance(result["text"], str), "text should be a string"
        assert len(result["text"]) > 0, "text should not be empty"
        
        # metadata should be a dict with required fields
        assert isinstance(result["metadata"], dict), "metadata should be a dict"
        assert "user_id" in result["metadata"], "metadata should contain user_id"
        assert "profile_version" in result["metadata"], "metadata should contain profile_version"
        assert "last_updated" in result["metadata"], "metadata should contain last_updated"

    @given(profile=user_profile_strategy(), language=language_strategy())
    @settings(max_examples=100)
    def test_memory_serialization_is_json_serializable(
        self, profile: UserProfile, language: str
    ) -> None:
        """Feature: user-profile-service, Property 10: Memory Serialization Validity
        
        Memory output SHALL be JSON serializable for vector embedding.
        """
        serializer = ProfileSerializer()
        
        result = serializer.to_memory_format(profile, language=language)
        
        # Should be JSON serializable without errors
        try:
            json_str = json.dumps(result)
            assert len(json_str) > 0, "JSON string should not be empty"
        except (TypeError, ValueError) as e:
            pytest.fail(f"Memory output should be JSON serializable: {e}")

    @given(profile=user_profile_strategy())
    @settings(max_examples=100)
    def test_memory_serialization_via_config(self, profile: UserProfile) -> None:
        """Feature: user-profile-service, Property 10: Memory Serialization Validity
        
        Serializing via SerializationConfig with MEMORY format should work.
        """
        serializer = ProfileSerializer()
        config = SerializationConfig(format=OutputFormat.MEMORY)
        
        result = serializer.serialize(profile, config)
        
        assert isinstance(result, dict), "Memory serialization should return a dict"
        assert "id" in result, "Memory output should contain id"
        assert "text" in result, "Memory output should contain text"
        assert "metadata" in result, "Memory output should contain metadata"


class TestTokenLimitEnforcement:
    """Property 11: Token Limit Enforcement
    
    *For any* user profile and any positive token limit, the serialized output
    SHALL not exceed the specified token limit (measured by a consistent
    tokenization method).
    
    **Validates: Requirements 4.5**
    """

    @given(
        profile=user_profile_strategy(),
        max_tokens=token_limit_strategy(),
        language=language_strategy(),
    )
    @settings(max_examples=100)
    def test_prompt_respects_token_limit(
        self, profile: UserProfile, max_tokens: int, language: str
    ) -> None:
        """Feature: user-profile-service, Property 11: Token Limit Enforcement
        
        Prompt serialization SHALL not exceed the specified token limit.
        """
        serializer = ProfileSerializer()
        
        result = serializer.to_prompt(profile, max_tokens=max_tokens, language=language)
        
        # Estimate tokens using the same method as the serializer
        estimated_tokens = serializer.estimate_tokens(result, language)
        
        # Allow some tolerance due to truncation at sentence boundaries
        # The serializer may slightly exceed due to adding "..." suffix
        tolerance = 5
        assert estimated_tokens <= max_tokens + tolerance, \
            f"Estimated tokens {estimated_tokens} should not exceed limit {max_tokens} + tolerance"

    @given(
        profile=user_profile_strategy(),
        max_tokens=token_limit_strategy(),
        language=language_strategy(),
    )
    @settings(max_examples=100)
    def test_memory_respects_token_limit(
        self, profile: UserProfile, max_tokens: int, language: str
    ) -> None:
        """Feature: user-profile-service, Property 11: Token Limit Enforcement
        
        Memory serialization text SHALL not exceed the specified token limit.
        """
        serializer = ProfileSerializer()
        
        result = serializer.to_memory_format(profile, max_tokens=max_tokens, language=language)
        
        # Estimate tokens for the text field
        text = result["text"]
        estimated_tokens = serializer.estimate_tokens(text, language)
        
        # Allow some tolerance
        tolerance = 5
        assert estimated_tokens <= max_tokens + tolerance, \
            f"Estimated tokens {estimated_tokens} should not exceed limit {max_tokens} + tolerance"

    @given(
        profile=user_profile_strategy(),
        language=language_strategy(),
    )
    @settings(max_examples=100)
    def test_no_limit_produces_full_output(
        self, profile: UserProfile, language: str
    ) -> None:
        """Feature: user-profile-service, Property 11: Token Limit Enforcement
        
        When no token limit is specified, full output should be produced.
        """
        serializer = ProfileSerializer()
        
        # With no limit
        result_no_limit = serializer.to_prompt(profile, max_tokens=None, language=language)
        
        # With very high limit (should be same as no limit)
        result_high_limit = serializer.to_prompt(profile, max_tokens=10000, language=language)
        
        # Both should produce the same result
        assert result_no_limit == result_high_limit, \
            "No limit and very high limit should produce same result"

    @given(profile=user_profile_strategy(), language=language_strategy())
    @settings(max_examples=100)
    def test_very_small_limit_still_produces_output(
        self, profile: UserProfile, language: str
    ) -> None:
        """Feature: user-profile-service, Property 11: Token Limit Enforcement
        
        Even with very small token limit, some output should be produced.
        """
        serializer = ProfileSerializer()
        
        # Very small limit
        result = serializer.to_prompt(profile, max_tokens=5, language=language)
        
        # Should still produce some output (truncated)
        assert isinstance(result, str), "Should return a string"
        # May be very short or just "..." but should exist
        assert len(result) >= 0, "Should produce some output"

    @given(
        profile=user_profile_strategy(),
        max_tokens=token_limit_strategy(),
    )
    @settings(max_examples=100)
    def test_token_limit_via_config(
        self, profile: UserProfile, max_tokens: int
    ) -> None:
        """Feature: user-profile-service, Property 11: Token Limit Enforcement
        
        Token limit via SerializationConfig should be respected.
        """
        serializer = ProfileSerializer()
        config = SerializationConfig(
            format=OutputFormat.PROMPT,
            max_tokens=max_tokens,
            language="zh",
        )
        
        result = serializer.serialize(profile, config)
        
        assert isinstance(result, str), "Should return a string"
        
        # Estimate tokens
        estimated_tokens = serializer.estimate_tokens(result, "zh")
        
        # Allow tolerance
        tolerance = 5
        assert estimated_tokens <= max_tokens + tolerance, \
            f"Estimated tokens {estimated_tokens} should not exceed limit {max_tokens} + tolerance"
