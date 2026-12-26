"""A local proposal ledger. It attests to supplied references, never authorizes changes."""

from common import check, digest, dump, stamp, tag

NEXT = {
    "proposed": {"reviewed", "rejected"},
    "reviewed": {"released", "rejected"},
    "released": {"used", "rolled_back"},
    "used": {"benefit_verified", "rolled_back"},
    "benefit_verified": {"rolled_back"},
}
FIELDS = {"hypothesis", "change", "measure", "guardrail", "stop", "rollback"}


def create(proposal, run, when):
    item = dict(
        schema="flow.action/v1", source=run, proposal=proposal, created=when, history=[]
    )
    item["id"] = digest(dump(item).encode())[:24]
    item["state"] = "proposed"
    return validate(item)


def validate(item):
    check(
        set(item)
        == {"schema", "source", "proposal", "created", "history", "id", "state"}
        and item["schema"] == "flow.action/v1",
        "Invalid action document",
    )
    tag(item["source"])
    check(
        set(item["proposal"]) == FIELDS
        and all(isinstance(v, str) and v.strip() for v in item["proposal"].values()),
        "Proposal is incomplete",
    )
    seed = {k: item[k] for k in ("schema", "source", "proposal", "created")}
    check(
        digest(dump(dict(seed, history=[])).encode())[:24] == item["id"],
        "Proposal changed. Create a fresh review",
    )
    before = stamp(item["created"])
    state = "proposed"
    refs = set()
    for h in item["history"]:
        check(set(h) == {"state", "at", "actor", "ref", "reason"}, "Invalid history")
        after = stamp(h["at"])
        check(
            before <= after and h["state"] in NEXT.get(state, set()),
            "Invalid transition or order",
        )
        check(
            h["actor"] in ("human", "llm")
            and (h["actor"] == "human" or h["state"] in ("reviewed", "rejected")),
            "A human must attest release, use, benefit or rollback",
        )
        check(
            tag(h["ref"]) not in refs
            and isinstance(h["reason"], str)
            and 1 <= len(h["reason"].strip()) <= 500,
            "Supply distinct evidence and a reason",
        )
        refs.add(h["ref"])
        state = h["state"]
        before = after
    check(state == item["state"], "History disagrees with status")
    return item


def advance(item, state, actor, ref, reason, at):
    validate(item)
    event = dict(state=state, actor=actor, ref=ref, reason=reason, at=at)
    return validate(dict(item, state=state, history=[*item["history"], event]))
