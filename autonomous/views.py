def task_view(command, doc):
    if command == "history":
        return {"events": [
            {"revision": revision, "at": event["at"], "action": event["action"]}
            for revision, event in enumerate(doc["events"], 1)
        ]}

    state = doc["state"]
    milestones = state["milestones"]
    return {
        "repository": state["repository"],
        "issue": state["issue"],
        "status": state["status"],
        "revision": state["revision"],
        "next": state["next"],
        "verified": sum(item["status"] == "VERIFIED" for item in milestones),
        "total": len(milestones),
    }
