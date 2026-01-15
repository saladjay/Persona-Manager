"""Property-based tests for User Profile Service data models.

Feature: user-profile-service
"""

from datetime import datetime
from typing import Any

import pytest
from hypothesis import given, settings, strategies as st

from src.user_profile.models import (
    BehavioralPreference,
    BehavioralTraits,
    ExplicitTags,
    ProfileElement,
    ProfileLayer,
    SessionState,
    UserProfile,
)


# ============== Strategies ==============

@st.composite
def profile_layer_strategy(draw: st.DrawFn) -> ProfileLayer:
    """Generate a random ProfileLayer."""
    return draw(st.sampled_from(list(ProfileLayer)))


@st.composite
def profile_element_strategy(draw: st.DrawFn) -> ProfileElement:
    """Generate a random valid ProfileElement."""
    key = draw(st.text(min_size=1, max_size=50, alphabet=st.characters(whitelist_categories=('L', 'N', 'P'))))
    value = draw(st.one_of(
        st.text(max_size=100),
        st.integers(),
        st.floats(allow_nan=False, allow_infinity=False),
        st.booleans(),
        st.lists(st.text(max_size=20), max_size=5),
    ))
    layer = draw(profile_layer_strategy())
    confidence = draw(st.floats(min_value=0.0, max_value=1.0))
    source = draw(st.text(min_size=1, max_size=50, alphabet=st.characters(whitelist_categories=('L', 'N', 'P', 'S'))))
    evidence = draw(st.lists(st.text(max_size=50), max_size=5))
    
    return ProfileElement(
        key=key,
        value=value,
        layer=layer,
        confidence=confidence,
        source=source,
        evidence=evidence,
        created_at=datetime.now(),
        updated_at=datetime.now(),
    )


@st.composite
def explicit_tags_strategy(draw: st.DrawFn) -> ExplicitTags:
    """Generate random ExplicitTags."""
    return ExplicitTags(
        role=draw(st.lists(st.text(min_size=1, max_size=20), max_size=3)),
        reference=draw(st.lists(st.text(min_size=1, max_size=20), max_size=3)),
        style=draw(st.lists(st.text(min_size=1, max_size=20), max_size=3)),
        forbidden=draw(st.lists(st.text(min_size=1, max_size=20), max_size=3)),
        intimacy=draw(st.floats(min_value=0.0, max_value=100.0)),
    )


@st.composite
def behavioral_preference_strategy(draw: st.DrawFn) -> BehavioralPreference:
    """Generate a random BehavioralPreference."""
    lower = draw(st.floats(min_value=0.0, max_value=0.5))
    upper = draw(st.floats(min_value=lower, max_value=1.0))
    value = draw(st.floats(min_value=lower, max_value=upper))
    
    return BehavioralPreference(
        key=draw(st.text(min_size=1, max_size=30, alphabet=st.characters(whitelist_categories=('L', 'N')))),
        value=value,
        lower_bound=lower,
        upper_bound=upper,
        sample_count=draw(st.integers(min_value=0, max_value=100)),
        evidence=draw(st.lists(st.text(max_size=30), max_size=3)),
        inference_method=draw(st.sampled_from(["rule_based", "ml_inference", "hybrid"])),
    )


@st.composite
def user_profile_strategy(draw: st.DrawFn) -> UserProfile:
    """Generate a random UserProfile."""
    user_id = draw(st.text(min_size=1, max_size=30, alphabet=st.characters(whitelist_categories=('L', 'N'))))
    explicit = draw(explicit_tags_strategy())
    
    return UserProfile(
        user_id=user_id,
        explicit=explicit,
        behavioral=BehavioralTraits(),
        session_state=None,
        version=draw(st.integers(min_value=1, max_value=1000)),
    )


# ============== Property Tests ==============

class TestProvenanceCompleteness:
    """Property 18: Provenance Completeness
    
    *For any* profile element in any layer (explicit, implicit, or contextual),
    the element SHALL have a non-empty source field and a layer designation
    indicating its origin.
    
    **Validates: Requirements 7.2**
    """

    @given(element=profile_element_strategy())
    @settings(max_examples=100)
    def test_profile_element_has_source_and_layer(self, element: ProfileElement) -> None:
        """Feature: user-profile-service, Property 18: Provenance Completeness
        
        Verify that all ProfileElement instances have non-empty source and layer fields.
        """
        # source must be non-empty string
        assert element.source is not None
        assert isinstance(element.source, str)
        assert len(element.source) > 0, "source field must be non-empty"
        
        # layer must be a valid ProfileLayer
        assert element.layer is not None
        assert isinstance(element.layer, ProfileLayer)
        assert element.layer in list(ProfileLayer)

    @given(tags=explicit_tags_strategy())
    @settings(max_examples=100)
    def test_explicit_tags_elements_have_provenance(self, tags: ExplicitTags) -> None:
        """Feature: user-profile-service, Property 18: Provenance Completeness
        
        Verify that ProfileElements generated from ExplicitTags have proper provenance.
        """
        elements = tags.to_profile_elements()
        
        for element in elements:
            # source must be non-empty
            assert element.source is not None
            assert isinstance(element.source, str)
            assert len(element.source) > 0, f"Element {element.key} has empty source"
            
            # layer must be EXPLICIT for explicit tags
            assert element.layer == ProfileLayer.EXPLICIT, \
                f"Element {element.key} should have EXPLICIT layer"

    @given(pref=behavioral_preference_strategy())
    @settings(max_examples=100)
    def test_behavioral_preference_elements_have_provenance(self, pref: BehavioralPreference) -> None:
        """Feature: user-profile-service, Property 18: Provenance Completeness
        
        Verify that ProfileElements generated from BehavioralPreference have proper provenance.
        """
        element = pref.to_profile_element()
        
        # source must be non-empty
        assert element.source is not None
        assert isinstance(element.source, str)
        assert len(element.source) > 0, f"Element {element.key} has empty source"
        
        # layer must be IMPLICIT for behavioral preferences
        assert element.layer == ProfileLayer.IMPLICIT, \
            f"Element {element.key} should have IMPLICIT layer"

    @given(profile=user_profile_strategy())
    @settings(max_examples=100)
    def test_user_profile_all_elements_have_provenance(self, profile: UserProfile) -> None:
        """Feature: user-profile-service, Property 18: Provenance Completeness
        
        Verify that all ProfileElements in a UserProfile have proper provenance.
        """
        all_elements = profile.get_all_elements()
        
        for key, element in all_elements.items():
            # source must be non-empty
            assert element.source is not None, f"Element {key} has None source"
            assert isinstance(element.source, str), f"Element {key} source is not a string"
            assert len(element.source) > 0, f"Element {key} has empty source"
            
            # layer must be a valid ProfileLayer
            assert element.layer is not None, f"Element {key} has None layer"
            assert isinstance(element.layer, ProfileLayer), \
                f"Element {key} layer is not a ProfileLayer"
            assert element.layer in list(ProfileLayer), \
                f"Element {key} has invalid layer: {element.layer}"
