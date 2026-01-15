"""Property-based tests for Explanation Generator.

Feature: user-profile-service
Property 19: Explanation Generation

验证解释包含 human_readable 文本和来源引用。
**Validates: Requirements 7.4**
"""

from datetime import datetime
from typing import Any

import pytest
from hypothesis import given, settings, strategies as st

from src.user_profile.explanation import Explanation, ExplanationGenerator
from src.user_profile.models import (
    BehavioralPreference,
    ExplicitTags,
    ProfileElement,
    ProfileLayer,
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
def user_profile_strategy(draw: st.DrawFn) -> UserProfile:
    """Generate a random UserProfile."""
    user_id = draw(st.text(min_size=1, max_size=30, alphabet=st.characters(whitelist_categories=('L', 'N'))))
    explicit = draw(explicit_tags_strategy())
    
    return UserProfile(
        user_id=user_id,
        explicit=explicit,
        version=draw(st.integers(min_value=1, max_value=1000)),
    )


# ============== Property Tests ==============

class TestExplanationGeneration:
    """Property 19: Explanation Generation
    
    *For any* profile element, requesting an explanation SHALL produce an
    Explanation object with non-empty human_readable text that references
    the element's source and evidence.
    
    **Validates: Requirements 7.4**
    """

    @given(element=profile_element_strategy())
    @settings(max_examples=100)
    def test_explanation_has_human_readable_text(self, element: ProfileElement) -> None:
        """Feature: user-profile-service, Property 19: Explanation Generation
        
        Verify that explain_element produces an Explanation with non-empty human_readable text.
        """
        generator = ExplanationGenerator()
        explanation = generator.explain_element(element)
        
        # Explanation must be returned
        assert explanation is not None
        assert isinstance(explanation, Explanation)
        
        # human_readable must be non-empty
        assert explanation.human_readable is not None
        assert isinstance(explanation.human_readable, str)
        assert len(explanation.human_readable) > 0, "human_readable text must be non-empty"

    @given(element=profile_element_strategy())
    @settings(max_examples=100)
    def test_explanation_references_source(self, element: ProfileElement) -> None:
        """Feature: user-profile-service, Property 19: Explanation Generation
        
        Verify that the explanation references the element's source.
        """
        generator = ExplanationGenerator()
        explanation = generator.explain_element(element)
        
        # source_type must match element's layer
        assert explanation.source_type == element.layer
        
        # source_description must be non-empty
        assert explanation.source_description is not None
        assert isinstance(explanation.source_description, str)
        assert len(explanation.source_description) > 0, "source_description must be non-empty"

    @given(element=profile_element_strategy())
    @settings(max_examples=100)
    def test_explanation_has_evidence_summary(self, element: ProfileElement) -> None:
        """Feature: user-profile-service, Property 19: Explanation Generation
        
        Verify that the explanation includes an evidence summary.
        """
        generator = ExplanationGenerator()
        explanation = generator.explain_element(element)
        
        # evidence_summary must be non-empty
        assert explanation.evidence_summary is not None
        assert isinstance(explanation.evidence_summary, str)
        assert len(explanation.evidence_summary) > 0, "evidence_summary must be non-empty"

    @given(element=profile_element_strategy())
    @settings(max_examples=100)
    def test_explanation_element_key_matches(self, element: ProfileElement) -> None:
        """Feature: user-profile-service, Property 19: Explanation Generation
        
        Verify that the explanation's element_key matches the input element's key.
        """
        generator = ExplanationGenerator()
        explanation = generator.explain_element(element)
        
        assert explanation.element_key == element.key

    @given(element=profile_element_strategy())
    @settings(max_examples=100)
    def test_explanation_has_confidence_explanation(self, element: ProfileElement) -> None:
        """Feature: user-profile-service, Property 19: Explanation Generation
        
        Verify that the explanation includes a confidence explanation.
        """
        generator = ExplanationGenerator()
        explanation = generator.explain_element(element)
        
        # confidence_explanation must be non-empty
        assert explanation.confidence_explanation is not None
        assert isinstance(explanation.confidence_explanation, str)
        assert len(explanation.confidence_explanation) > 0, "confidence_explanation must be non-empty"

    @given(profile=user_profile_strategy())
    @settings(max_examples=100)
    def test_explain_profile_covers_all_elements(self, profile: UserProfile) -> None:
        """Feature: user-profile-service, Property 19: Explanation Generation
        
        Verify that explain_profile returns explanations for all profile elements.
        """
        generator = ExplanationGenerator()
        all_elements = profile.get_all_elements()
        explanations = generator.explain_profile(profile)
        
        # All elements should have explanations
        for key in all_elements:
            assert key in explanations, f"Missing explanation for element: {key}"
            explanation = explanations[key]
            
            # Each explanation must have non-empty human_readable
            assert explanation.human_readable is not None
            assert len(explanation.human_readable) > 0

    @given(element=profile_element_strategy())
    @settings(max_examples=100)
    def test_provenance_contains_required_fields(self, element: ProfileElement) -> None:
        """Feature: user-profile-service, Property 19: Explanation Generation
        
        Verify that get_provenance returns a dict with required fields.
        """
        generator = ExplanationGenerator()
        provenance = generator.get_provenance(element)
        
        # Required fields
        required_fields = [
            "element_key",
            "layer",
            "layer_description",
            "source",
            "evidence",
            "confidence",
            "created_at",
            "updated_at",
            "provenance_type",
        ]
        
        for field in required_fields:
            assert field in provenance, f"Missing required field: {field}"
        
        # Verify field values
        assert provenance["element_key"] == element.key
        assert provenance["layer"] == element.layer.value
        assert provenance["source"] == element.source
        assert provenance["evidence"] == element.evidence
        assert provenance["confidence"] == element.confidence
