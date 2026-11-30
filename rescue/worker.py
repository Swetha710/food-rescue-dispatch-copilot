import json
import logging
import time
from copy import deepcopy

from sqlalchemy import select

from .db import Job, Session
from .optimizer import solve
from .workflow import lock_day, record

logger = logging.getLogger(__name__)


def run_one():
    # Keep the claim and result atomic. A crash releases both locks and rolls back the job.
    with Session.begin() as session:
        row = lock_day(session)
        job = session.scalars(select(Job).where(Job.status == "queued").order_by(Job.id)
                              .limit(1).with_for_update(skip_locked=True)).first()
        if job is None:
            return False
        day = deepcopy(row.state)
        if day["revision"] != job.revision or not day["job"] or day["job"]["id"] != job.id:
            job.status = "superseded"
            return True
        try:
            plan = solve(job.snapshot)
        except Exception:
            logger.exception(json.dumps({"event": "planning_failed", "job": job.id}))
            job.status = "failed"
            day["job"]["status"] = "failed"
            record(day, "planning_failed", {"job_id": job.id})
        else:
            plan.update(version=len(day["plans"]) + 1, revision=day["revision"], state="draft",
                        previous=day["active"])
            day["plans"].append(plan)
            day["pending"] = plan["version"]
            job.status = "finished"
            day["job"]["status"] = "finished"
            record(day, "draft_ready", {"version": plan["version"], "status": plan["status"],
                                       "assigned": plan["assigned"], "unassigned": plan["unassigned"]})
            logger.info(json.dumps({"event": "draft_ready", "job": job.id, "version": plan["version"]}))
        row.state = day
        return True


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    while True:
        try:
            if run_one():
                continue
        except Exception:
            logger.exception(json.dumps({"event": "worker_loop_failed"}))
        time.sleep(0.5)
