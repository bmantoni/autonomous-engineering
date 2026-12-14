def validation_result(state, matches):
    if not matches:
        return {"valid": False, "error": "Missing or stale progress.md"}

    milestones = state["milestones"]
    return {
        "valid": True,
        "repository": state["repository"],
        "issue": state["issue"],
        "status": state["status"],
        "revision": state["revision"],
        "next": state["next"],
        "verified": sum(item["status"] == "VERIFIED" for item in milestones),
        "total": len(milestones),
    }
