from datetime import datetime, timedelta
from src.user_profile.models import ProfileElement, ProfileLayer, UserProfile
from src.user_profile.updater import ProfileUpdater, UpdateType
from src.user_profile.store import InMemoryProfileStore

# Simulate the exact failing test case
print("--- Simulating exact failing test case ---")

user_id = '0'
value1 = 0.0
value2 = 0.5  # This is the failing value!
key = 'implicit/depth_preference'
layer = ProfileLayer.IMPLICIT

store = InMemoryProfileStore()
updater = ProfileUpdater(store=store)

# First, add the element (no event handler yet)
element1 = ProfileElement(
    key=key,
    value=value1,
    layer=layer,
    confidence=0.8,
    source='test',
    updated_at=datetime.now(),
)
print(f"First update: key={element1.key}, value={element1.value}")
profile1 = updater.apply_update(user_id, element1)
print(f"After first update: depth_pref={profile1.behavioral.depth_preference.value}")

# Check store
profile_in_store = store.load(user_id)
print(f"Profile in store: {profile_in_store is not None}")

# Track events for the update
emitted_events = []
def event_handler(event):
    emitted_events.append(event)
    print(f"  -> Event: {event.update_type}, key={event.element_key}, old={event.old_value}, new={event.new_value}")

updater.register_event_handler(event_handler)

# Update the element with a later timestamp
element2 = ProfileElement(
    key=key,
    value=value2,
    layer=layer,
    confidence=0.9,
    source='test_update',
    updated_at=datetime.now() + timedelta(seconds=1),
)
print(f"\nSecond update: key={element2.key}, value={element2.value}")

# Manually trace what apply_update does
print("\n--- Tracing apply_update ---")
profile = store.load(user_id)
print(f"1. Profile from store: {profile is not None}")
if profile is None:
    profile = UserProfile(user_id=user_id)
    print(f"   Created new profile")

current_elements = profile.get_all_elements()
lookup_key = updater._normalize_key_for_lookup(element2.key)
print(f"2. Lookup key: {lookup_key}")

if lookup_key in current_elements:
    existing = current_elements[lookup_key]
    print(f"3. Existing element: value={existing.value}")
    print(f"   Incoming element: value={element2.value}")
    
    resolved = updater.resolve_conflict(existing, element2)
    print(f"4. Resolved: value={resolved.value}")
    print(f"5. Value changed? {resolved.value != existing.value}")
    print(f"   existing.value={existing.value}, resolved.value={resolved.value}")
    
    if resolved.value != existing.value:
        print(f"   -> Will emit ELEMENT_UPDATED")
    else:
        print(f"   -> No change, will return early (NO EVENT!)")

# Now actually call apply_update
profile2 = updater.apply_update(user_id, element2)

print(f"\nEvents emitted: {len(emitted_events)}")
print(f"Expected: 1")
print(f"Match: {len(emitted_events) == 1}")
