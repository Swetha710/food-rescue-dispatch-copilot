from copy import deepcopy
from datetime import datetime, timezone

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field
from sqlalchemy import select

from .db import Day, Job


class Revision(BaseModel):
    revision: int = Field(ge=0)


def record(day, name, outcome):
    day["activity"].append({"name": name, "outcome": outcome,
                            "timestamp": datetime.now(timezone.utc).isoformat()})


def lock_day(session):
    return session.scalars(select(Day).where(Day.id == 1).with_for_update()).one()


def queue_plan(session, day):
    day["pending"] = None
    snapshot = deepcopy({key: day[key] for key in ("now", "locations", "recipients", "drivers", "completed", "loads")})
    snapshot["intake"] = {"offer": deepcopy(day["intake"]["offer"])}
    job = Job(day_id=1, revision=day["revision"], status="queued", snapshot=snapshot)
    session.add(job)
    session.flush()
    day["job"] = {"id": job.id, "status": "queued"}
    return {"job_id": job.id, "status": "queued"}


def intake_tools(session, day):
    def recipient_capacity(handling: str):
        used = {}
        for stop in day["completed"]:
            if stop["kind"] == "delivery":
                used[stop["site"]] = used.get(stop["site"], 0) + stop["boxes"]
        return [{**r, "remaining": r["capacity"] - used.get(r["id"], 0)}
                for r in day["recipients"] if handling in r["accepts"]]

    def driver_availability(handling: str):
        return [d for d in day["drivers"]
                if not d["canceled"] and d["end"] >= day["now"] and handling in d["handles"]]

    def request_draft_plan(revision: int):
        if day["intake"]["offer"] is None or revision != day["revision"]:
            raise ValueError("A current confirmed offer is required")
        return queue_plan(session, day)

    tools = [
        (recipient_capacity, "Read recipient capacity and operating windows", {"handling": day["intake"]["offer"]["handling"]}),
        (driver_availability, "Read qualified driver availability", {"handling": day["intake"]["offer"]["handling"]}),
        (request_draft_plan, "Queue a draft for the current confirmed offer", {"revision": day["revision"]}),
    ]
    for function, description, inputs in tools:
        tool = StructuredTool.from_function(function, description=description)
        record(day, tool.name, {"inputs": inputs, "result": tool.invoke(inputs)})
