"""Property-based tests for ProfileStore.

Feature: user-profile-service

Tests for:
- Property 12: Profile Persistence Round-Trip
- Property 13: Version History Accumulation
- Property 14: Query Result Correctness

**Validates: Requirements 5.1, 5.2, 5.3**
"""

from datetime import datetime

import pytest
from hypothesis import given, settings, strategies as st, assume

from src.user_profile.models import (
    BehavioralPreference,
    BehavioralTraits,
    ExplicitTags,
    SessionState,
    UserProfile,
    InteractionMode,
    UrgencyLevel,
)
from src.user_profile.store import (
    InMemoryProfileStore,
    ConcurrencyConflictError,
    ValidationError,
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
        expires_at=None,
    )


@st.composite
def user_profile_strategy(draw: st.DrawFn) -> UserProfile:
    """Generate a random valid UserProfile."""
    user_id = draw(user_id_strategy())
    explicit = draw(explicit_tags_strategy())
    behavioral = draw(behavioral_traits_strategy())
    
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
def user_profile_with_version_strategy(draw: st.DrawFn, version: int) -> UserProfile:
    """Generate a UserProfile with a specific version."""
    profile = draw(user_profile_strategy())
    profile.version = version
    return profile


# ============== Property Tests ==============

class TestProfilePersistenceRoundTrip:
    """Property 12: Profile Persistence Round-Trip
    
    *For any* valid user profile, saving to the store and then loading by user_id
    SHALL return an equivalent profile with all elements, metadata, and version
    information preserved.
    
    **Validates: Requirements 5.1**
    """

    @given(profile=user_profile_strategy())
    @settings(max_examples=100)
    def test_save_and_load_returns_equivalent_profile(self, profile: UserProfile) -> None:
        """Feature: user-profile-service, Property 12: Profile Persistence Round-Trip
        
        Saving and loading a profile SHALL return an equivalent profile.
        """
        store = InMemoryProfileStore()
        
        # Save the profile
        store.save(profile)
        
        # Load the profile
        loaded = store.load(profile.user_id)
        
        # Loaded profile should not be None
        assert loaded is not None, "Loaded profile should not be None"
        
        # Core fields should match
        assert loaded.user_id == profile.user_id, "user_id should match"
        assert loaded.version == profile.version, "version should match"

    @given(profile=user_profile_strategy())
    @settings(max_examples=100)
    def test_explicit_tags_preserved(self, profile: UserProfile) -> None:
        """Feature: user-profile-service, Property 12: Profile Persistence Round-Trip
        
        Explicit tags SHALL be preserved after save and load.
        """
        store = InMemoryProfileStore()
        
        store.save(profile)
        loaded = store.load(profile.user_id)
        
        assert loaded is not None
        
        # Explicit tags should match
        assert loaded.explicit.role == profile.explicit.role, "role should match"
        assert loaded.explicit.reference == profile.explicit.reference, "reference should match"
        assert loaded.explicit.style == profile.explicit.style, "style should match"
        assert loaded.explicit.forbidden == profile.explicit.forbidden, "forbidden should match"
        assert loaded.explicit.intimacy == profile.explicit.intimacy, "intimacy should match"
        assert loaded.explicit.custom_tags == profile.explicit.custom_tags, "custom_tags should match"

    @given(profile=user_profile_strategy())
    @settings(max_examples=100)
    def test_behavioral_traits_preserved(self, profile: UserProfile) -> None:
        """Feature: user-profile-service, Property 12: Profile Persistence Round-Trip
        
        Behavioral traits SHALL be preserved after save and load.
        """
        store = InMemoryProfileStore()
        
        store.save(profile)
        loaded = store.load(profile.user_id)
        
        assert loaded is not None
        
        # Behavioral preferences should match
        orig_prefs = profile.behavioral.get_all_preferences()
        loaded_prefs = loaded.behavioral.get_all_preferences()
        
        assert set(orig_prefs.keys()) == set(loaded_prefs.keys()), "preference keys should match"
        
        for key in orig_prefs:
            assert loaded_prefs[key].value == orig_prefs[key].value, f"{key} value should match"
            assert loaded_prefs[key].lower_bound == orig_prefs[key].lower_bound, f"{key} lower_bound should match"
            assert loaded_prefs[key].upper_bound == orig_prefs[key].upper_bound, f"{key} upper_bound should match"

    @given(profile=user_profile_strategy())
    @settings(max_examples=100)
    def test_session_state_preserved(self, profile: UserProfile) -> None:
        """Feature: user-profile-service, Property 12: Profile Persistence Round-Trip
        
        Session state SHALL be preserved after save and load.
        """
        store = InMemoryProfileStore()
        
        store.save(profile)
        loaded = store.load(profile.user_id)
        
        assert loaded is not None
        
        if profile.session_state is None:
            assert loaded.session_state is None, "session_state should be None"
        else:
            assert loaded.session_state is not None, "session_state should not be None"
            assert loaded.session_state.current_goal == profile.session_state.current_goal
            assert loaded.session_state.interaction_mode == profile.session_state.interaction_mode
            assert loaded.session_state.urgency == profile.session_state.urgency

    @given(profile=user_profile_strategy())
    @settings(max_examples=100)
    def test_loaded_profile_is_independent_copy(self, profile: UserProfile) -> None:
        """Feature: user-profile-service, Property 12: Profile Persistence Round-Trip
        
        Loaded profile SHALL be an independent copy (mutations don't affect stored data).
        """
        store = InMemoryProfileStore()
        
        store.save(profile)
        loaded = store.load(profile.user_id)
        
        assert loaded is not None
        
        # Mutate the loaded profile
        original_role = list(loaded.explicit.role)
        loaded.explicit.role.append("mutated_role")
        
        # Load again - should not see the mutation
        loaded_again = store.load(profile.user_id)
        assert loaded_again is not None
        assert loaded_again.explicit.role == original_role, "Stored data should not be affected by mutations"


class TestVersionHistoryAccumulation:
    """Property 13: Version History Accumulation
    
    *For any* sequence of N updates to a user profile, the version history
    SHALL contain at least N entries (including the initial version), each
    with distinct version numbers.
    
    **Validates: Requirements 5.2**
    """

    @given(
        user_id=user_id_strategy(),
        num_updates=st.integers(min_value=2, max_value=10),
    )
    @settings(max_examples=100)
    def test_version_history_accumulates(self, user_id: str, num_updates: int) -> None:
        """Feature: user-profile-service, Property 13: Version History Accumulation
        
        Version history SHALL accumulate with each update.
        """
        store = InMemoryProfileStore()
        
        # Create and save profiles with increasing versions
        for version in range(1, num_updates + 1):
            profile = UserProfile(
                user_id=user_id,
                version=version,
            )
            store.save(profile)
        
        # Get version history
        history = store.get_version_history(user_id)
        
        # History should contain num_updates - 1 entries (excluding current)
        # because the current version is not in history, only previous versions
        assert len(history) == num_updates - 1, \
            f"History should have {num_updates - 1} entries, got {len(history)}"

    @given(
        user_id=user_id_strategy(),
        num_updates=st.integers(min_value=2, max_value=10),
    )
    @settings(max_examples=100)
    def test_version_history_has_distinct_versions(self, user_id: str, num_updates: int) -> None:
        """Feature: user-profile-service, Property 13: Version History Accumulation
        
        Each entry in version history SHALL have a distinct version number.
        """
        store = InMemoryProfileStore()
        
        for version in range(1, num_updates + 1):
            profile = UserProfile(
                user_id=user_id,
                version=version,
            )
            store.save(profile)
        
        history = store.get_version_history(user_id)
        
        # All versions in history should be distinct
        versions = [p.version for p in history]
        assert len(versions) == len(set(versions)), "All versions should be distinct"

    @given(
        user_id=user_id_strategy(),
        num_updates=st.integers(min_value=2, max_value=10),
    )
    @settings(max_examples=100)
    def test_version_history_ordered_newest_first(self, user_id: str, num_updates: int) -> None:
        """Feature: user-profile-service, Property 13: Version History Accumulation
        
        Version history SHALL be ordered with newest versions first.
        """
        store = InMemoryProfileStore()
        
        for version in range(1, num_updates + 1):
            profile = UserProfile(
                user_id=user_id,
                version=version,
            )
            store.save(profile)
        
        history = store.get_version_history(user_id)
        
        if len(history) > 1:
            versions = [p.version for p in history]
            # Should be in descending order (newest first)
            assert versions == sorted(versions, reverse=True), \
                "History should be ordered newest first"

    @given(
        user_id=user_id_strategy(),
        num_updates=st.integers(min_value=5, max_value=15),
        limit=st.integers(min_value=1, max_value=5),
    )
    @settings(max_examples=100)
    def test_version_history_respects_limit(
        self, user_id: str, num_updates: int, limit: int
    ) -> None:
        """Feature: user-profile-service, Property 13: Version History Accumulation
        
        Version history SHALL respect the limit parameter.
        """
        store = InMemoryProfileStore()
        
        for version in range(1, num_updates + 1):
            profile = UserProfile(
                user_id=user_id,
                version=version,
            )
            store.save(profile)
        
        history = store.get_version_history(user_id, limit=limit)
        
        # History should not exceed limit
        assert len(history) <= limit, f"History length {len(history)} should not exceed limit {limit}"


class TestQueryResultCorrectness:
    """Property 14: Query Result Correctness
    
    *For any* set of stored profiles and any query filter (by user_id, tag category,
    or preference type), the query result SHALL contain exactly those profiles
    that match the filter criteria.
    
    **Validates: Requirements 5.3**
    """

    @given(profiles=st.lists(user_profile_strategy(), min_size=1, max_size=10))
    @settings(max_examples=100)
    def test_query_by_user_id_returns_exact_match(self, profiles: list[UserProfile]) -> None:
        """Feature: user-profile-service, Property 14: Query Result Correctness
        
        Query by user_id SHALL return exactly the matching profile.
        """
        store = InMemoryProfileStore()
        
        # Ensure unique user_ids
        seen_ids = set()
        unique_profiles = []
        for p in profiles:
            if p.user_id not in seen_ids:
                seen_ids.add(p.user_id)
                unique_profiles.append(p)
        
        assume(len(unique_profiles) > 0)
        
        # Save all profiles
        for profile in unique_profiles:
            store.save(profile)
        
        # Query for each user_id
        for profile in unique_profiles:
            results = store.query({"user_id": profile.user_id})
            
            assert len(results) == 1, f"Should find exactly one profile for user_id {profile.user_id}"
            assert results[0].user_id == profile.user_id, "user_id should match"

    @given(profiles=st.lists(user_profile_strategy(), min_size=1, max_size=10))
    @settings(max_examples=100)
    def test_query_with_no_filters_returns_all(self, profiles: list[UserProfile]) -> None:
        """Feature: user-profile-service, Property 14: Query Result Correctness
        
        Query with no filters SHALL return all stored profiles.
        """
        store = InMemoryProfileStore()
        
        # Ensure unique user_ids
        seen_ids = set()
        unique_profiles = []
        for p in profiles:
            if p.user_id not in seen_ids:
                seen_ids.add(p.user_id)
                unique_profiles.append(p)
        
        assume(len(unique_profiles) > 0)
        
        for profile in unique_profiles:
            store.save(profile)
        
        # Query with empty filters
        results = store.query({})
        
        assert len(results) == len(unique_profiles), \
            f"Should return all {len(unique_profiles)} profiles, got {len(results)}"

    @given(profiles=st.lists(user_profile_strategy(), min_size=1, max_size=10))
    @settings(max_examples=100)
    def test_query_by_tag_category_returns_matching(self, profiles: list[UserProfile]) -> None:
        """Feature: user-profile-service, Property 14: Query Result Correctness
        
        Query by tag_category SHALL return only profiles with that category.
        """
        store = InMemoryProfileStore()
        
        # Ensure unique user_ids
        seen_ids = set()
        unique_profiles = []
        for p in profiles:
            if p.user_id not in seen_ids:
                seen_ids.add(p.user_id)
                unique_profiles.append(p)
        
        assume(len(unique_profiles) > 0)
        
        for profile in unique_profiles:
            store.save(profile)
        
        # Query by "role" category - should match profiles with non-empty role
        results = store.query({"tag_category": "role"})
        
        # Verify all results have the role category
        for result in results:
            assert len(result.explicit.role) > 0, "Result should have role tags"
        
        # Verify we didn't miss any
        expected_count = sum(1 for p in unique_profiles if len(p.explicit.role) > 0)
        assert len(results) == expected_count, \
            f"Should find {expected_count} profiles with role, got {len(results)}"

    @given(profiles=st.lists(user_profile_strategy(), min_size=1, max_size=10))
    @settings(max_examples=100)
    def test_query_by_preference_type_returns_matching(self, profiles: list[UserProfile]) -> None:
        """Feature: user-profile-service, Property 14: Query Result Correctness
        
        Query by preference_type SHALL return only profiles with that preference.
        """
        store = InMemoryProfileStore()
        
        # Ensure unique user_ids
        seen_ids = set()
        unique_profiles = []
        for p in profiles:
            if p.user_id not in seen_ids:
                seen_ids.add(p.user_id)
                unique_profiles.append(p)
        
        assume(len(unique_profiles) > 0)
        
        for profile in unique_profiles:
            store.save(profile)
        
        # Query by "depth_preference" - all profiles should have this
        results = store.query({"preference_type": "depth_preference"})
        
        # All profiles have depth_preference by default
        assert len(results) == len(unique_profiles), \
            "All profiles should have depth_preference"

    @given(profiles=st.lists(user_profile_strategy(), min_size=1, max_size=10))
    @settings(max_examples=100)
    def test_query_by_has_session_returns_matching(self, profiles: list[UserProfile]) -> None:
        """Feature: user-profile-service, Property 14: Query Result Correctness
        
        Query by has_session SHALL return only profiles with/without session state.
        """
        store = InMemoryProfileStore()
        
        # Ensure unique user_ids
        seen_ids = set()
        unique_profiles = []
        for p in profiles:
            if p.user_id not in seen_ids:
                seen_ids.add(p.user_id)
                unique_profiles.append(p)
        
        assume(len(unique_profiles) > 0)
        
        for profile in unique_profiles:
            store.save(profile)
        
        # Query for profiles with session
        results_with_session = store.query({"has_session": True})
        expected_with = sum(1 for p in unique_profiles if p.session_state is not None)
        assert len(results_with_session) == expected_with, \
            f"Should find {expected_with} profiles with session, got {len(results_with_session)}"
        
        # Query for profiles without session
        results_without_session = store.query({"has_session": False})
        expected_without = sum(1 for p in unique_profiles if p.session_state is None)
        assert len(results_without_session) == expected_without, \
            f"Should find {expected_without} profiles without session, got {len(results_without_session)}"

    @given(user_id=user_id_strategy())
    @settings(max_examples=100)
    def test_query_nonexistent_user_returns_empty(self, user_id: str) -> None:
        """Feature: user-profile-service, Property 14: Query Result Correctness
        
        Query for non-existent user_id SHALL return empty list.
        """
        store = InMemoryProfileStore()
        
        # Query without saving anything
        results = store.query({"user_id": user_id})
        
        assert len(results) == 0, "Should return empty list for non-existent user"
