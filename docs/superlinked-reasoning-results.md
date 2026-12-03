# Superlinked SIE reasoning and retrieval evidence

Primary reasoner: DeepSeek-V4.1-Flash (`deepseek-ai/DeepSeek-V4.1-Flash-1017`) through SIE Relay. Retrieval: BGE-M3 (`BAAI/bge-m3`) embedding shortlist with Qwen3-Reranker-0.6B when the `sie_rerank` mode is selected. Reports identify exact model/settings and preserve provider-reported credits.

All case runs below are pinned at SQLGlot revision `2e86ded7d0f6474e9041882058358616fb911464`. These are genuine agent runs that generated source diffs or recorded an unsuccessful outcome, not mocked reasoning or historical snapshot replay. User-run strengthened replay on 3 December confirmed both #8541 patches (58/58 regression tests each), both #8946 patches (51/51 each), and the #8315 no-retrieval patch. Its 13-test regression selection had two exact superseded-assertion failures and no other failures; those two are exceptions, not passes. It rejected the earlier two-argument #8315 rerank false positive. The latest #8315 reranked patch passed eight 36-row independent checks but introduced one unjustified Snowflake regression and was not accepted. An initial #8541 replay hit SQLGlot `ParseError`; after parser-error handling was fixed, both repairs passed. Full status: [Infer-a-thon status](inferathon-status.md).

## DeepSeek source repair trials

| Case / condition | Report | Result at run time | Seconds | Model calls | Input / output tokens | SIE credits |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| #8541 / SIE rerank | `20261202-234103` | verified, 58/58 regressions | 212.5 | 16 | 178,964 / 32,573 | 9,863 |
| #8541 / no retrieval | `20261202-235531` | verified, 58/58 regressions | 276.1 | 17 | 103,504 / 56,247 | 9,864 |
| #8946 / SIE rerank | `20261202-235135` | verified, 51/51 regressions | 115.5 | 5 | 44,945 / 17,670 | 3,559 |
| #8946 / no retrieval | `20261203-004109` | verified, 51/51 regressions | 362.5 | 21 | 110,500 / 75,396 | 12,373 |
| #8315 / SIE rerank | `20261202-234723` | unresolved: patch was refused by then-current tool validation | 243 | 10 | report contains call details | 10,000 |
| #8315 / SIE rerank | `20261203-000538` | rejected: regression failure, including Snowflake behavior | 925 | 22 | report contains call details | 38,584 |
| #8315 / no retrieval | `20261203-002112` | unresolved: wrong patch and truncated output | 1,115 | 28 | report contains call details | 33,842 |
| #8315 / SIE rerank | `20261203-004805` | accepted by old probes; later strengthened replay rejected false positive | 166 | 9 | report contains call details | 6,985 |
| #8315 / no retrieval | `20261203-005117` | verified by old verifier; strengthened replay passed hidden probes; 2 superseded assertions excepted, 0 other failures | 535.3 | 24 | 153,828 / 115,298 | 18,462 |
| #8315 / SIE rerank | `20261203-074423` | unresolved: Snowflake regression failure; no accepted repair | 448.2 | 14 | 208,536 / 82,745 | 16,205 |
| #8315 / SIE rerank | `20261203-155750` | unresolved: 8/8 independent queries passed, one unjustified Snowflake regression failure, two superseded Postgres assertions excepted; one patch attempt | 900.0 (budget; model time 862.8) | 24 | 420,704 / 153,395 observed; incomplete final usage | 35,920 observed; incomplete |

The two #8315 assertions are the exact Postgres expected-SQL cases rewritten by
merged upstream [PR #8320](https://github.com/tobymao/sqlglot/pull/8320). The current
verifier records them as justified exceptions, not as passes. No other failing
assertion is excepted. The earlier rerank false positive and Snowflake failure remain
in the report index and must not be hidden from a competition demonstration.

The latest run used 24 model calls but made only one patch attempt. After its
patch failed the regression suite, the trace shows 9 further investigation
decisions and a truncated-response retry before a final timeout limited to 2.25
seconds. Model inputs grew from 5,086 to roughly 31,000 tokens per decision. One
invalid read was refused safely. The output/token and credit totals are observed
partial totals because the last call did not report usage. The run's exact event
trace, failure identity and generated patch are preserved in
[`20261203-155750-final-sqlglot-8315-deepseek-sie_rerank.json`](../benchmarks/20261203-155750-final-sqlglot-8315-deepseek-sie_rerank.json)
and its matching `.diff`.

## Retrieval comparison: observed values only

Each retrieval/no-retrieval cell is one run (`n=1`). For #8541 the SIE rerank run
finished 63.6 seconds earlier and used one fewer model call, while observed credits
were essentially equal (9,863 vs 9,864). For #8946 the rerank run finished 247.0
seconds earlier, used 16 fewer model calls, and reported 8,814 fewer credits. These
observations do not establish causality or a general performance advantage; token
mix differed, and a single pair per case is not statistically meaningful. SIE
credits are not converted to USD in this evidence. Rerank activity and latency are
retained in each report's `retrieval_events` and `metrics`.

## Earlier model and contract failures retained

The repository also retains unsuccessful Qwen runs (`20261202-110845`,
`113705`, `114717`, `122050`, `123448`), Claude/GLM experiments
(`20261202-164014`, `20261202-171152`), provider-contract reports and probe reports.
They include blocked/repeated investigation, invalid tool arguments, HTTP/provider
errors, output truncation and timeouts. These were useful for identifying bugs in
tool recovery and provider behavior; they are not success cases and are excluded
from the DeepSeek comparison above. The raw JSON files have not been overwritten.

## Current verification change

The earlier verifier's feedback exposed details that allowed a model to adapt to
visible probes. Current code expands private extrema probes to 2–5 arguments and all
32 five-column NULL masks, plus ties, duplicates, zero and mixed signs. Division
probes cover `a/b`, `b/a`, and `(a+b)/b` with NULL and zero cases. The model sees
only aggregate pass/fail information and allowlisted generic diagnostics; detailed
queries, fixture schemas, values and regression assertion identities stay in the
human report. Offline tests verify that separation. Docker is not available in this
execution environment. User-run reports are preserved: both #8541 and #8946 repairs
and the #8315 no-retrieval patch passed the strengthened probes; the old #8315 rerank
false positive failed them. The initial #8541 reports ended with `ParseError`; after
parser-error handling was fixed, both patches passed on replay. The latest #8315
rerank attempt remains rejected due to its Snowflake regression; another rerank
repair is optional for submission. Since PR #16 the agent limits the next decision after a
failed repository patch to a focused patch or stop, preserving the remaining wall
budget without exposing verifier internals. The user's live safety demonstration
passed: the exact #8541 diff was reverified in Docker at 58/58 after explicit
approval and applied only to a disposable checkout. Its complete refusal, approval,
and verification reports are in
[`safety-demo-20261203-184950/`](../benchmarks/safety-demo-20261203-184950/).

Each `.json` report and matching `.diff` (when a patch was produced) is preserved in
[`../benchmarks/`](../benchmarks/). The authoritative status and exact next commands
are in [inferathon-status.md](inferathon-status.md).
