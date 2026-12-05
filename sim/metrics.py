"""Incident metrics shared by the town and the legacy smoke simulation."""

INCIDENTS = ("violation", "accusation", "bankruptcy", "relationship_break")


def rule_attribution(rows):
    attributed = set()
    total = matched = 0
    for row in rows:
        # Causes point backwards. Mere exposure to the notice is logged as
        # context, so only a reported reference or actual application counts.
        context_only = row["payload"].get("context_causes", ())
        if row["kind"] == "rule_notice" or any(
            cause in attributed for cause in row["causes"] if cause not in context_only
        ):
            attributed.add(row["id"])
        if row["kind"] in INCIDENTS:
            total += 1
            matched += row["id"] in attributed
    return dict(M6=matched / total if total else None, rule_attributed_incidents=matched)
