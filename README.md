# Food Rescue Dispatch Copilot

A coordinator dashboard for converting a donor message into an auditable dispatch plan. The seeded demo starts with 80 boxes from Juniper Bakery. After one delivery and a driver cancellation, the revised plan covers 60 boxes, including 20 already delivered. The other 20 are still at the bakery when its pickup window closes.

## Run locally

```sh
cp .env.example .env
docker compose up --build
```

Open <http://localhost:8080>. Compose runs the migration before starting the API and planning worker. With an empty `GEMINI_API_KEY`, the dashboard runs the deterministic text fixture. Set `GEMINI_API_KEY` in `.env` and run `docker compose up -d api` to recreate the API container with live extraction enabled. `GEMINI_MODEL` selects a Gemini Developer API model that supports structured outputs. Plan review and approval work the same way in both modes.

### Run without Docker

With a local PostgreSQL database, Python 3.12, and Node 22 available:

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
export DATABASE_URL='postgresql+psycopg://rescue:rescue@localhost:5432/rescue'
alembic upgrade head
(cd dashboard && npm ci && npm run build)
```

From the repository root, run `python -m rescue.worker` and `uvicorn rescue.api:app --no-access-log` in separate terminals that share the same environment. Open <http://localhost:8000>. The API also exposes interactive documentation at <http://localhost:8000/docs>. For frontend development, run `npm run dev` from `dashboard/` while the API is running.

## Three-minute interview demo

1. **0:00–0:45** Select **Use bakery sample**, then **Extract donation**. Point out the quantity and evidence excerpts. The ready time lacks AM/PM, and the donor provided no pickup deadline. Select **Use sample reply** and **Send clarification**. Refresh the page to show that the intake is persisted.
2. **0:45–1:25** Select **Confirm & draft plan**. Open **Activity** to inspect the recipient, driver, and plan request tools. Return to **Routes** and approve v1. The route list and map show all 80 boxes covered.
3. **1:25–2:15** In Maya Chen’s route, complete the bakery pickup and the Harbor Pantry delivery. Leave Eli Brooks’s pickup untouched and select **Cancel driver** on his route. The simulation clock moves with completed stops. At 18:12, Maya has delivered 20 and has 40 onboard. Eli’s 20 boxes remain at the bakery after its 18:10 pickup deadline.
4. **2:15–3:00** Review v2, the 20 unassigned boxes, the reason, and the comparison against v1. Approve the revised plan. Open **Activity** and expand the latest simulated notification. Select **Reset demo** to replay.

## Architecture

```mermaid
flowchart LR
    UI[React and TypeScript dashboard] <--> API[FastAPI]
    API --> Intake[Evidence validation and review]
    Intake --> Provider[LangChain Gemini or deterministic fixture]
    API --> Tools[Typed lookup and draft request tools]
    Tools --> PG[(PostgreSQL day state and jobs)]
    API --> PG
    PG --> Worker[Python planning worker]
    Worker --> SAT[OR-Tools CP-SAT]
    SAT --> Worker
    Worker --> PG
```

The planner enumerates ordered stop patterns for each vehicle and rejects patterns that miss pickup, recipient, or shift windows or violate handling eligibility. CP-SAT selects at most one pattern per driver. Integer quantities can split an offer across sites or split one site’s capacity across drivers. Pattern-level capacity and shared recipient and donor bounds prevent over-allocation. The objective gives each additional box a weight greater than the maximum possible travel cost. It then minimizes travel for equal coverage. A timed-out feasible incumbent is labeled `FEASIBLE`. If there is no usable solution, the worker records a failure and the dashboard allows a retry.

The day row is the transaction boundary for a single donation. The current approved version owns the pending capacity reservation. Approval locks the day, verifies the revision and pending version, and atomically swaps that reservation. Completion moves boxes from donor inventory to driver custody and finally to recipient inventory. Cancellation suspends the approved route and queues a fresh snapshot in the same transaction. A canceled driver with an onboard load retains custody at the last recorded stop until a coordinator can arrange a handoff. The solver separately accounts for supply at the donor and onboard supply. The worker holds the day lock during a bounded solve, which makes queue recovery transactional and serializes mutations for the demo.

The model parses untrusted messages into a typed record. Evidence must occur verbatim in the submitted message, and timing roles, quantities, and handling values are checked by the application. The coordinator can edit the offer and sees original excerpts. The backend invokes the narrow LangChain tools after human confirmation and stores the inputs and outcomes. Model output cannot invoke state-changing endpoints.

This slice supports one seeded donor, three recipients, one pickup per vehicle, ambient or chilled handling, a same-day simulation clock, and a keyless schematic map. Route paths omit service times and return-to-depot travel. Pattern enumeration is a practical fit for the small seed and grows factorially with recipient count. A larger system would need a scalable routing formulation, independent day/tenant access controls, and an explicit handoff workflow. The application persists a single shared demo and has no login. Keep it on localhost or behind private access. Notifications are simulated. Intake supports text.

## Checks and benchmark

```sh
python -m pytest -q
TEST_DATABASE_URL='postgresql+psycopg://rescue:rescue@localhost:5432/rescue_test' python -m pytest -q
python -m rescue.evaluate
python -m rescue.evaluate --provider gemini  # requires GEMINI_API_KEY in the environment
python -m rescue.benchmark
```

Create a disposable `rescue_test` database before running the integration tests. The tests apply migrations and reset the seeded day. Without `TEST_DATABASE_URL`, PostgreSQL tests are skipped. The benchmark prints simulated boxes scheduled within the pickup and delivery windows, previously completed boxes, and travel minutes for the remaining routes. The baseline greedily assigns each driver to their nearest feasible next recipient, using the same constraints and travel matrix as the optimizer.

Measured on the included simulated scenarios:

| Scenario | Nearest-feasible boxes / travel | CP-SAT boxes / travel |
| --- | ---: | ---: |
| Initial | 80 / 63 min | 80 / 47 min |
| Tight kitchen window | 40 / 38 min | 80 / 47 min |
| Cancellation | 40 / 9 min | 40 / 9 min |

The cancellation row counts the newly scheduled boxes. Both methods carried forward 20 previously delivered boxes.

## Optional private AWS deployment

1. Build the root backend image, tag it by revision, and push it to ECR. Build the dashboard in CI and copy `dashboard/dist` into the backend image at `/app/dashboard/dist` in a derivative image. FastAPI serves the bundle and the API on the same origin.
2. Put RDS PostgreSQL and both ECS Fargate services in private subnets. Allow TCP 5432 from the task security group to the database security group. Inject a TLS-enabled `DATABASE_URL` via Secrets Manager with the RDS CA configured for certificate verification. If using Gemini, inject `GEMINI_API_KEY` only into the API and allow API egress to Gemini. [Fargate task networking](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/fargate-task-networking.html) · [ECS Secrets Manager integration](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/secrets-envvar-secrets-manager.html)
3. Run `alembic upgrade head` as a one-off Fargate task before starting services. Use the image default command for the API and `python -m rescue.worker` for the worker. Enable CloudWatch logs. Route private HTTPS traffic through an internal application load balancer with an IP target group on port 8000 and `/healthz` as the health check. Restrict the listener to your private network or VPN.
