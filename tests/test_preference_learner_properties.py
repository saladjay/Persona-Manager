"""Property-based tests for PreferenceLearner.

Feature: user-profile-service

Tests for:
- Property 5: Preference Merge is Confidence-Weighted

**Validates: Requirements 2.3, 2.4**
"""

from datetime import datetime

import pytest
from hypothesis import given, settings, strategies as st, assume

from src.user_profile.preference_learner import (
    LearnedPreference,
    PreferenceLearner,
    PreferenceSource,
)


# ============== Strategies ==============

VALID_CHARS = st.characters(whitelist_categories=('L', 'N'), whitelist_characters='_')


@st.composite
def preference_key_strategy(draw: st.DrawFn) -> str:
    """Generate a valid preference key."""
    return draw(st.text(min_size=1, max_size=30, alphabet=VALID_CHARS))


@st.composite
def confidence_strategy(draw: st.DrawFn) -> float:
    """Generate a valid confidence value in [0.0, 1.0]."""
    return draw(st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False))


@st.composite
def preference_value_strategy(draw: st.DrawFn) -> float:
    """Generate a valid preference value in [0.0, 1.0]."""
    return draw(st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False))


@st.composite
def evidence_strategy(draw: st.DrawFn) -> list[str]:
    """Generate valid evidence list."""
    return draw(st.lists(
        st.text(min_size=1, max_size=50),
        min_size=0,
        max_size=5,
    ))


@st.composite
def non_user_input_source_strategy(draw: st.DrawFn) -> PreferenceSource:
    """Generate a non-USER_INPUT preference source."""
    return draw(st.sampled_from([
        PreferenceSource.RESPONSE_CLUSTER,
        PreferenceSource.BEHAVIOR_SIGNAL,
        PreferenceSource.RULE_BASED,
    ]))


@st.composite
def learned_preference_strategy(draw: st.DrawFn, source: PreferenceSource | None = None) -> LearnedPreference:
    """Generate a random valid LearnedPreference."""
    if source is None:
        source = draw(non_user_input_source_strategy())
    
    return LearnedPreference(
        key=draw(preference_key_strategy()),
        value=draw(preference_value_strategy()),
        confidence=draw(confidence_strategy()),
        source=source,
        evidence=draw(evidence_strategy()),
        inference_method="test_method",
        sample_count=draw(st.integers(min_value=1, max_value=100)),
    )


@st.composite
def learned_preference_with_key_strategy(draw: st.DrawFn, key: str) -> LearnedPreference:
    """Generate a LearnedPreference with a specific key (non-USER_INPUT source)."""
    return LearnedPreference(
        key=key,
        value=draw(preference_value_strategy()),
        confidence=draw(confidence_strategy()),
        source=draw(non_user_input_source_strategy()),
        evidence=draw(evidence_strategy()),
        inference_method="test_method",
        sample_count=draw(st.integers(min_value=1, max_value=100)),
    )


# ============== Property Tests ==============

class TestPreferenceMergeConfidenceWeighted:
    """Property 5: Preference Merge is Confidence-Weighted
    
    *For any* existing preference with confidence C1 and new preference with
    confidence C2 for the same key, the merged preference SHALL have a confidence
    that reflects the weighted combination, and all implicit preferences SHALL
    have a confidence score between 0.0 and 1.0.
    
    **Validates: Requirements 2.3, 2.4**
    """

    @given(
        key=preference_key_strategy(),
        existing_value=preference_value_strategy(),
        existing_confidence=confidence_strategy(),
        new_value=preference_value_strategy(),
        new_confidence=confidence_strategy(),
    )
    @settings(max_examples=100)
    def test_merged_confidence_in_valid_range(
        self,
        key: str,
        existing_value: float,
        existing_confidence: float,
        new_value: float,
        new_confidence: float,
    ) -> None:
        """Feature: user-profile-service, Property 5: Preference Merge is Confidence-Weighted
        
        All merged preferences SHALL have confidence in [0.0, 1.0].
        """
        learner = PreferenceLearner()
        
        existing = [LearnedPreference(
            key=key,
            value=existing_value,
            confidence=existing_confidence,
            source=PreferenceSource.RULE_BASED,
            evidence=["existing evidence"],
            inference_method="rule_based",
        )]
        
        new = [LearnedPreference(
            key=key,
            value=new_value,
            confidence=new_confidence,
            source=PreferenceSource.BEHAVIOR_SIGNAL,
            evidence=["new evidence"],
            inference_method="signal_based",
        )]
        
        merged = learner.merge_preferences(existing, new)
        
        # Verify all merged preferences have valid confidence
        for pref in merged:
            assert 0.0 <= pref.confidence <= 1.0, \
                f"Confidence {pref.confidence} should be in [0.0, 1.0]"

    @given(
        key=preference_key_strategy(),
        existing_value=preference_value_strategy(),
        existing_confidence=confidence_strategy(),
        new_value=preference_value_strategy(),
        new_confidence=confidence_strategy(),
    )
    @settings(max_examples=100)
    def test_merged_value_in_valid_range(
        self,
        key: str,
        existing_value: float,
        existing_confidence: float,
        new_value: float,
        new_confidence: float,
    ) -> None:
        """Feature: user-profile-service, Property 5: Preference Merge is Confidence-Weighted
        
        All merged preferences SHALL have value in [0.0, 1.0].
        """
        learner = PreferenceLearner()
        
        existing = [LearnedPreference(
            key=key,
            value=existing_value,
            confidence=existing_confidence,
            source=PreferenceSource.RULE_BASED,
            evidence=["existing evidence"],
            inference_method="rule_based",
        )]
        
        new = [LearnedPreference(
            key=key,
            value=new_value,
            confidence=new_confidence,
            source=PreferenceSource.BEHAVIOR_SIGNAL,
            evidence=["new evidence"],
            inference_method="signal_based",
        )]
        
        merged = learner.merge_preferences(existing, new)
        
        # Verify all merged preferences have valid value
        for pref in merged:
            assert 0.0 <= pref.value <= 1.0, \
                f"Value {pref.value} should be in [0.0, 1.0]"

    @given(
        key=preference_key_strategy(),
        existing_value=preference_value_strategy(),
        existing_confidence=st.floats(min_value=0.1, max_value=1.0, allow_nan=False),
        new_value=preference_value_strategy(),
        new_confidence=st.floats(min_value=0.1, max_value=1.0, allow_nan=False),
    )
    @settings(max_examples=100)
    def test_merged_value_is_confidence_weighted_average(
        self,
        key: str,
        existing_value: float,
        existing_confidence: float,
        new_value: float,
        new_confidence: float,
    ) -> None:
        """Feature: user-profile-service, Property 5: Preference Merge is Confidence-Weighted
        
        Merged value SHALL be the confidence-weighted average of existing and new values.
        """
        learner = PreferenceLearner()
        
        existing = [LearnedPreference(
            key=key,
            value=existing_value,
            confidence=existing_confidence,
            source=PreferenceSource.RULE_BASED,
            evidence=["existing evidence"],
            inference_method="rule_based",
        )]
        
        new = [LearnedPreference(
            key=key,
            value=new_value,
            confidence=new_confidence,
            source=PreferenceSource.BEHAVIOR_SIGNAL,
            evidence=["new evidence"],
            inference_method="signal_based",
        )]
        
        merged = learner.merge_preferences(existing, new)
        
        # Find the merged preference with our key
        merged_pref = next((p for p in merged if p.key == key), None)
        assert merged_pref is not None, "Merged preference should exist"
        
        # Calculate expected weighted average
        total_confidence = existing_confidence + new_confidence
        expected_value = (
            existing_value * existing_confidence + new_value * new_confidence
        ) / total_confidence
        expected_value = max(0.0, min(1.0, expected_value))
        
        # Allow small floating point tolerance
        assert abs(merged_pref.value - expected_value) < 1e-9, \
            f"Merged value {merged_pref.value} should equal weighted average {expected_value}"

    @given(
        existing_prefs=st.lists(learned_preference_strategy(), min_size=0, max_size=5),
        new_prefs=st.lists(learned_preference_strategy(), min_size=0, max_size=5),
    )
    @settings(max_examples=100)
    def test_all_preferences_have_valid_confidence_after_merge(
        self,
        existing_prefs: list[LearnedPreference],
        new_prefs: list[LearnedPreference],
    ) -> None:
        """Feature: user-profile-service, Property 5: Preference Merge is Confidence-Weighted
        
        All preferences in merged result SHALL have confidence in [0.0, 1.0].
        """
        learner = PreferenceLearner()
        
        merged = learner.merge_preferences(existing_prefs, new_prefs)
        
        for pref in merged:
            assert 0.0 <= pref.confidence <= 1.0, \
                f"Confidence {pref.confidence} for key '{pref.key}' should be in [0.0, 1.0]"
            assert 0.0 <= pref.value <= 1.0, \
                f"Value {pref.value} for key '{pref.key}' should be in [0.0, 1.0]"

    @given(
        key=preference_key_strategy(),
        value=preference_value_strategy(),
        confidence=confidence_strategy(),
    )
    @settings(max_examples=100)
    def test_new_preference_added_when_no_existing(
        self,
        key: str,
        value: float,
        confidence: float,
    ) -> None:
        """Feature: user-profile-service, Property 5: Preference Merge is Confidence-Weighted
        
        New preferences with no existing match SHALL be added directly.
        """
        learner = PreferenceLearner()
        
        new = [LearnedPreference(
            key=key,
            value=value,
            confidence=confidence,
            source=PreferenceSource.RULE_BASED,
            evidence=["new evidence"],
            inference_method="rule_based",
        )]
        
        merged = learner.merge_preferences([], new)
        
        assert len(merged) == 1, "Should have exactly one preference"
        assert merged[0].key == key, "Key should match"
        assert merged[0].value == value, "Value should match"
        assert merged[0].confidence == confidence, "Confidence should match"

    @given(
        key=preference_key_strategy(),
        existing_value=preference_value_strategy(),
        existing_confidence=confidence_strategy(),
    )
    @settings(max_examples=100)
    def test_existing_preference_preserved_when_no_new(
        self,
        key: str,
        existing_value: float,
        existing_confidence: float,
    ) -> None:
        """Feature: user-profile-service, Property 5: Preference Merge is Confidence-Weighted
        
        Existing preferences with no new match SHALL be preserved.
        """
        learner = PreferenceLearner()
        
        existing = [LearnedPreference(
            key=key,
            value=existing_value,
            confidence=existing_confidence,
            source=PreferenceSource.RULE_BASED,
            evidence=["existing evidence"],
            inference_method="rule_based",
        )]
        
        merged = learner.merge_preferences(existing, [])
        
        assert len(merged) == 1, "Should have exactly one preference"
        assert merged[0].key == key, "Key should match"
        assert merged[0].value == existing_value, "Value should be preserved"
        assert merged[0].confidence == existing_confidence, "Confidence should be preserved"

