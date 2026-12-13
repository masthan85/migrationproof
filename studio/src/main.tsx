import { useState, useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import {
  LayoutDashboard,
  SquareTerminal,
  Activity,
  Workflow,
  FileDiff,
  ShieldCheck,
  Stamp,
  ChartNoAxesColumn,
  History,
  Settings,
  Moon,
  Sun,
  ChevronRight,
  Play,
  Plus,
  ArrowRight,
  Monitor,
  PanelLeft,
  LockKeyhole,
  CirclePlay,
  Radio,
  Database,
  X,
  ChevronLeft,
} from "lucide-react";
import "@fontsource-variable/inter";
import "./style.css";
import { Button } from "./components/ui/button";
import { Stats, Analytics, Readiness, Runs } from "./dashboard";
import {
  type State,
  type Run,
  type Health,
  type EventRecord,
  request,
  label,
  retrieval,
  dialect,
} from "./data";
import { Details } from "./details";
const pages = [
  "Overview",
  "Workspace",
  "Agent activity",
  "SIE monitor",
  "Source diff",
  "Verification",
  "Approvals",
  "Benchmarks",
  "History",
  "Settings",
];
const icons = [
  LayoutDashboard,
  SquareTerminal,
  Activity,
  Workflow,
  FileDiff,
  ShieldCheck,
  Stamp,
  ChartNoAxesColumn,
  History,
  Settings,
];
const steps = [
  [0, "8541", 4, "Inspect the scalar MAX/MIN repair and its exact patch."],
  [1, "8541", 5, "Check the independent probes and 58 upstream passes."],
  [
    2,
    "8946",
    3,
    "Inspect real SIE usage and Relay decisions. Optional live retrieval is available in Workspace.",
  ],
  [3, "8946", 5, "Show the restored division guard and 51 passing tests."],
  [
    4,
    "8315",
    5,
    "Compare the original verdict with wider NULL probes and two allowed exceptions.",
  ],
  [
    5,
    "8541",
    6,
    "Show the refusal and approved evidence below, or run the controls on a disposable checkout.",
  ],
  [6, "8541", 7, "Compare measured credits, calls and independent outcomes."],
] as const;

function App() {
  const [data, setData] = useState<State>(),
    [health, setHealth] = useState<Health>(),
    [error, fail] = useState(""),
    [page, setPage] = useState(Number(sessionStorage.page || 0)),
    [selected, select] = useState(sessionStorage.run || ""),
    [dark, theme] = useState(localStorage.theme === "dark"),
    [menu, toggle] = useState(false),
    [collapsed, collapse] = useState(false),
    [tour, step] = useState(-1);
  const [mode, modeTo] = useState("historical"),
    [caseId, choose] = useState("8541"),
    [method, setMethod] = useState("sie_rerank"),
    [replayId, pick] = useState(""),
    [sending, send] = useState(false);
  const dialog = useRef<HTMLDialogElement>(null);
  const [live, setLive] = useState<EventRecord[]>([]);
  const active = data?.active?.id;
  function go(i: number) {
    setPage(i);
    sessionStorage.page = String(i);
    toggle(false);
    window.scrollTo(0, 0);
  }
  function open(r: Run, i = 2) {
    select(r.id);
    sessionStorage.run = r.id;
    go(i);
  }
  function refresh() {
    setHealth(undefined);
    request("health")
      .then((r) => r.json())
      .then(setHealth)
      .catch((e) => fail(e.message));
  }
  async function load(initial = false) {
    try {
      const d: State = await (await request("state")).json();
      setData(d);
      if (initial && d.active) open(d.active);
      fail("");
    } catch (e) {
      fail((e as Error).message);
    }
  }
  useEffect(() => {
    load(true);
    refresh();
  }, []);
  useEffect(() => {
    if (!active) return;
    const controller = new AbortController();
    async function stream() {
      const reader = (
        await request("events/" + active, undefined, controller.signal)
      )
        .body!.pipeThrough(new TextDecoderStream())
        .getReader();
      let buffer = "";
      const received: EventRecord[] = [];
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += value;
        const frames = buffer.split("\n\n");
        buffer = frames.pop()!;
        for (const frame of frames) {
          const event = JSON.parse(frame.slice(6));
          if (event) received.push(event);
        }
        setLive(received.slice());
      }
      await load();
    }
    let timer: number;
    function connect() {
      stream().catch(() => {
        if (!controller.signal.aborted)
          timer = window.setTimeout(connect, 1500);
      });
    }
    connect();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [active]);
  if (!data) return <main>{error || "Opening MigrationProof Studio…"}</main>;
  const saved = data.reports.filter((r) => r.kind === "historical"),
    cases = saved
      .filter((r) => r.replay)
      .sort(
        (a, b) =>
          Number(b.mode === "sie_rerank") - Number(a.mode === "sie_rerank"),
      );
  const all = [
    ...(data.active ? [{ ...data.active, events: live }] : []),
    ...data.reports
      .slice()
      .sort((a, b) => (b.started || b.id).localeCompare(a.started || a.id)),
  ];
  const run = all.find((r) => r.id === selected) || cases[0];
  const options = saved.filter((r) => r.caseId === caseId),
    proposal =
      options.find((r) => r.id === replayId) ||
      cases.find((r) => r.caseId === caseId)!;
  const busy = sending || !!active;
  function guided(index: number) {
    step(index);
    if (index < 0) return;
    const [, id, i] = steps[index];
    open(
      cases.find((r) => r.caseId === id)!,
      i,
    );
  }
  async function start(kind: string, approve = false) {
    dialog.current?.close();
    send(true);
    fail("");
    const inference = ["engineering", "demo"].includes(kind);
    try {
      const { id } = await (
        await request(
          "jobs",
          inference
            ? { kind, caseId, mode: method, paid: true }
            : {
                kind,
                caseId: run.caseId,
                report: run.id,
                approve,
                digest: approve ? run.diff_sha256 : "",
              },
        )
      ).json();
      setLive([]);
      await load();
      select(id);
      sessionStorage.run = id;
      go(2);
    } catch (e) {
      fail((e as Error).message);
    } finally {
      send(false);
    }
  }
  const replay = mode === "historical",
    demo = mode === "demo";
  const parentRun = all.find((item) => item.id === run.report);
  return (
    <div
      className={
        (dark ? "dark " : "") +
        (menu ? "menu " : "") +
        (collapsed ? "collapsed" : "")
      }
    >
      {menu && (
        <button
          aria-label="Close menu"
          className="backdrop"
          onClick={() => toggle(false)}
        />
      )}
      <aside>
        <div className="brand">
          <svg viewBox="0 0 40 40" width="37" height="37" fill="none">
            <path d="M20 2 38 12 20 22 2 12Z" fill="#0bb29c" />
            <path d="m2 17 18 10 18-10v6L20 33 2 23Z" fill="#078879" />
            <path d="m2 26 18 10 18-10v4L20 40 2 30Z" fill="#10645f" />
            <path
              d="m13 12 5 3 9-6"
              stroke="white"
              strokeWidth="2.8"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
          <div>
            MigrationProof<small>STUDIO</small>
          </div>
        </div>
        <nav>
          {pages.map((x, i) => {
            const Icon = icons[i];
            return (
              <div key={x}>
                {[0, 3, 7].includes(i) && (
                  <h3>
                    {i === 0
                      ? "Workspace"
                      : i === 3
                        ? "Engineering"
                        : "Insights"}
                  </h3>
                )}
                <button
                  title={x}
                  className={page === i ? "selected" : ""}
                  onClick={() => {
                    step(-1);
                    go(i);
                  }}
                >
                  <Icon />
                  <span>{x}</span>
                  {i === 2 && active && <i className="dot ok" />}
                </button>
              </div>
            );
          })}
        </nav>
        <div className="foot">
          <Monitor />
          <span>
            Local workspace<small>127.0.0.1</small>
          </span>
          <LockKeyhole className="ml-auto" />
        </div>
      </aside>
      <div className="frame">
        <header>
          <Button
            variant="ghost"
            aria-label="Toggle navigation"
            onClick={() =>
              innerWidth <= 850 ? toggle(!menu) : collapse(!collapsed)
            }
          >
            <PanelLeft />
          </Button>
          <span className="crumb">Studio</span>
          <ChevronRight className="crumb" />
          {pages[page]}
          <div className="ml-auto flex gap-4 items-center">
            <button
              className="dot ok"
              onClick={() => (active ? open(data.active!) : go(9))}
            >
              {active ? "Running" : "API online"}
            </button>
            <Button
              variant="ghost"
              aria-label="Toggle theme"
              onClick={() => {
                theme(!dark);
                localStorage.theme = dark ? "light" : "dark";
              }}
            >
              {dark ? <Sun /> : <Moon />}
            </Button>
          </div>
        </header>
        <main>
          <div className="intro">
            <div>
              <h1>
                {page === 1
                  ? "Engineering workspace"
                  : page === 3
                    ? "Superlinked SIE monitor"
                    : pages[page]}
              </h1>
              {page === 0 && (
                <p>Engineering outcomes and environment readiness.</p>
              )}
            </div>
            {page === 0 && (
              <div className="actions">
                <Button variant="outline" onClick={() => guided(0)}>
                  <CirclePlay />
                  Guided demo
                </Button>
                <Button onClick={() => go(1)}>
                  <Plus />
                  New run
                </Button>
              </div>
            )}
          </div>
          {error && <section className="bad">{error}</section>}
          {tour >= 0 && (
            <section className="tour">
              <div>
                <b>
                  Guided demo · {tour + 1} / 7 · {tour}:00
                </b>
                <p>{steps[tour][3]}</p>
              </div>
              <div className="actions">
                <Button
                  variant="outline"
                  disabled={!tour}
                  onClick={() => guided(tour - 1)}
                >
                  <ChevronLeft />
                </Button>
                <Button
                  onClick={() => (tour === 6 ? guided(-1) : guided(tour + 1))}
                >
                  {tour === 6 ? "Finish" : "Next"} <ArrowRight />
                </Button>
                <Button
                  variant="ghost"
                  title="Exit demo"
                  onClick={() => step(-1)}
                >
                  <X />
                </Button>
              </div>
            </section>
          )}
          {(page === 0 || page === 7) && (
            <>
              <Stats runs={saved} />
              <div className={page === 0 ? "split" : ""}>
                <Analytics runs={saved} />
                {page === 0 && (
                  <Readiness
                    health={health}
                    refresh={refresh}
                    more={() => go(9)}
                  />
                )}
              </div>
              <Runs
                runs={cases}
                open={(r) => open(r, 5)}
                history={() => go(8)}
              />
            </>
          )}
          {page === 7 && (
            <section>
              <h2>Historical measurements</h2>
              <p>
                One report has incomplete credits. Counts include repeat
                attempts.
              </p>
              <div className="scroll">
                <table>
                  <thead>
                    <tr>
                      {[
                        "Run",
                        "Case",
                        "Retrieval",
                        "Relay calls",
                        "Retrieval calls",
                        "Observed credits",
                      ].map((x) => (
                        <th key={x}>{x}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {saved.map((r, i) => (
                      <tr key={r.id}>
                        <td>{i + 1}</td>
                        <td>#{r.caseId}</td>
                        <td>{retrieval(r.mode)}</td>
                        <td>{r.metrics.model_calls}</td>
                        <td>{r.metrics.retrieval_provider_calls}</td>
                        <td>
                          {+r.metrics.observed_sie_credits}
                          {!r.metrics.credits_complete && " (partial)"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}
          {page === 8 && <Runs runs={all} open={(r) => open(r)} />}
          {page === 9 && (
            <>
              <Readiness health={health} refresh={refresh} />
              <section>
                <h2>Runtime settings</h2>
                <p>
                  Use the backend process environment for SIE_API_KEY. Restart
                  Studio after changing credentials. Evidence replay is
                  available offline.
                </p>
                <p>
                  Engineering requires Git, Docker and the evaluator image. Live
                  SIE demonstration requires Git and provider access. Both fetch
                  a pinned public checkout.
                </p>
                <Button
                  variant="outline"
                  className="mt-4"
                  onClick={() => {
                    localStorage.theme = dark ? "light" : "dark";
                    theme(!dark);
                  }}
                >
                  Switch to {dark ? "light" : "dark"} theme
                </Button>
              </section>
            </>
          )}
          {page === 1 && (
            <>
              <div className="modes">
                {(
                  [
                    [
                      "historical",
                      "Evidence replay",
                      "Saved reports · no inference",
                      Database,
                    ],
                    [
                      "engineering",
                      "Live engineering",
                      "Paid repair workflow",
                      Workflow,
                    ],
                    [
                      "demo",
                      "Live SIE demonstration",
                      "Paid retrieval · four calls",
                      Radio,
                    ],
                  ] as const
                ).map(([key, name, desc, Icon]) => (
                  <button
                    className={mode === key ? "selected" : ""}
                    key={key}
                    onClick={() => {
                      modeTo(key);
                      if (key === "demo") {
                        choose("8946");
                        setMethod("sie_rerank");
                      }
                    }}
                  >
                    <Icon />
                    <b>{name}</b>
                    <p>{desc}</p>
                  </button>
                ))}
              </div>
              <div className="split">
                <section>
                  <h2>Run configuration</h2>
                  <label>
                    Repository case
                    <select
                      value={caseId}
                      disabled={demo}
                      onChange={(e) => choose(e.target.value)}
                    >
                      {["8541", "8946", "8315"].map((id) => (
                        <option key={id} value={id}>
                          SQLGlot #{id} · {dialect(id)}
                        </option>
                      ))}
                    </select>
                  </label>
                  <p>{data.cases[caseId]}</p>
                  {replay ? (
                    <label>
                      Historical execution
                      <select
                        value={proposal.id}
                        onChange={(e) => pick(e.target.value)}
                      >
                        {options.map((r) => (
                          <option key={r.id} value={r.id}>
                            {r.id}
                          </option>
                        ))}
                      </select>
                    </label>
                  ) : (
                    <label>
                      Retrieval
                      <select
                        disabled={demo}
                        value={method}
                        onChange={(e) => setMethod(e.target.value)}
                      >
                        {[
                          "sie_rerank",
                          "sie_embeddings",
                          "none",
                          "lexical",
                        ].map((x) => (
                          <option key={x} value={x}>
                            {retrieval(x)}
                          </option>
                        ))}
                      </select>
                    </label>
                  )}
                  <p>
                    {replay
                      ? "View actual saved evidence. Docker re-verification is a separate action."
                      : demo
                        ? "Three encodes and one score. No Relay. 90-second retrieval deadline."
                        : "DeepSeek via SIE Relay · up to 30 steps, 3 attempts and 1,800 seconds."}
                  </p>
                  <Button
                    className="mt-5"
                    disabled={!replay && busy}
                    onClick={() =>
                      replay ? open(proposal) : dialog.current?.showModal()
                    }
                  >
                    <Play />
                    {replay ? "Open replay" : "Review paid run"}
                  </Button>
                </section>
                <Readiness health={health} refresh={refresh} />
              </div>
            </>
          )}
          {page >= 2 && page <= 6 && (
            <>
              <select
                aria-label="Execution"
                value={run.id}
                onChange={(e) =>
                  open(
                    all.find((r) => r.id === e.target.value)!,
                    page,
                  )
                }
              >
                {all.map((r) => (
                  <option key={r.id} value={r.id}>
                    {label(r)}
                  </option>
                ))}
              </select>
              {parentRun && (
                <div className="actions">
                  <Button
                    variant="link"
                    onClick={() =>
                      open(parentRun, run.kind === "apply" ? 6 : 5)
                    }
                  >
                    <ChevronLeft />
                    Return to proposal
                  </Button>
                  {run.verification && page !== 5 && (
                    <Button variant="link" onClick={() => go(5)}>
                      View new verification <ArrowRight />
                    </Button>
                  )}
                </div>
              )}
              <Details
                key={run.id}
                run={run}
                page={page}
                dark={dark}
                go={go}
                start={start}
                controls={data.controls}
                busy={busy}
              />
            </>
          )}
          <dialog ref={dialog}>
            <h2>Confirm paid SIE inference</h2>
            <p>
              SQLGlot #{caseId} · {retrieval(method)}
            </p>
            <p>
              {demo
                ? "Up to three encode calls and one score. Historical estimate 14–28 credits."
                : "Autonomous repair with SIE Relay, up to 30 steps and 1,800 seconds."}{" "}
              No credit cap. Public case and source data will be submitted to
              Superlinked.
            </p>
            <div className="actions">
              <Button variant="outline" onClick={() => dialog.current?.close()}>
                Cancel
              </Button>
              <Button disabled={busy} onClick={() => start(mode)}>
                Confirm paid inference
              </Button>
            </div>
          </dialog>
        </main>
      </div>
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
