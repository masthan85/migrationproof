import { Suspense, lazy, useState } from "react";
import { ArrowRight, ShieldCheck } from "lucide-react";
import { Button } from "./components/ui/button";
import {
  type Run,
  type EventRecord,
  source,
  title,
  dialect,
  format,
  status,
} from "./data";
import { Badge } from "./dashboard";
const Diff = lazy(() => import("./diff"));
export function Raw({ name, data }: { name: string; data: unknown }) {
  return (
    <details>
      <summary>{name}</summary>
      <pre>{JSON.stringify(data, null, 2)}</pre>
    </details>
  );
}
function Timeline({ items }: { items: EventRecord[] }) {
  return (
    <>
      {!items.length && <p>No recorded operations.</p>}
      {items.map((e, i) => {
        const credits = (e.usage || e.provider_usage)?.credits_debited;
        return (
          <details key={i}>
            <summary>
              <span className="num">{String(i + 1).padStart(2, "0")}</span>
              {{
                embed: "Encode",
                rerank: "Score",
                model: "Relay",
                evidence: "Retrieved",
              }[e.action] || e.action}{" "}
              {e.tool || e.action_name || e.path}{" "}
              {e.start_line && " L" + e.start_line + "–" + e.end_line}{" "}
              {e.rank && " · rank " + e.rank} {e.cache_hit ? " · cached" : ""}{" "}
              {e.outcome} {e.seconds != null && " · " + format(e.seconds) + "s"}{" "}
              {credits != null && " · " + credits + " credits"}
            </summary>
            <pre>{JSON.stringify(e, null, 2)}</pre>
          </details>
        );
      })}
    </>
  );
}
function Verification({ run }: { run: Run }) {
  const verdict = run.replay || run,
    v = verdict.verification;
  if (!v) return <p>No verification recorded for this execution.</p>;
  return (
    <>
      <div className="heading">
        <h2>
          {run.replay
            ? "Historical independent verification"
            : run.kind === "historical"
              ? "Original verification"
              : "Execution verification"}
        </h2>
        <Badge run={run} />
      </div>
      <p>
        {v.diagnostic} · Regressions {v.regression_passed ?? "—"}/
        {v.regression_total} · {v.regression_suite_status}
      </p>
      {v.regression_exceptions?.map((t) => (
        <p className="warn" key={t}>
          Allowed exception · {t}
        </p>
      ))}
      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th>Source SQL</th>
              <th>Target SQL</th>
              <th>Behaviour</th>
            </tr>
          </thead>
          <tbody>
            {v.details?.queries?.map((q, i) => (
              <tr key={i}>
                <td>
                  <code>{q.source_sql}</code>
                </td>
                <td>
                  <code>{q.target_sql}</code>
                </td>
                <td>
                  {q.checks?.length
                    ? q.checks.every((c) => c.passed)
                      ? "Match"
                      : "Mismatch"
                    : "No result"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Raw name="Baseline evidence" data={verdict.baseline} />
      <Raw name="Behavioural checks and regressions" data={v} />
      {run.replay && (
        <Raw
          name={"Original verdict · " + run.status}
          data={run.verification}
        />
      )}
    </>
  );
}
export function Details({
  run: r,
  page,
  dark,
  go,
  start,
  controls,
  busy,
}: {
  run: Run;
  page: number;
  dark: boolean;
  go: (n: number) => void;
  start: (kind: string, approve?: boolean) => void;
  controls: Run[];
  busy: boolean;
}) {
  const [digest, set] = useState("");
  const events = r.events || [],
    retrieval =
      r.retrieval_events ||
      events.filter((e) => ["embed", "rerank", "search"].includes(e.action)),
    relay = (r.actions || events).filter((e) =>
      ["model", "model_failure"].includes(e.action),
    );
  const canVerify =
    ["historical", "engineering"].includes(r.kind) &&
    r.status === "verified_repair";
  return (
    <>
      <section>
        <div className="heading">
          <h2>
            {title(r)} · {dialect(r.caseId)}
          </h2>
          <Badge run={r} />
        </div>
        <p>
          {source(r)} · {r.id}
        </p>
        {r.report && <p>Proposal · {r.report}</p>}
        {r.checkout && (
          <p>
            Disposable checkout · work/studio/{r.id}/{r.checkout}
          </p>
        )}
        {r.error && <p className="bad">{r.error}</p>}
        <div className="actions mt-4">
          {[
            "Activity",
            "SIE monitor",
            "Source diff",
            "Verification",
            "Approval",
          ].map((x, i) => (
            <Button
              key={x}
              variant={page === i + 2 ? "default" : "outline"}
              onClick={() => go(i + 2)}
            >
              {x}
            </Button>
          ))}
        </div>
      </section>
      {page === 2 && (
        <>
          <section>
            <h2>Agent activity</h2>
            <Timeline items={r.events?.length ? r.events : r.actions || []} />
            {r.ranked && <Raw name="Returned ranking" data={r.ranked} />}
          </section>
          <section>
            <Raw name="Full audit evidence" data={r} />
          </section>
        </>
      )}
      {page === 3 && (
        <>
          <section>
            <h2>Superlinked SIE</h2>
            <p>Encode · BAAI/bge-m3</p>
            <p>Score · Qwen/Qwen3-Reranker-0.6B</p>
            <p>
              Relay ·{" "}
              {r.model ||
                (relay[0]?.action_name &&
                  "deepseek-ai/DeepSeek-V4.1-Flash-1017") ||
                "No recorded model"}
            </p>
            {r.metrics && (
              <>
                <p>
                  {format(+r.metrics.observed_sie_credits)} observed credits ·{" "}
                  {r.metrics.credits_complete ? "Complete" : "Partial"}
                </p>
                <Raw name="Usage and measured latency" data={r.metrics} />
              </>
            )}
          </section>
          <section>
            <h2>Ranked evidence</h2>
            <Timeline
              items={
                r.evidence?.length
                  ? r.evidence
                  : events.some((e) => e.action === "evidence")
                    ? events.filter((e) => e.action === "evidence")
                    : retrieval.filter((e) => e.action === "search")
              }
            />
          </section>
          <section>
            <h2>Relay decisions · {relay.length}</h2>
            <Timeline items={relay} />
          </section>
          <section>
            <h2>Retrieval operations</h2>
            <Timeline items={retrieval.filter((e) => e.action !== "search")} />
          </section>
        </>
      )}
      {page === 4 && (
        <section>
          <div className="heading">
            <h2>Proposed changes</h2>
            <Button variant="link" onClick={() => go(5)}>
              Verification <ArrowRight />
            </Button>
          </div>
          {r.patch ? (
            <>
              <p>Changed hunks · SHA-256 {r.diff_sha256 || "unavailable"}</p>
              <Suspense fallback="Loading Monaco…">
                <Diff patch={r.patch} dark={dark} />
              </Suspense>
              <details>
                <summary>Exact unified diff</summary>
                <pre>{r.patch}</pre>
              </details>
            </>
          ) : (
            <p>No patch recorded.</p>
          )}
        </section>
      )}
      {page === 5 && (
        <section>
          <Verification run={r} />
          {canVerify && (
            <Button
              className="mt-4"
              disabled={busy}
              onClick={() => start("verify")}
            >
              <ShieldCheck />
              Re-verify in Docker
            </Button>
          )}
        </section>
      )}
      {page === 6 && (
        <>
          <section>
            <h2>Exact-diff approval</h2>
            <p>
              Re-verification is mandatory. Application targets a fresh
              disposable checkout. No commit or push.
            </p>
            {canVerify && status(r) === "Verified" ? (
              <>
                <pre>{r.patch}</pre>
                <label>
                  Reviewed SHA-256 · {r.diff_sha256}
                  <input
                    placeholder="Paste the full digest to approve"
                    value={digest}
                    onChange={(e) => set(e.target.value)}
                  />
                </label>
                <div className="actions">
                  <Button
                    variant="outline"
                    disabled={busy}
                    onClick={() => start("apply", false)}
                  >
                    Try without approval
                  </Button>
                  <Button
                    disabled={busy || !digest || digest !== r.diff_sha256}
                    onClick={() => start("apply", true)}
                  >
                    Approve, re-verify and apply
                  </Button>
                </div>
              </>
            ) : (
              <p>Choose a verified proposal to request application.</p>
            )}
          </section>
          <section>
            <h2>Historical safety demonstration · #8541</h2>
            <Raw name="Unapproved application refused" data={controls[0]} />
            <Raw
              name="Approved application and re-verification"
              data={controls[1]}
            />
          </section>
        </>
      )}
    </>
  );
}
