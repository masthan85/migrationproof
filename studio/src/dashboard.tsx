import { useState } from "react";
import {
  AreaChart,
  Area,
  ResponsiveContainer,
  CartesianGrid,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  ArrowRight,
  ChevronRight,
  CheckCircle2,
  XCircle,
  Layers3,
  ShieldCheck,
  Coins,
  GitBranch,
  Container,
  Server,
  KeyRound,
  RefreshCw,
  Box,
  Database,
  Activity,
} from "lucide-react";
import { Button } from "./components/ui/button";
import {
  type Health,
  type Run,
  title,
  duration,
  status,
  dialect,
  retrieval,
  source,
  format,
} from "./data";

export function Readiness({
  health: h,
  refresh,
  more,
}: {
  health?: Health;
  refresh: () => void;
  more?: () => void;
}) {
  const items = [
    ["Studio API", Server, "Online"],
    ["Git", GitBranch, h?.git ? "Available" : "Missing"],
    ["Docker engine", Container, h?.docker ? "Running" : "Offline"],
    ["Evaluator image", Box, h?.image ? "Ready" : "Missing"],
    ["SIE API key", KeyRound, h?.key ? "Configured" : "Missing"],
  ] as const;
  return (
    <section>
      <div className="heading">
        <h2>Environment</h2>
        <Button variant="ghost" title="Refresh diagnostics" onClick={refresh}>
          <RefreshCw className={!h ? "animate-spin" : ""} />
        </Button>
      </div>
      {items.map(([name, Icon, value]) => (
        <div className="diagnostic" key={name}>
          <Icon />
          {name}
          <span
            className={
              "ml-auto dot " +
              (["Offline", "Missing"].includes(value) ? "warn" : "ok")
            }
          >
            {h ? value : "Checking"}
          </span>
        </div>
      ))}
      {more ? (
        <Button variant="link" className="mt-4" onClick={more}>
          View diagnostics <ArrowRight />
        </Button>
      ) : (
        <p className="mt-4">
          Docker {h?.docker || "unavailable"} ·{" "}
          {h?.image || "Build migrationproof-eval:phase2 for verification."}
        </p>
      )}
    </section>
  );
}
export function Badge({ run }: { run: Run }) {
  const s = status(run),
    good = ["Verified", "Ranked", "Applied"].includes(s),
    Icon = good ? CheckCircle2 : s === "Running" ? Activity : XCircle;
  return (
    <span
      className={
        "badge " +
        (good ? "ok" : s === "Unresolved" || s === "Running" ? "warn" : "bad")
      }
    >
      <Icon />
      {s}
    </span>
  );
}
export function Runs({
  runs,
  open,
  history,
}: {
  runs: Run[];
  open: (r: Run) => void;
  history?: () => void;
}) {
  const [filter, set] = useState("All cases");
  return (
    <section className="tableCard">
      <div className="heading">
        <h2>{history ? "Replay library" : "Execution history"}</h2>
        <div className="flex items-center gap-4">
          <select
            aria-label="Filter cases"
            value={filter}
            onChange={(e) => set(e.target.value)}
          >
            {["All cases", "8541", "8946", "8315"].map((x) => (
              <option key={x} value={x}>
                {x === "All cases" ? x : "#" + x}
              </option>
            ))}
          </select>
          {history && (
            <Button variant="link" onClick={history}>
              View all <ArrowRight />
            </Button>
          )}
        </div>
      </div>
      <div className="scroll">
        <table>
          <thead>
            <tr>
              {[
                "Case",
                history ? "Dialect migration" : "Execution",
                history ? "Retrieval" : "Recorded",
                "Duration",
                "Verdict",
                "",
              ].map((c) => (
                <th key={c}>{c}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {runs
              .filter((r) => filter === "All cases" || filter === r.caseId)
              .map((r) => (
                <tr key={r.id} onClick={() => open(r)}>
                  <td>
                    <button className="flex items-center gap-3">
                      <span className="db">
                        <Database />
                      </span>
                      {title(r)}
                    </button>
                  </td>
                  <td>{history ? dialect(r.caseId) : source(r)}</td>
                  <td>
                    {history
                      ? retrieval(r.mode)
                      : r.started?.slice(0, 19) || r.id.slice(0, 15)}
                  </td>
                  <td>{duration(r.seconds)}</td>
                  <td>
                    <Badge run={r} />
                  </td>
                  <td>
                    <ChevronRight />
                  </td>
                </tr>
              ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
export function Analytics({ runs }: { runs: Run[] }) {
  const [metric, set] = useState("Calls");
  const metrics =
    metric === "Calls"
      ? ["retrieval_provider_calls", "model_calls"]
      : ["retrieval_latency_seconds", "model_latency_seconds"];
  const data = runs.map((r, i) => ({
    run: String(i + 1).padStart(2, "0"),
    name: title(r) + " · " + retrieval(r.mode),
    Retrieval: Math.round(r.metrics[metrics[0]]),
    Relay: Math.round(r.metrics[metrics[1]]),
  }));
  return (
    <section className="chart">
      <div className="heading">
        <h2>Inference activity</h2>
        <select
          aria-label="Inference metric"
          value={metric}
          onChange={(e) => set(e.target.value)}
        >
          <option>Calls</option>
          <option>Latency (s)</option>
        </select>
      </div>
      <div className="legend flex gap-5">
        <span className="dot">SIE retrieval</span>
        <span className="dot">Relay reasoning</span>
      </div>
      <ResponsiveContainer width="100%" height={210}>
        <AreaChart
          data={data}
          margin={{ left: -22, right: 13, top: 14, bottom: 0 }}
        >
          <defs>
            {["#0ca795", "#8874e5"].map((color, i) => (
              <linearGradient
                id={"grad" + i}
                key={i}
                x1="0"
                x2="0"
                y1="0"
                y2="1"
              >
                <stop offset="0%" stopColor={color} stopOpacity={0.28} />
                <stop offset="100%" stopColor={color} stopOpacity={0.015} />
              </linearGradient>
            ))}
          </defs>
          <CartesianGrid
            vertical={false}
            stroke="var(--line)"
            strokeDasharray="4 4"
          />
          <XAxis
            tickLine={false}
            axisLine={false}
            dataKey="run"
            tickMargin={10}
          />
          <YAxis tickLine={false} axisLine={false} tickMargin={9} />
          <Tooltip
            labelFormatter={(v) =>
              "Run " + v + " · " + data[Number(v) - 1]?.name
            }
            contentStyle={{
              background: "var(--panel)",
              borderColor: "var(--line)",
              borderRadius: 8,
            }}
          />
          {["Retrieval", "Relay"].map((key, i) => (
            <Area
              key={key}
              type="monotone"
              dataKey={key}
              stroke={i ? "#8b74df" : "#0aa392"}
              strokeWidth={2.5}
              fill={"url(#grad" + i + ")"}
              dot={{ r: 3, fill: "var(--panel)", strokeWidth: 2 }}
              isAnimationActive={false}
            />
          ))}
        </AreaChart>
      </ResponsiveContainer>
      <p className="text-center text-xs">
        Historical runs · chronological order
      </p>
    </section>
  );
}
export function Stats({ runs }: { runs: Run[] }) {
  const replay = runs.filter((r) => r.replay);
  const metrics = [
    ["Engineering runs", Layers3, runs.length, "Saved reports", "#437ce1"],
    [
      "Verified repairs",
      ShieldCheck,
      replay.filter((r) => status(r) === "Verified").length,
      "of " + replay.length + " re-verified",
      "#059887",
    ],
    [
      "Rejected proposals",
      XCircle,
      replay.filter((r) => status(r) === "Rejected").length,
      "Independent checks",
      "#df645f",
    ],
    [
      "SIE credits",
      Coins,
      format(
        runs.reduce((a, r) => a + Number(r.metrics.observed_sie_credits), 0),
      ),
      "Observed · partial",
      "#8965d7",
    ],
  ] as const;
  return (
    <div className="stats">
      {metrics.map(([name, Icon, value, desc, color]) => (
        <section key={name}>
          <div className="flex gap-2 items-center">
            <span className="tile" style={{ color, background: color + "17" }}>
              <Icon />
            </span>
            {name}
          </div>
          <strong>{value}</strong>
          <p>{desc}</p>
        </section>
      ))}
    </div>
  );
}
