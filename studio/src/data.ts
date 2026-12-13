export type EventRecord = {
  action: string;
  tool?: string;
  seconds?: number;
  outcome?: string;
  action_name?: string;
  cache_hit?: boolean;
  usage?: Record<string, number>;
  provider_usage?: Record<string, number>;
  elapsed?: number;
  start_line?: number;
  end_line?: number;
  rank?: number;
  path?: string;
  text?: string;
};
export type Verification = {
  independent_passed: boolean;
  diagnostic: string;
  regression_total: number;
  regression_passed: number | null;
  regression_exceptions?: string[];
  regression_suite_status?: string;
  details?: {
    queries?: {
      source_sql: string;
      target_sql: string;
      checks: { passed: boolean }[];
    }[];
  };
};
export type Run = {
  id: string;
  caseId: string;
  kind: string;
  status: string;
  mode: string;
  started?: string;
  replay?: Run;
  metrics: Record<string, number>;
  seconds: number;
  evidence?: EventRecord[];
  actions?: EventRecord[];
  events?: EventRecord[];
  retrieval_events?: EventRecord[];
  patch?: string;
  diff_sha256?: string;
  verification?: Verification;
  baseline?: Verification;
  error?: string;
  model?: string;
  report?: string;
  ranked?: unknown[];
  checkout?: string;
};
export type State = {
  reports: Run[];
  cases: Record<string, string>;
  active?: Run;
  controls: Run[];
};
export type Health = {
  docker: string;
  image: string;
  key: boolean;
  git: boolean;
};
export const dialect = (id: string) =>
  id === "8315" ? "DuckDB → SQLite" : "SQLite → DuckDB";
export const status = (r: Run) =>
  ({
    verified_repair: "Verified",
    unverified_proposal: "Rejected",
    applied_with_human_approval: "Applied",
    unresolved: "Unresolved",
    blocked: "Blocked",
    running: "Running",
    ranked: "Ranked",
    failed: "Failed",
  })[r.replay?.status || r.status] || r.status;
export const format = (n: number) =>
  n.toLocaleString("en-US", { maximumFractionDigits: 2 });
export const duration = (n: number) =>
  n
    ? Math.floor(n / 60) +
      "m " +
      String(Math.floor(n % 60)).padStart(2, "0") +
      "s"
    : "—";
export const retrieval = (mode: string) =>
  ({
    sie_rerank: "SIE rerank",
    sie_embeddings: "SIE embeddings",
    none: "None",
    lexical: "Lexical",
  })[mode];
export const title = (r: Run) => "SQLGlot #" + r.caseId;
export const source = (r: Run) =>
  r.kind === "historical"
    ? "Evidence replay"
    : {
        engineering: "Live engineering",
        demo: "Live SIE demonstration",
        verify: "Docker re-verification",
        apply: "Approval control",
      }[r.kind];
export const label = (r: Run) =>
  [
    title(r),
    source(r),
    r.kind === "historical" ? r.id.slice(0, 15) : r.started?.slice(0, 19),
    ["apply", "verify"].includes(r.kind) ? status(r) : retrieval(r.mode),
  ].join(" · ");
export const token = location.hash.slice(1) || sessionStorage.studio || "";
if (location.hash) {
  sessionStorage.studio = token;
  history.replaceState(null, "", "/");
}
export async function request(
  url: string,
  body?: object,
  signal?: AbortSignal,
) {
  const response = await fetch("/api/" + url, {
    method: body ? "POST" : "GET",
    headers: { "X-Studio": token, "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
  if (!response.ok)
    throw Error(
      (await response.json()).detail ||
        "Session unavailable. Reopen Studio with the launcher.",
    );
  return response;
}
