"""Property-based tests for ExplicitTagManager.

Feature: user-profile-service

Tests for:
- Property 1: Tag Round-Trip Consistency
- Property 2: Tag Update Preserves Structure
- Property 3: Tag Deletion Removes Tag
- Property 4: Hierarchical Category Organization

**Validates: Requirements 1.1, 1.2, 1.3, 1.4, 1.5**
"""

from datetime import datetime
from typing import Any

import pytest
from hypothesis import given, settings, strategies as st, assume

from src.user_profile.tag_manager import ExplicitTag, ExplicitTagManager


# ============== Strategies ==============

# Valid characters for category and name (alphanumeric and underscore)
VALID_CHARS = st.characters(whitelist_categories=('L', 'N'), whitelist_characters='_')


@st.composite
def category_strategy(draw: st.DrawFn) -> str:
    """Generate a valid category string, possibly hierarchical."""
    # Generate 1-3 category parts
    num_parts = draw(st.integers(min_value=1, max_value=3))
    parts = []
    for _ in range(num_parts):
        part = draw(st.text(min_size=1, max_size=15, alphabet=VALID_CHARS))
        parts.append(part)
    return "/".join(parts)


@st.composite
def tag_name_strategy(draw: st.DrawFn) -> str:
    """Generate a valid tag name."""
    return draw(st.text(min_size=1, max_size=20, alphabet=VALID_CHARS))


@st.composite
def tag_value_strategy(draw: st.DrawFn) -> Any:
    """Generate a valid tag value."""
    return draw(st.one_of(
        st.text(max_size=50),
        st.integers(min_value=-1000, max_value=1000),
        st.floats(min_value=-1000, max_value=1000, allow_nan=False, allow_infinity=False),
        st.booleans(),
        st.lists(st.text(max_size=20), max_size=5),
    ))


@st.composite
def metadata_strategy(draw: st.DrawFn) -> dict[str, Any]:
    """Generate valid metadata."""
    return draw(st.dictionaries(
        keys=st.text(min_size=1, max_size=10, alphabet=VALID_CHARS),
        values=st.one_of(st.text(max_size=20), st.integers(), st.booleans()),
        max_size=3,
    ))


@st.composite
def explicit_tag_strategy(draw: st.DrawFn) -> ExplicitTag:
    """Generate a random valid ExplicitTag."""
    return ExplicitTag(
        category=draw(category_strategy()),
        name=draw(tag_name_strategy()),
        value=draw(tag_value_strategy()),
        metadata=draw(metadata_strategy()),
    )


@st.composite
def user_id_strategy(draw: st.DrawFn) -> str:
    """Generate a valid user ID."""
    return draw(st.text(min_size=1, max_size=30, alphabet=VALID_CHARS))


# ============== Property Tests ==============

class TestTagRoundTripConsistency:
    """Property 1: Tag Round-Trip Consistency
    
    *For any* valid explicit tag with category, name, value, and metadata,
    creating the tag and then querying it SHALL return an equivalent tag
    with all original fields preserved including timestamps.
    
    **Validates: Requirements 1.1, 1.4**
    """

    @given(user_id=user_id_strategy(), tag=explicit_tag_strategy())
    @settings(max_examples=100)
    def test_create_then_get_returns_equivalent_tag(
        self, user_id: str, tag: ExplicitTag
    ) -> None:
        """Feature: user-profile-service, Property 1: Tag Round-Trip Consistency
        
        Creating a tag and then retrieving it should return an equivalent tag.
        """
        manager = ExplicitTagManager()
        
        # Create the tag
        created_tag = manager.create_tag(user_id, tag)
        
        # Retrieve the tag
        retrieved_tag = manager.get_tag(user_id, tag.category, tag.name)
        
        # Verify round-trip consistency
        assert retrieved_tag is not None, "Tag should be retrievable after creation"
        assert retrieved_tag.category == tag.category, "Category should be preserved"
        assert retrieved_tag.name == tag.name, "Name should be preserved"
        assert retrieved_tag.value == tag.value, "Value should be preserved"
        assert retrieved_tag.metadata == tag.metadata, "Metadata should be preserved"
        
        # Timestamps should be set
        assert retrieved_tag.created_at is not None, "created_at should be set"
        assert retrieved_tag.updated_at is not None, "updated_at should be set"

    @given(user_id=user_id_strategy(), tag=explicit_tag_strategy())
    @settings(max_examples=100)
    def test_create_then_list_contains_tag(
        self, user_id: str, tag: ExplicitTag
    ) -> None:
        """Feature: user-profile-service, Property 1: Tag Round-Trip Consistency
        
        Creating a tag and then listing tags should include the created tag.
        """
        manager = ExplicitTagManager()
        
        # Create the tag
        manager.create_tag(user_id, tag)
        
        # List all tags
        all_tags = manager.list_tags(user_id)
        
        # Verify the tag is in the list
        assert len(all_tags) >= 1, "Should have at least one tag"
        
        # Find the created tag
        found = False
        for t in all_tags:
            if t.category == tag.category and t.name == tag.name:
                assert t.value == tag.value, "Value should match"
                found = True
                break
        
        assert found, "Created tag should be in the list"


class TestTagUpdatePreservesStructure:
    """Property 2: Tag Update Preserves Structure
    
    *For any* existing explicit tag and any valid new value, updating the tag
    SHALL result in the tag having the new value while preserving the category
    and name, and the updated_at timestamp SHALL be greater than or equal to
    the previous updated_at.
    
    **Validates: Requirements 1.2**
    """

    @given(
        user_id=user_id_strategy(),
        tag=explicit_tag_strategy(),
        new_value=tag_value_strategy(),
    )
    @settings(max_examples=100)
    def test_update_preserves_category_and_name(
        self, user_id: str, tag: ExplicitTag, new_value: Any
    ) -> None:
        """Feature: user-profile-service, Property 2: Tag Update Preserves Structure
        
        Updating a tag should preserve category and name while changing value.
        """
        manager = ExplicitTagManager()
        
        # Create the tag
        created_tag = manager.create_tag(user_id, tag)
        original_category = created_tag.category
        original_name = created_tag.name
        original_updated_at = created_tag.updated_at
        
        # Update the tag
        updated_tag = manager.update_tag(user_id, tag.category, tag.name, new_value)
        
        # Verify structure is preserved
        assert updated_tag is not None, "Update should return the tag"
        assert updated_tag.category == original_category, "Category should be preserved"
        assert updated_tag.name == original_name, "Name should be preserved"
        assert updated_tag.value == new_value, "Value should be updated"
        
        # Timestamp should be updated
        assert updated_tag.updated_at >= original_updated_at, \
            "updated_at should be >= original"


class TestTagDeletionRemovesTag:
    """Property 3: Tag Deletion Removes Tag
    
    *For any* user profile containing explicit tags, deleting a tag by category
    and name SHALL result in that tag no longer being present in subsequent queries.
    
    **Validates: Requirements 1.3**
    """

    @given(user_id=user_id_strategy(), tag=explicit_tag_strategy())
    @settings(max_examples=100)
    def test_delete_removes_tag_from_queries(
        self, user_id: str, tag: ExplicitTag
    ) -> None:
        """Feature: user-profile-service, Property 3: Tag Deletion Removes Tag
        
        Deleting a tag should remove it from all subsequent queries.
        """
        manager = ExplicitTagManager()
        
        # Create the tag
        manager.create_tag(user_id, tag)
        
        # Verify it exists
        assert manager.get_tag(user_id, tag.category, tag.name) is not None
        
        # Delete the tag
        deleted = manager.delete_tag(user_id, tag.category, tag.name)
        
        # Verify deletion was successful
        assert deleted is True, "Delete should return True for existing tag"
        
        # Verify tag is no longer retrievable
        assert manager.get_tag(user_id, tag.category, tag.name) is None, \
            "Tag should not be retrievable after deletion"
        
        # Verify tag is not in list
        all_tags = manager.list_tags(user_id)
        for t in all_tags:
            assert not (t.category == tag.category and t.name == tag.name), \
                "Deleted tag should not appear in list"

    @given(user_id=user_id_strategy(), tag=explicit_tag_strategy())
    @settings(max_examples=100)
    def test_delete_nonexistent_returns_false(
        self, user_id: str, tag: ExplicitTag
    ) -> None:
        """Feature: user-profile-service, Property 3: Tag Deletion Removes Tag
        
        Deleting a non-existent tag should return False.
        """
        manager = ExplicitTagManager()
        
        # Try to delete a tag that doesn't exist
        deleted = manager.delete_tag(user_id, tag.category, tag.name)
        
        assert deleted is False, "Delete should return False for non-existent tag"


class TestHierarchicalCategoryOrganization:
    """Property 4: Hierarchical Category Organization
    
    *For any* set of tags with hierarchical categories (e.g., "preference/food/cuisine"),
    the tag hierarchy query SHALL return a tree structure where each tag is correctly
    nested under its parent category.
    
    **Validates: Requirements 1.5**
    """

    @given(user_id=user_id_strategy(), tags=st.lists(explicit_tag_strategy(), min_size=1, max_size=10))
    @settings(max_examples=100)
    def test_hierarchy_contains_all_tags(
        self, user_id: str, tags: list[ExplicitTag]
    ) -> None:
        """Feature: user-profile-service, Property 4: Hierarchical Category Organization
        
        The hierarchy should contain all created tags in their correct positions.
        """
        manager = ExplicitTagManager()
        
        # Create all tags
        for tag in tags:
            manager.create_tag(user_id, tag)
        
        # Get hierarchy
        hierarchy = manager.get_tag_hierarchy(user_id)
        
        # Verify each tag is in the hierarchy at the correct position
        for tag in tags:
            parts = tag.get_category_parts()
            current = hierarchy
            
            # Navigate to the correct position in hierarchy
            for part in parts:
                assert part in current, f"Category part '{part}' should be in hierarchy"
                current = current[part]
            
            # Verify _tags exists at this level
            assert "_tags" in current, f"_tags should exist at category {tag.category}"
            
            # Verify the tag is in _tags
            tag_names = [t["name"] for t in current["_tags"]]
            assert tag.name in tag_names, \
                f"Tag '{tag.name}' should be in _tags at category {tag.category}"

    @given(user_id=user_id_strategy())
    @settings(max_examples=100)
    def test_hierarchy_structure_for_nested_categories(self, user_id: str) -> None:
        """Feature: user-profile-service, Property 4: Hierarchical Category Organization
        
        Nested categories should create proper tree structure.
        """
        manager = ExplicitTagManager()
        
        # Create tags with nested categories
        tag1 = ExplicitTag(category="preference", name="general", value="test1")
        tag2 = ExplicitTag(category="preference/food", name="cuisine", value="chinese")
        tag3 = ExplicitTag(category="preference/food/spicy", name="level", value="high")
        
        manager.create_tag(user_id, tag1)
        manager.create_tag(user_id, tag2)
        manager.create_tag(user_id, tag3)
        
        hierarchy = manager.get_tag_hierarchy(user_id)
        
        # Verify structure
        assert "preference" in hierarchy
        assert "_tags" in hierarchy["preference"]
        assert "food" in hierarchy["preference"]
        assert "_tags" in hierarchy["preference"]["food"]
        assert "spicy" in hierarchy["preference"]["food"]
        assert "_tags" in hierarchy["preference"]["food"]["spicy"]
        
        # Verify tag placement
        pref_tags = [t["name"] for t in hierarchy["preference"]["_tags"]]
        assert "general" in pref_tags
        
        food_tags = [t["name"] for t in hierarchy["preference"]["food"]["_tags"]]
        assert "cuisine" in food_tags
        
        spicy_tags = [t["name"] for t in hierarchy["preference"]["food"]["spicy"]["_tags"]]
        assert "level" in spicy_tags
