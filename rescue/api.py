import json
import logging
from copy import deepcopy
from pathlib import Path
from time import monotonic

from fastapi import FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from pydantic import Field
from sqlalchemy import text

from .db import Day, Session
from .intake import Offer, provider_mode, update_intake
from .optimizer import balances
from .seed import MATRIX, MESSAGE, REPLY, new_day
from .workflow import Revision, intake_tools, lock_day, queue_plan, record

app = FastAPI(title="Food Rescue Dispatch Copilot")
logger = logging.getLogger("uvicorn.error")


@app.middleware("http")
async def request_log(request: Request, call_next):
    start = monotonic()
    response = await call_next(request)
    if request.url.path.startswith("/api"):
        logger.info(json.dumps({"event": "request", "method": request.method,
                                "path": request.url.path, "status": response.status_code,
                                "ms": round((monotonic() - start) * 1000)}))
    return response


class Message(Revision):
    message: str = Field(min_length=1, max_length=4000)


class Confirmation(Revision):
    offer: Offer


class PlanCommand(Revision):
    version: int = Field(ge=1)


def conflict(message):
    raise HTTPException(409, message)


def current(day, revision):
    if day["revision"] != revision:
        conflict("Dispatch changed. Refresh and review the latest state.")


@app.get("/healthz")
def health():
    with Session() as session:
        session.execute(text("SELECT 1 FROM dispatch_days WHERE id = 1"))
    return {"status": "ok"}


@app.get("/api/day")
def read_day():
    with Session() as session:
        day = session.get(Day, 1).state
    return {**day, "mode": provider_mode(), "fixture": {"message": MESSAGE, "reply": REPLY}}


@app.post("/api/reset")
def reset(command: Revision):
    with Session.begin() as session:
        row = lock_day(session)
        current(row.state, command.revision)
        row.state = {**new_day(), "revision": command.revision + 1}
    return {"status": "reset"}


@app.post("/api/intake")
def submit_message(command: Message):
    with Session() as session:
        day = session.get(Day, 1).state
        current(day, command.revision)
        if day["intake"] and day["intake"]["offer"]:
            conflict("The offer has already been confirmed. Reset the demo to enter a new offer.")
    mode = provider_mode()
    try:
        intake = update_intake(deepcopy(day["intake"]), command.message, mode)
    except Exception as error:
        logger.warning(json.dumps({"event": "extraction_failed", "type": type(error).__name__}))
        raise HTTPException(502, "Extraction could not complete. Retry or check the Gemini configuration.") from error
    with Session.begin() as session:
        row = lock_day(session)
        current(row.state, command.revision)
        day = deepcopy(row.state)
        day.update(intake=intake, revision=day["revision"] + 1)
        record(day, "extract_donation", {"provider": mode, "clarification": intake["question"]})
        row.state = day
    return intake


@app.post("/api/confirm")
def confirm(command: Confirmation):
    with Session.begin() as session:
        row = lock_day(session)
        day = deepcopy(row.state)
        current(day, command.revision)
        intake = day["intake"]
        if not intake or intake["offer"]:
            conflict("A submitted, unconfirmed intake is required.")
        offer = command.offer.model_dump()
        for key, value in offer.items():
            previous = intake["facts"].get(key, {}).get("value")
            if value != previous:
                intake["corrections"].append({"field": key, "previous": previous, "confirmed": value})
        intake.update(offer=offer, question=None)
        day["revision"] += 1
        record(day, "confirm_intake", {"offer": offer, "corrections": intake["corrections"]})
        intake_tools(session, day)
        row.state = day
    return day["job"]


@app.post("/api/retry")
def retry(command: Revision):
    with Session.begin() as session:
        row = lock_day(session)
        day = deepcopy(row.state)
        current(day, command.revision)
        if not day["job"] or day["job"]["status"] != "failed":
            conflict("Only failed planning jobs can be retried.")
        queue_plan(session, day)
        row.state = day
    return day["job"]


@app.post("/api/approve")
def approve(command: PlanCommand):
    with Session.begin() as session:
        row = lock_day(session)
        day = deepcopy(row.state)
        current(day, command.revision)
        if day["pending"] != command.version:
            conflict("This draft is no longer pending approval.")
        plan = day["plans"][command.version - 1]
        if plan["revision"] != command.revision:
            conflict("Availability changed after this draft was generated.")
        if day["active"]:
            day["plans"][day["active"] - 1]["state"] = "superseded"
        plan["state"] = "approved"
        day.update(active=command.version, pending=None, revision=day["revision"] + 1)
        record(day, "approve_plan", {"version": command.version})
        record(day, "notification_simulated", {
            "version": command.version, "drivers": [r["driver"] for r in plan["routes"]],
            "message": f'Plan v{command.version} published in simulation. {plan["unassigned"]} boxes unassigned.',
        })
        row.state = day
    return {"version": command.version}


@app.post("/api/stops/{stop_id}/complete")
def complete(stop_id: str, command: PlanCommand):
    with Session.begin() as session:
        row = lock_day(session)
        day = deepcopy(row.state)
        current(day, command.revision)
        if day["active"] != command.version:
            conflict("Only the active plan can be completed.")
        plan = day["plans"][command.version - 1]
        if plan["state"] != "approved":
            conflict("Approve the revised plan before completing stops.")
        route = next((r for r in plan["routes"] if any(s["id"] == stop_id for s in r["stops"])), None)
        if route is None:
            raise HTTPException(404, "Stop not found")
        finished = {s["id"] for s in day["completed"] if s["version"] == command.version}
        stop = next((s for s in route["stops"] if s["id"] not in finished), None)
        if stop is None or stop["id"] != stop_id:
            conflict("Complete stops in route order.")
        driver = next(d for d in day["drivers"] if d["id"] == route["driver"])
        load = day["loads"].get(driver["id"])
        if driver["canceled"]:
            conflict("The driver is unavailable.")
        prior = next((s for s in reversed(day["completed"])
                      if s["driver"] == driver["id"] and s["version"] == command.version), None)
        earliest = prior["minute"] + MATRIX[prior["site"]][stop["site"]] if prior else stop["minute"]
        arrival = max(day["now"], stop["minute"], earliest)
        if stop["kind"] == "pickup":
            if load is not None or stop["boxes"] > balances(day)[1]:
                conflict("Pickup inventory changed.")
            if arrival > min(driver["end"], day["intake"]["offer"]["latest"]):
                conflict("Pickup window closed.")
            day["loads"][driver["id"]] = {"boxes": stop["boxes"], "at": stop["site"]}
        else:
            recipient = next(r for r in day["recipients"] if r["id"] == stop["site"])
            if load is None or load["boxes"] < stop["boxes"]:
                conflict("Boxes must be onboard before delivery.")
            if arrival > min(driver["end"], recipient["closes"]):
                conflict("Delivery window closed.")
            load.update(boxes=load["boxes"] - stop["boxes"], at=stop["site"])
        day["now"] = arrival
        day["completed"].append({**stop, "minute": arrival, "version": command.version})
        day["revision"] += 1
        record(day, "complete_stop", day["completed"][-1])
        row.state = day
    return {"status": "complete"}


@app.post("/api/drivers/{driver_id}/cancel")
def cancel(driver_id: str, command: Revision):
    with Session.begin() as session:
        row = lock_day(session)
        day = deepcopy(row.state)
        driver = next((d for d in day["drivers"] if d["id"] == driver_id), None)
        if driver is None:
            raise HTTPException(404, "Driver not found")
        if driver["canceled"]:
            return {"status": "already_canceled"}
        current(day, command.revision)
        if not day["active"]:
            conflict("Approve the initial plan first.")
        driver["canceled"] = True
        day["revision"] += 1
        day["plans"][day["active"] - 1]["state"] = "suspended"
        record(day, "cancel_driver", {"driver": driver_id, "load": day["loads"].get(driver_id)})
        queue_plan(session, day)
        row.state = day
    return day["job"]


if Path("dashboard/dist").is_dir():
    app.mount("/", StaticFiles(directory="dashboard/dist", html=True), name="dashboard")
