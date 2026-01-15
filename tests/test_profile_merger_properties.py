"""Property-based tests for ProfileMerger.

Feature: user-profile-service

Tests for:
- Property 6: Explicit Overrides Implicit
- Property 7: Profile Layer Invariant

**Validates: Requirements 2.5, 3.3**
"""

from datetime import datetime, timedelta
from typing import Any

import pytest
from hypothesis import given, settings, strategies as st, assume

from src.user_profile.models import (
    BehavioralPreference,
    BehavioralTraits,
    ExplicitTags,
    ProfileElement,
    ProfileLayer,
    SessionState,
    UserProfile,
)
from src.user_profile.profile_merger import (
    BaseProfile,
    MergedProfileView,
    ProfileMerger,
)


# ============== Strategies ==============

VALID_CHARS = st.characters(whitelist_categories=('L', 'N'), whitelist_characters='_')


@st.composite
def user_id_strategy(draw: st.DrawFn) -> str:
    """Generate a valid user ID."""
    return draw(st.text(min_size=1, max_size=30, alphabet=VALID_CHARS))


@st.composite
def explicit_tags_strategy(draw: st.DrawFn) -> ExplicitTags:
    """Generate random ExplicitTags."""
    return ExplicitTags(
        role=draw(st.lists(st.text(min_size=1, max_size=20), min_size=0, max_size=3)),
        reference=draw(st.lists(st.text(min_size=1, max_size=20), min_size=0, max_size=3)),
        style=draw(st.lists(st.text(min_size=1, max_size=20), min_size=0, max_size=3)),
        forbidden=draw(st.lists(st.text(min_size=1, max_size=20), min_size=0, max_size=3)),
        intimacy=draw(st.floats(min_value=0.0, max_value=100.0)),
    )


@st.composite
def behavioral_traits_strategy(draw: st.DrawFn) -> BehavioralTraits:
    """Generate random BehavioralTraits."""
    def make_pref(key: str) -> BehavioralPreference:
        lower = draw(st.floats(min_value=0.0, max_value=0.5))
        upper = draw(st.floats(min_value=lower, max_value=1.0))
        value = draw(st.floats(min_value=lower, max_value=upper))
        return BehavioralPreference(
            key=key,
            value=value,
            lower_bound=lower,
            upper_bound=upper,
            sample_count=draw(st.integers(min_value=0, max_value=50)),
        )
    
    return BehavioralTraits(
        depth_preference=make_pref("depth_preference"),
        example_need=make_pref("example_need"),
        structure_need=make_pref("structure_need"),
        long_response_preference=make_pref("long_response_preference"),
        allusion_preference=make_pref("allusion_preference"),
        technical_level=make_pref("technical_level"),
    )


@st.composite
def session_state_strategy(draw: st.DrawFn, expired: bool = False) -> SessionState:
    """Generate random SessionState."""
    if expired:
        expires_at = datetime.now() - timedelta(hours=1)
    else:
        expires_at = datetime.now() + timedelta(hours=1)
    
    return SessionState(
        conversation_id=draw(st.text(min_size=1, max_size=20, alphabet=VALID_CHARS)),
        current_goal=draw(st.text(min_size=0, max_size=30)),
        active_topics=draw(st.lists(st.text(min_size=1, max_size=20), min_size=0, max_size=3)),
        expires_at=expires_at,
    )


@st.composite
def user_profile_strategy(draw: st.DrawFn, with_session: bool = False) -> UserProfile:
    """Generate a random UserProfile."""
    session = draw(session_state_strategy()) if with_session else None
    
    return UserProfile(
        user_id=draw(user_id_strategy()),
        explicit=draw(explicit_tags_strategy()),
        behavioral=draw(behavioral_traits_strategy()),
        session_state=session,
        version=draw(st.integers(min_value=1, max_value=1000)),
    )


@st.composite
def user_profile_with_session_strategy(draw: st.DrawFn) -> UserProfile:
    """Generate a UserProfile with session state."""
    return draw(user_profile_strategy(with_session=True))


# ============== Property Tests ==============

class TestExplicitOverridesImplicit:
    """Property 6: Explicit Overrides Implicit
    
    *For any* user profile where an explicit tag and implicit preference have
    the same semantic key, the merged profile view SHALL use the explicit tag's value.
    
    **Validates: Requirements 2.5**
    """

    @given(profile=user_profile_strategy())
    @settings(max_examples=100)
    def test_explicit_elements_always_present_in_merged(
        self,
        profile: UserProfile,
    ) -> None:
        """Feature: user-profile-service, Property 6: Explicit Overrides Implicit
        
        All explicit elements SHALL be present in the merged profile view.
        """
        merger = ProfileMerger()
        merged_view = merger.merge(profile)
        
        # Get explicit elements from the profile
        explicit_elements = profile.explicit.to_profile_elements()
        
        # Verify all explicit elements are in the merged view
        for explicit_elem in explicit_elements:
            merged_elem = merged_view.get_element(explicit_elem.key)
            assert merged_elem is not None, \
                f"Explicit element '{explicit_elem.key}' should be in merged view"
            assert merged_elem.layer == ProfileLayer.EXPLICIT, \
                f"Element '{explicit_elem.key}' should have EXPLICIT layer"
            assert merged_elem.value == explicit_elem.value, \
                f"Element '{explicit_elem.key}' value should match explicit value"

    @given(profile=user_profile_strategy())
    @settings(max_examples=100)
    def test_explicit_layer_has_highest_priority(
        self,
        profile: UserProfile,
    ) -> None:
        """Feature: user-profile-service, Property 6: Explicit Overrides Implicit
        
        When explicit and implicit elements have the same key, explicit SHALL win.
        """
        merger = ProfileMerger()
        merged_view = merger.merge(profile)
        
        # Get all elements by layer
        explicit_elements = merged_view.get_elements_by_layer(ProfileLayer.EXPLICIT)
        implicit_elements = merged_view.get_elements_by_layer(ProfileLayer.IMPLICIT)
        
        # Get keys from each layer
        explicit_keys = {elem.key for elem in explicit_elements}
        implicit_keys = {elem.key for elem in implicit_elements}
        
        # Verify no key appears in both layers (explicit should have overridden)
        overlapping_keys = explicit_keys & implicit_keys
        assert len(overlapping_keys) == 0, \
            f"Keys {overlapping_keys} should not appear in both explicit and implicit layers"

    @given(profile=user_profile_strategy())
    @settings(max_examples=100)
    def test_resolve_conflict_always_returns_explicit(
        self,
        profile: UserProfile,
    ) -> None:
        """Feature: user-profile-service, Property 6: Explicit Overrides Implicit
        
        resolve_conflict() SHALL always return the explicit element.
        """
        merger = ProfileMerger()
        
        # Create explicit and implicit elements with same key
        explicit_elem = ProfileElement(
            key="test_key",
            value="explicit_value",
            layer=ProfileLayer.EXPLICIT,
            confidence=1.0,
            source="user_explicit",
        )
        
        implicit_elem = ProfileElement(
            key="test_key",
            value="implicit_value",
            layer=ProfileLayer.IMPLICIT,
            confidence=0.8,
            source="behavioral:rule_based",
        )
        
        resolved = merger.resolve_conflict(explicit_elem, implicit_elem)
        
        assert resolved == explicit_elem, \
            "resolve_conflict should always return the explicit element"
        assert resolved.layer == ProfileLayer.EXPLICIT, \
            "Resolved element should have EXPLICIT layer"
        assert resolved.value == "explicit_value", \
            "Resolved element should have explicit value"

    @given(
        user_id=user_id_strategy(),
        explicit=explicit_tags_strategy(),
        behavioral=behavioral_traits_strategy(),
    )
    @settings(max_examples=100)
    def test_base_profile_explicit_overrides_implicit(
        self,
        user_id: str,
        explicit: ExplicitTags,
        behavioral: BehavioralTraits,
    ) -> None:
        """Feature: user-profile-service, Property 6: Explicit Overrides Implicit
        
        BaseProfile.get_all_elements() SHALL have explicit override implicit.
        """
        base = BaseProfile(
            user_id=user_id,
            explicit=explicit,
            behavioral=behavioral,
        )
        
        all_elements = base.get_all_elements()
        
        # Get explicit keys
        explicit_keys = {elem.key for elem in explicit.to_profile_elements()}
        
        # Verify explicit elements are present with correct layer
        for key in explicit_keys:
            if key in all_elements:
                assert all_elements[key].layer == ProfileLayer.EXPLICIT, \
                    f"Element '{key}' should have EXPLICIT layer in base profile"


class TestProfileLayerInvariant:
    """Property 7: Profile Layer Invariant
    
    *For any* user profile, the profile SHALL always contain both a persistent
    base profile (explicit + implicit layers) and support for a transient
    contextual overlay, even if the overlay is empty.
    
    **Validates: Requirements 3.3**
    """

    @given(profile=user_profile_strategy())
    @settings(max_examples=100)
    def test_merged_view_always_has_base_profile(
        self,
        profile: UserProfile,
    ) -> None:
        """Feature: user-profile-service, Property 7: Profile Layer Invariant
        
        MergedProfileView SHALL always have a base_profile reference.
        """
        merger = ProfileMerger()
        merged_view = merger.merge(profile)
        
        assert merged_view.base_profile is not None, \
            "Merged view should always have a base_profile"
        assert isinstance(merged_view.base_profile, BaseProfile), \
            "base_profile should be a BaseProfile instance"

    @given(profile=user_profile_strategy())
    @settings(max_examples=100)
    def test_base_profile_contains_explicit_and_implicit(
        self,
        profile: UserProfile,
    ) -> None:
        """Feature: user-profile-service, Property 7: Profile Layer Invariant
        
        BaseProfile SHALL contain both explicit and implicit layers.
        """
        merger = ProfileMerger()
        merged_view = merger.merge(profile)
        base = merged_view.base_profile
        
        # Base profile should have explicit tags
        assert base.explicit is not None, \
            "Base profile should have explicit tags"
        
        # Base profile should have behavioral traits (implicit)
        assert base.behavioral is not None, \
            "Base profile should have behavioral traits"
        
        # Verify we can get elements from both layers
        explicit_elements = base.get_explicit_elements()
        implicit_elements = base.get_implicit_elements()
        
        # All explicit elements should have EXPLICIT layer
        for elem in explicit_elements:
            assert elem.layer == ProfileLayer.EXPLICIT, \
                f"Explicit element '{elem.key}' should have EXPLICIT layer"
        
        # All implicit elements should have IMPLICIT layer
        for elem in implicit_elements:
            assert elem.layer == ProfileLayer.IMPLICIT, \
                f"Implicit element '{elem.key}' should have IMPLICIT layer"

    @given(profile=user_profile_strategy())
    @settings(max_examples=100)
    def test_supports_empty_contextual_overlay(
        self,
        profile: UserProfile,
    ) -> None:
        """Feature: user-profile-service, Property 7: Profile Layer Invariant
        
        Profile SHALL support empty contextual overlay.
        """
        # Ensure no session state
        profile.session_state = None
        
        merger = ProfileMerger()
        merged_view = merger.merge(profile)
        
        # Should still work with no contextual overlay
        assert merged_view is not None, \
            "Merged view should be created even without contextual overlay"
        assert merged_view.base_profile is not None, \
            "Base profile should exist even without contextual overlay"
        
        # has_contextual_overlay should return False
        assert merged_view.has_contextual_overlay() == False, \
            "has_contextual_overlay should return False when no overlay"

    @given(profile=user_profile_with_session_strategy())
    @settings(max_examples=100)
    def test_supports_non_empty_contextual_overlay(
        self,
        profile: UserProfile,
    ) -> None:
        """Feature: user-profile-service, Property 7: Profile Layer Invariant
        
        Profile SHALL support non-empty contextual overlay.
        """
        merger = ProfileMerger()
        merged_view = merger.merge(profile)
        
        # Should have contextual overlay
        assert merged_view.has_contextual_overlay() == True, \
            "has_contextual_overlay should return True when overlay exists"
        assert merged_view.contextual_overlay is not None, \
            "contextual_overlay should not be None"

    @given(profile=user_profile_strategy())
    @settings(max_examples=100)
    def test_create_empty_overlay_returns_valid_session_state(
        self,
        profile: UserProfile,
    ) -> None:
        """Feature: user-profile-service, Property 7: Profile Layer Invariant
        
        create_empty_overlay() SHALL return a valid SessionState.
        """
        merger = ProfileMerger()
        empty_overlay = merger.create_empty_overlay()
        
        assert empty_overlay is not None, \
            "create_empty_overlay should return a SessionState"
        assert isinstance(empty_overlay, SessionState), \
            "create_empty_overlay should return a SessionState instance"

    @given(profile=user_profile_strategy())
    @settings(max_examples=100)
    def test_extract_base_profile_preserves_layers(
        self,
        profile: UserProfile,
    ) -> None:
        """Feature: user-profile-service, Property 7: Profile Layer Invariant
        
        extract_base_profile() SHALL preserve explicit and implicit layers.
        """
        merger = ProfileMerger()
        base = merger.extract_base_profile(profile)
        
        # Verify explicit layer preserved
        assert base.explicit is not None, \
            "Base profile should have explicit layer"
        original_explicit_elements = profile.explicit.to_profile_elements()
        base_explicit_elements = base.get_explicit_elements()
        
        # Same number of explicit elements
        assert len(base_explicit_elements) == len(original_explicit_elements), \
            "Base profile should have same number of explicit elements"
        
        # Verify implicit layer preserved
        assert base.behavioral is not None, \
            "Base profile should have implicit layer (behavioral)"

    @given(
        profile=user_profile_strategy(),
        new_context=session_state_strategy(),
    )
    @settings(max_examples=100)
    def test_apply_contextual_overlay_preserves_base(
        self,
        profile: UserProfile,
        new_context: SessionState,
    ) -> None:
        """Feature: user-profile-service, Property 7: Profile Layer Invariant
        
        apply_contextual_overlay() SHALL preserve the base profile.
        """
        merger = ProfileMerger()
        base = merger.extract_base_profile(profile)
        merged_view = merger.apply_contextual_overlay(base, new_context)
        
        # Base profile should be preserved
        assert merged_view.base_profile is not None, \
            "Merged view should have base_profile"
        assert merged_view.base_profile.user_id == base.user_id, \
            "Base profile user_id should be preserved"
        
        # Contextual overlay should be applied
        assert merged_view.contextual_overlay is not None, \
            "Contextual overlay should be applied"
        assert merged_view.has_contextual_overlay() == True, \
            "has_contextual_overlay should return True"

    @given(
        profile=user_profile_with_session_strategy(),
        new_context=session_state_strategy(),
    )
    @settings(max_examples=100)
    def test_merge_with_new_context_preserves_base(
        self,
        profile: UserProfile,
        new_context: SessionState,
    ) -> None:
        """Feature: user-profile-service, Property 7: Profile Layer Invariant
        
        merge_with_new_context() SHALL preserve the base profile while updating overlay.
        """
        merger = ProfileMerger()
        
        # First merge
        initial_view = merger.merge(profile)
        
        # Update with new context
        updated_view = merger.merge_with_new_context(initial_view, new_context)
        
        # Base profile should be preserved
        assert updated_view.base_profile is not None, \
            "Updated view should have base_profile"
        assert updated_view.base_profile.user_id == initial_view.base_profile.user_id, \
            "Base profile user_id should be preserved after context update"
        
        # New context should be applied
        assert updated_view.contextual_overlay == new_context, \
            "New context should be applied"
