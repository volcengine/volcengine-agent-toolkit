"""Summarize one regional allowlist inventory from already collected responses."""


def binding_coverage(group_ids, details, target, listing_complete):
    listed = set(group_ids)
    verified, bound = set(), set()
    for group_id in listed:
        members = details.get(group_id, {}).get("AssociatedInstances")
        if not isinstance(members, list) or not all(
            isinstance(item, dict) and item.get("InstanceId") for item in members
        ):
            continue
        verified.add(group_id)
        if any(item["InstanceId"] == target for item in members):
            bound.add(group_id)
    return {
        "total": len(listed) if listing_complete else None,
        "verified": len(verified),
        "pending_listed": sorted(listed - verified),
        "bound": sorted(bound),
    }
