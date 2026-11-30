import { useEffect, useRef, useState } from "react";
import {
  Activity,
  ArrowDownRight,
  Boxes,
  Check,
  ChevronDown,
  ClipboardList,
  Clock3,
  Layers,
  MapPin,
  MessageSquareText,
  PackageCheck,
  RotateCcw,
  Route as RouteIcon,
  Send,
  Sprout,
  Truck,
} from "lucide-react";
import { createRoot } from "react-dom/client";
import "./style.css";

type Stop = {
  id: string;
  kind: "pickup" | "delivery";
  driver: string;
  site: string;
  minute: number;
  boxes: number;
  version?: number;
};
type Route = { driver: string; from: string; stops: Stop[]; travel: number };
type Plan = {
  version: number;
  state: string;
  status: string;
  assigned: number;
  delivered: number;
  unassigned: number;
  travel: number;
  routes: Route[];
  reasons: string[];
  previous: number | null;
};
type Site = { name: string; x: number; y: number };
type Driver = {
  id: string;
  name: string;
  vehicle: string;
  capacity: number;
  start: number;
  end: number;
  canceled: boolean;
};
type Day = {
  revision: number;
  now: number;
  locations: Record<string, Site>;
  mode: string;
  fixture: { message: string; reply: string };
  drivers: Driver[];
  recipients: {
    id: string;
    capacity: number;
    opens: number;
    closes: number;
    accepts: string[];
  }[];
  plans: Plan[];
  active: number | null;
  pending: number | null;
  completed: Stop[];
  loads: Record<string, { boxes: number; at: string }>;
  intake: {
    question: string | null;
    facts: Record<string, { value: string | number | null; excerpt: string }>;
    offer: Record<string, string | number> | null;
    messages: { text: string }[];
  } | null;
  job: { id: number; status: string } | null;
  activity: { name: string; outcome: unknown; timestamp: string }[];
};
const times = (m: number) =>
  `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
const keys = ["donor", "food", "quantity", "ready", "latest", "handling"];
const labels: Record<string, string> = {
  donor: "Donor",
  food: "Food description",
  quantity: "Boxes",
  ready: "Ready time",
  latest: "Latest pickup",
  handling: "Handling",
};
function extractedFields(intake: Day["intake"]) {
  const fields: Record<string, string> = {};
  for (const [key, fact] of Object.entries(intake?.facts || {})) {
    if (fact.value !== null) {
      fields[key] =
        typeof fact.value === "number" && ["ready", "latest"].includes(key)
          ? times(fact.value)
          : String(fact.value);
    }
  }
  return fields;
}

const eventLabels: Record<string, string> = {
  extract_donation: "Donation extracted",
  confirm_intake: "Offer confirmed",
  recipient_capacity: "Recipient capacity checked",
  driver_availability: "Driver availability checked",
  request_draft_plan: "Draft requested",
  draft_ready: "Draft ready",
  approve_plan: "Plan approved",
  notification_simulated: "Simulated notification",
  complete_stop: "Stop completed",
  cancel_driver: "Driver canceled",
  planning_failed: "Planning failed",
};

async function request<T>(path: string, body?: object): Promise<T> {
  const res = await fetch(
    "/api" + path,
    body === undefined
      ? undefined
      : {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        },
  );
  if (!res.ok) {
    const { detail } = await res.json().catch(() => ({}));
    throw new Error(
      typeof detail === "string"
        ? detail
        : detail?.[0]?.msg || `Request failed (${res.status})`,
    );
  }
  return res.json();
}

function DispatchMap({ day, plan }: { day: Day; plan?: Plan }) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = ref.current!;
    const ctx = canvas.getContext("2d")!;
    const draw = () => {
      const { width, height } = canvas.getBoundingClientRect();
      const dpr = window.devicePixelRatio;
      canvas.width = width * dpr;
      canvas.height = height * dpr;
      ctx.scale((width * dpr) / 800, (height * dpr) / 360);
      ctx.fillStyle = "#e9eee4";
      ctx.fillRect(0, 0, 800, 360);
      const line = (
        points: number[][],
        color: string,
        width: number,
        dashed = false,
      ) => {
        ctx.beginPath();
        ctx.strokeStyle = color;
        ctx.lineWidth = width;
        ctx.lineJoin = "round";
        ctx.lineCap = "round";
        ctx.setLineDash(dashed ? [7, 6] : []);
        points.forEach(([x, y], i) =>
          i ? ctx.lineTo(x, y) : ctx.moveTo(x, y),
        );
        ctx.stroke();
      };
      for (let i = 0; i < 18; i++)
        line(
          [
            [i * 55 - 130, 0],
            [i * 55 - 200, 160],
            [i * 55 - 112, 360],
          ],
          "#f8faf5",
          i % 4 === 0 ? 7 : 2.5,
        );
      for (let i = 0; i < 11; i++)
        line(
          [
            [0, i * 39 - 26],
            [270, i * 39 - 12],
            [520, i * 39 - 52],
            [800, i * 39 - 32],
          ],
          "#f8faf5",
          i % 3 === 0 ? 7 : 2.5,
        );
      line(
        [
          [738, -15],
          [712, 33],
          [726, 84],
          [684, 131],
          [682, 174],
          [730, 228],
          [713, 279],
          [772, 371],
        ],
        "#c9ded9",
        26,
      );
      line(
        [
          [0, 298],
          [170, 271],
          [289, 278],
          [500, 204],
          [800, 213],
        ],
        "#d6dacf",
        8,
      );
      line(
        [
          [0, 298],
          [170, 271],
          [289, 278],
          [500, 204],
          [800, 213],
        ],
        "#faf9ee",
        5,
      );
      ctx.fillStyle = "#77867a";
      ctx.font = "11px sans-serif";
      ctx.fillText("WESTSIDE", 38, 102);
      ctx.fillText("HARBOR DISTRICT", 516, 55);
      ctx.fillText("CEDAR PARK", 455, 312);
      const point = (id: string) => [
        day.locations[id].x * 8,
        day.locations[id].y * 3.6,
      ];
      for (const r of plan?.routes || []) {
        const points = [r.from, ...r.stops.map((s) => s.site)].map(point);
        line(points, "#fff", 8);
        line(
          points,
          r.driver === "maya" ? "#2e7456" : "#7154a1",
          4,
          plan?.state === "suspended",
        );
      }
    };
    const observer = new ResizeObserver(draw);
    observer.observe(canvas);
    draw();
    return () => observer.disconnect();
  }, [day.locations, plan]);
  return (
    <div className="map" aria-label="Schematic map of the seeded dispatch area">
      <canvas ref={ref} aria-hidden="true" />
      {Object.entries(day.locations).map(([id, s]) => (
        <div
          key={id}
          className={"pin " + id}
          style={{ left: s.x + "%", top: s.y + "%" }}
        >
          <span>
            {id === "bakery" ? (
              <Boxes size={17} />
            ) : id === "depot" ? (
              <Truck size={15} />
            ) : (
              <MapPin size={17} />
            )}
          </span>
          <b>{s.name}</b>
        </div>
      ))}
      <span className="map-note">
        <Layers size={13} /> Seeded map
      </span>
    </div>
  );
}

function App() {
  const [day, setDay] = useState<Day>();
  const [message, setMessage] = useState("");
  const [fields, setFields] = useState<Record<string, string>>({});
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [tab, setTab] = useState<"routes" | "activity" | "capacity">("routes");
  const refresh = async () => setDay(await request<Day>("/day"));
  useEffect(() => {
    refresh().catch((e) => setError(e.message));
  }, []);
  useEffect(() => {
    if (day?.job?.status !== "queued") return;
    const timer = setInterval(
      () => refresh().catch((e) => setError(e.message)),
      650,
    );
    return () => clearInterval(timer);
  }, [day?.job?.status]);
  useEffect(() => {
    setFields(extractedFields(day?.intake ?? null));
    setEditing(false);
  }, [day?.intake?.messages.length, day?.intake?.messages.at(-1)?.text]);
  async function act(path: string, data: object = {}, after?: () => void) {
    if (!day || busy) return;
    setBusy(true);
    setError("");
    try {
      await request(path, { ...data, revision: day.revision });
      await refresh();
      after?.();
    } catch (e) {
      setError((e as Error).message);
      await refresh().catch(() => {});
    } finally {
      setBusy(false);
    }
  }
  if (!day)
    return (
      <div className="loading">
        {error || "Opening dispatch…"}{" "}
        {error && (
          <button onClick={() => refresh().catch((e) => setError(e.message))}>
            Retry
          </button>
        )}
      </div>
    );
  const plan = day.plans[(day.pending ?? day.active ?? 0) - 1];
  const previous = plan?.previous ? day.plans[plan.previous - 1] : undefined;
  const intake = day.intake;
  const activePlan = day.plans[(day.active ?? 0) - 1];
  const reservedAt = (site: string) =>
    activePlan?.state === "approved"
      ? activePlan.routes
          .flatMap((route) => route.stops)
          .filter(
            (stop) =>
              stop.kind === "delivery" &&
              stop.site === site &&
              !day.completed.some(
                (done) =>
                  done.version === activePlan.version && done.id === stop.id,
              ),
          )
          .reduce((sum, stop) => sum + stop.boxes, 0)
      : 0;
  const completed = day.completed
    .filter((s) => s.kind === "delivery")
    .reduce((sum, s) => sum + s.boxes, 0);
  const awaiting = day.job?.status === "queued";
  const step = day.pending
    ? "Review draft"
    : awaiting
      ? "Planning"
      : day.active
        ? "Dispatch active"
        : intake?.offer
          ? "Offer confirmed"
          : "Intake open";
  const submitOffer = () => {
    const minutes = (value: string) => {
      const [h, m] = value.split(":").map(Number);
      return h * 60 + m;
    };
    act("/confirm", {
      offer: {
        ...fields,
        quantity: Number(fields.quantity),
        ready: minutes(fields.ready),
        latest: minutes(fields.latest),
      },
    });
  };
  return (
    <>
      <header className="masthead">
        <div className="header-inner">
          <div className="brand">
            <div className="brand-icon">
              <Sprout size={24} />
            </div>
            <div>
              <strong>Food Rescue</strong>
              <span>Dispatch Copilot</span>
            </div>
          </div>
          <div className="header-actions">
            <span className="mode">
              <i />
              {day.mode === "demo" ? "Demo mode" : "Gemini enabled"}
            </span>
            <button
              disabled={busy}
              className="reset"
              onClick={() =>
                act("/reset", {}, () => {
                  setMessage("");
                  setEditing(false);
                  setTab("routes");
                })
              }
            >
              <RotateCcw size={15} /> Reset demo
            </button>
          </div>
        </div>
      </header>
      <main>
        <section className="intro">
          <div>
            <div className="eyebrow">
              <span /> COORDINATOR WORKSPACE
            </div>
            <h1>Dispatch desk</h1>
            <p>Review donations, build routes, and keep pickups on track.</p>
          </div>
          <div className="dispatch-clock">
            <Clock3 size={19} />
            <div>
              <small>DISPATCH CLOCK · SIMULATED</small>
              <strong>{times(day.now)}</strong>
            </div>
          </div>
        </section>
        {error && (
          <div className="error" role="alert">
            {error}
          </div>
        )}
        <div className="metrics">
          {[
            {
              label: "Offered",
              value: intake?.offer?.quantity ?? intake?.facts.quantity?.value,
              icon: Boxes,
              hint: "Boxes in this donation",
            },
            {
              label: "Covered by plan",
              value: plan?.assigned,
              icon: RouteIcon,
              hint: "Planned and delivered boxes",
            },
            {
              label: "Delivered",
              value: completed,
              icon: PackageCheck,
              hint: "Confirmed drop-offs",
            },
            {
              label: "Unassigned",
              value: plan?.unassigned,
              icon: ArrowDownRight,
              hint: plan?.unassigned
                ? "Needs coordinator attention"
                : "Boxes without a route",
            },
          ].map(({ label, value, icon: Icon, hint }) => (
            <article
              key={label}
              className={
                "metric " +
                (label === "Unassigned" && plan?.unassigned ? "warning" : "")
              }
            >
              <div>
                <span>{label}</span>
                <strong>{value ?? "—"}</strong>
                <small>{hint}</small>
              </div>
              <div className="metric-icon">
                <Icon size={20} />
              </div>
            </article>
          ))}
        </div>
        <div className="workbench">
          <section className="card intake">
            <div className="card-heading">
              <div className="section-icon">
                <MessageSquareText size={19} />
              </div>
              <div>
                <h2>Donor intake</h2>
                <p>Extract and verify the offer</p>
              </div>
            </div>
            <div className="intake-body">
              {intake?.messages.map((entry, i) => (
                <div key={i} className="bubble">
                  <small>
                    {i === 0 ? "DONOR MESSAGE" : "COORDINATOR REPLY"}
                  </small>
                  <p>{entry.text}</p>
                </div>
              ))}
              {intake?.question && (
                <div className="question">
                  <strong>Clarification needed</strong>
                  <p>{intake.question}</p>
                </div>
              )}
              {!intake?.offer && (!intake || intake.question) && (
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    act("/intake", { message }, () => setMessage(""));
                  }}
                >
                  <label htmlFor="message">
                    {intake ? "Reply to clarification" : "Donor message"}
                  </label>
                  <textarea
                    maxLength={4000}
                    id="message"
                    placeholder={
                      intake
                        ? "Enter the confirmed details…"
                        : "Paste a text, email, or chat message…"
                    }
                    value={message}
                    onChange={(e) => setMessage(e.target.value)}
                  />
                  <button
                    type="button"
                    className="sample"
                    onClick={() =>
                      setMessage(
                        intake ? day.fixture.reply : day.fixture.message,
                      )
                    }
                  >
                    {intake ? "Use sample reply" : "Use bakery sample"}
                  </button>
                  <button
                    className="primary full"
                    disabled={busy || !message.trim()}
                  >
                    <Send size={16} />
                    {busy
                      ? "Working…"
                      : intake
                        ? "Send clarification"
                        : "Extract donation"}
                  </button>
                </form>
              )}
              {intake && (
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    submitOffer();
                  }}
                  className="facts"
                >
                  <div className="facts-head">
                    <h3>
                      {intake.offer ? "Confirmed offer" : "Extracted details"}
                    </h3>
                    {!intake.offer && (
                      <button
                        type="button"
                        className="sample"
                        onClick={() => {
                          if (editing) setFields(extractedFields(intake));
                          setEditing(!editing);
                        }}
                      >
                        {editing ? "Discard edits" : "Edit details"}
                      </button>
                    )}
                  </div>
                  {keys.map((key) => {
                    const f = intake.facts[key],
                      value = intake.offer?.[key] ?? f?.value;
                    return (
                      <div className="fact" key={key}>
                        <label htmlFor={"field-" + key}>{labels[key]}</label>
                        {editing && !intake.offer ? (
                          key === "handling" ? (
                            <select
                              id={"field-" + key}
                              required
                              value={fields[key] || ""}
                              onChange={(e) =>
                                setFields({ ...fields, [key]: e.target.value })
                              }
                            >
                              <option value="">Choose handling</option>
                              <option value="ambient">Shelf-stable</option>
                              <option value="chilled">Chilled</option>
                            </select>
                          ) : (
                            <input
                              id={"field-" + key}
                              required
                              type={
                                key === "quantity"
                                  ? "number"
                                  : ["ready", "latest"].includes(key)
                                    ? "time"
                                    : "text"
                              }
                              min={key === "quantity" ? 1 : undefined}
                              max={key === "quantity" ? 10000 : undefined}
                              value={fields[key] || ""}
                              onChange={(e) =>
                                setFields({ ...fields, [key]: e.target.value })
                              }
                            />
                          )
                        ) : (
                          <strong>
                            {value == null
                              ? "Unresolved"
                              : typeof value === "number" &&
                                  ["ready", "latest"].includes(key)
                                ? times(value)
                                : value}
                          </strong>
                        )}
                        {f?.excerpt && (
                          <small>
                            {intake.offer && value !== f.value
                              ? "Original source · "
                              : ""}
                            “{f.excerpt}”
                          </small>
                        )}
                      </div>
                    );
                  })}
                  {!intake.offer && (!intake.question || editing) && (
                    <button className="primary full" disabled={busy}>
                      <Check size={17} /> Confirm & draft plan
                    </button>
                  )}
                </form>
              )}
              {!intake && (
                <div className="intake-note">
                  <ClipboardList size={16} /> Extracted details require your
                  confirmation before planning.
                </div>
              )}
            </div>
          </section>
          <section className="card dispatch">
            <div className="card-heading">
              <div className="section-icon">
                <RouteIcon size={20} />
              </div>
              <div>
                <h2>Dispatch board</h2>
                <p>Route map and stop sequence</p>
              </div>
              <span className="status">
                <i />
                {step}
              </span>
            </div>
            <DispatchMap day={day} plan={plan} />
            <div className="tabs" aria-label="Dispatch board views">
              <button
                className={tab === "routes" ? "selected" : ""}
                onClick={() => setTab("routes")}
              >
                <RouteIcon size={15} /> Routes
              </button>
              <button
                className={tab === "capacity" ? "selected" : ""}
                onClick={() => setTab("capacity")}
              >
                <Truck size={15} /> Availability
              </button>
              <button
                className={tab === "activity" ? "selected" : ""}
                onClick={() => setTab("activity")}
              >
                <Activity size={15} /> Activity{" "}
                {day.activity.length > 0 && <span>{day.activity.length}</span>}
              </button>
            </div>
            <div className="board-body">
              {tab === "activity" &&
                (day.activity.length ? (
                  <div className="activity">
                    {day.activity
                      .slice()
                      .reverse()
                      .map((event, i) => (
                        <details key={i}>
                          <summary>
                            <span>
                              {eventLabels[event.name] || event.name}
                              <small>{event.name}</small>
                            </span>
                            <ChevronDown size={16} />
                          </summary>
                          <pre>{JSON.stringify(event.outcome, null, 2)}</pre>
                        </details>
                      ))}
                  </div>
                ) : (
                  <p className="empty">
                    Intake, planning tools, and approvals will appear here.
                  </p>
                ))}
              {tab === "capacity" && (
                <div className="availability">
                  <h3>Drivers</h3>
                  {day.drivers.map((d) => (
                    <div key={d.id}>
                      <strong>{d.name}</strong>
                      <span>
                        {d.vehicle} · {d.capacity} boxes · {times(d.start)}–
                        {times(d.end)}
                        {d.canceled ? " · Canceled" : ""}
                        {day.loads[d.id]?.boxes
                          ? ` · ${day.loads[d.id].boxes} onboard at ${day.locations[day.loads[d.id].at].name}`
                          : ""}
                      </span>
                    </div>
                  ))}
                  <h3>Recipients</h3>
                  {day.recipients.map((r) => (
                    <div key={r.id}>
                      <strong>{day.locations[r.id].name}</strong>
                      <span>
                        {r.capacity -
                          day.completed
                            .filter(
                              (s) => s.kind === "delivery" && s.site === r.id,
                            )
                            .reduce((n, s) => n + s.boxes, 0)}{" "}
                        boxes remaining · {reservedAt(r.id)} reserved · closes{" "}
                        {times(r.closes)} · {r.accepts.join(", ")}
                      </span>
                    </div>
                  ))}
                </div>
              )}
              {tab === "routes" && (
                <>
                  {awaiting && (
                    <p className="empty" role="status">
                      The worker is building a draft…
                    </p>
                  )}
                  {day.job?.status === "failed" && (
                    <div className="error">
                      Planning failed.{" "}
                      <button disabled={busy} onClick={() => act("/retry")}>
                        Retry planning
                      </button>
                    </div>
                  )}
                  {!plan && !awaiting && day.job?.status !== "failed" && (
                    <div className="empty initial-empty">
                      <RouteIcon size={24} />
                      <div>
                        <strong>No routes yet</strong>
                        <p>Confirm a donation to generate a draft.</p>
                      </div>
                    </div>
                  )}
                  {plan && (
                    <>
                      <div className="plan-head">
                        <div>
                          <h3>
                            Plan v{plan.version}{" "}
                            <span className={"plan-state " + plan.state}>
                              {plan.state}
                            </span>
                          </h3>
                          <p>
                            {plan.routes.length}{" "}
                            {plan.routes.length === 1 ? "route" : "routes"} ·{" "}
                            {plan.travel} min planned travel ·{" "}
                            {plan.status.toLowerCase()} solver result
                          </p>
                        </div>
                        {day.pending === plan.version && (
                          <button
                            className="primary"
                            disabled={busy}
                            onClick={() =>
                              act("/approve", { version: plan.version })
                            }
                          >
                            <Check size={16} />
                            {previous ? "Approve revised plan" : "Approve plan"}
                          </button>
                        )}
                      </div>
                      {plan.unassigned > 0 && (
                        <div className="unassigned">
                          <strong>{plan.unassigned} boxes unassigned</strong>
                          {plan.reasons.map((r) => (
                            <p key={r}>{r}</p>
                          ))}
                        </div>
                      )}
                      {previous && (
                        <div className="comparison">
                          <strong>Changes from v{previous.version}</strong>
                          <p>
                            {previous.assigned} → {plan.assigned} covered ·{" "}
                            {previous.unassigned} → {plan.unassigned} unassigned
                            · {plan.delivered} delivered at replan
                          </p>
                          {day.drivers.map((d) => {
                            const before = previous.routes.find(
                                (r) => r.driver === d.id,
                              ),
                              after = plan.routes.find(
                                (r) => r.driver === d.id,
                              );
                            if (!before && !after) return null;
                            const describe = (r?: Route) =>
                              r?.stops
                                .filter((s) => s.kind === "delivery")
                                .map(
                                  (s) =>
                                    `${day.locations[s.site].name} (${s.boxes})`,
                                )
                                .join(", ") || "no pending deliveries";
                            return (
                              <small key={d.id}>
                                <b>{d.name}</b> · {describe(before)} →{" "}
                                {describe(after)}
                              </small>
                            );
                          })}
                        </div>
                      )}
                      {day.completed.length > 0 && (
                        <details className="history">
                          <summary>
                            {day.completed.length} completed stops
                          </summary>
                          {day.completed.map((s) => (
                            <p key={s.version + "-" + s.id}>
                              {times(s.minute)} · {day.locations[s.site].name} ·{" "}
                              {s.boxes} boxes · {s.kind}
                            </p>
                          ))}
                        </details>
                      )}
                      {plan.routes.map((r) => {
                        const d = day.drivers.find((d) => d.id === r.driver)!;
                        const done = (s: Stop) =>
                          day.completed.some(
                            (c) => c.version === plan.version && c.id === s.id,
                          );
                        const next = r.stops.find((s) => !done(s));
                        return (
                          <div className="route" key={r.driver}>
                            <div className="route-head">
                              <div className={"driver-icon " + d.id}>
                                <Truck size={17} />
                              </div>
                              <div>
                                <strong>{d.name}</strong>
                                <small>
                                  {d.vehicle} ·{" "}
                                  {d.canceled
                                    ? "Canceled"
                                    : `${d.capacity} box capacity`}
                                </small>
                              </div>
                              {plan.state === "approved" &&
                                !d.canceled &&
                                next && (
                                  <button
                                    disabled={busy}
                                    className="cancel"
                                    onClick={() =>
                                      act("/drivers/" + d.id + "/cancel")
                                    }
                                  >
                                    Cancel driver
                                  </button>
                                )}
                            </div>
                            {r.stops.map((s) => (
                              <div
                                className={"stop " + (done(s) ? "done" : "")}
                                key={s.id}
                              >
                                <span className="stop-mark">
                                  {done(s) ? (
                                    <Check size={13} />
                                  ) : (
                                    <MapPin size={13} />
                                  )}
                                </span>
                                <div>
                                  <strong>{day.locations[s.site].name}</strong>
                                  <small>
                                    {s.kind === "pickup"
                                      ? "Pickup"
                                      : "Delivery"}{" "}
                                    · {s.boxes} boxes
                                  </small>
                                </div>
                                <time>{times(s.minute)}</time>
                                {plan.state === "approved" &&
                                  next?.id === s.id && (
                                    <button
                                      disabled={busy}
                                      onClick={() =>
                                        act("/stops/" + s.id + "/complete", {
                                          version: plan.version,
                                        })
                                      }
                                    >
                                      Complete
                                    </button>
                                  )}
                              </div>
                            ))}
                          </div>
                        );
                      })}
                    </>
                  )}
                </>
              )}
            </div>
          </section>
        </div>
        <footer>
          <Sprout size={15} /> Food Rescue Dispatch Copilot{" "}
          <span>Simulated dispatch data</span>
        </footer>
      </main>
    </>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
