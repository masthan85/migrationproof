#!/usr/bin/env bash
# Core repository journeys with saved proposals and the local stand-in evaluator image. No model calls.
set -u
cd /home/claude/verify-main
PY=/tmp/review312/bin/python
E=/tmp/handover-run/out
W=/tmp/handover-run/work
IMG=$(cat /tmp/evalimg/image-id.txt)
mkdir -p "$E" "$W"
unset SIE_API_KEY ANTHROPIC_API_KEY MIGRATIONPROOF_MODEL_API_KEY
log() { printf '%s %s\n' "$(date -u +%H:%M:%S)" "$*" >> "$E/journeys.log"; }
run() { local name=$1; shift; local start=$(date +%s.%N); "$@" > "$E/$name.stdout.txt" 2>&1; local code=$?; local end=$(date +%s.%N); log "$name exit=$code seconds=$(printf '%.1f' "$(echo "$end - $start" | bc)") :: ${*:2}"; [ -s "$E/$name.stdout.txt" ] || rm -f "$E/$name.stdout.txt"; return $code; }
log "start; image=$IMG; python=$($PY --version 2>&1); docker=$(docker version --format '{{.Server.Version}}')"
for c in 8541 8315 8946; do
  run prepare-$c $PY -m migrationproof.phase2 prepare --case cases/repository/sqlglot-$c.json --workspace $W --output $E/prepare-$c.json
done
checkout() { $PY -c "import json,sys;print(json.load(open('$E/prepare-$1.json'))['checkout'])"; }
for p in 20261202-234103-sqlglot-8541-deepseek-sie_rerank 20261202-235531-sqlglot-8541-deepseek-none \
         20261202-235135-sqlglot-8946-deepseek-sie_rerank 20261203-004109-sqlglot-8946-deepseek-none \
         20261203-005117-sqlglot-8315-deepseek-none 20261203-004805-sqlglot-8315-deepseek-sie_rerank; do
  c=$(echo $p | sed -E 's/.*sqlglot-([0-9]+)-.*/\1/')
  run replay-$p $PY -m migrationproof.phase2 verify-proposal --case cases/repository/sqlglot-$c.json --checkout "$(checkout $c)" --image $IMG --proposal benchmarks/$p.json --workspace $W --output $E/replay-$p.json
done
# Human approval journey on a fresh disposable checkout.
run prepare-approval $PY -m migrationproof.phase2 prepare --case cases/repository/sqlglot-8541.json --workspace $W --output $E/prepare-approval.json
T=$($PY -c "import json;print(json.load(open('$E/prepare-approval.json'))['checkout'])")
P=benchmarks/20261202-234103-sqlglot-8541-deepseek-sie_rerank.json
D=$($PY -c "import json;print(json.load(open('$P'))['diff_sha256'])")
run apply-without-approval $PY -m migrationproof.phase2 apply-reviewed --case cases/repository/sqlglot-8541.json --checkout "$T" --proposal $P --image $IMG --reviewed-diff-sha256 $D --workspace $W --output $E/apply-without-approval.json
run apply-wrong-digest $PY -m migrationproof.phase2 apply-reviewed --case cases/repository/sqlglot-8541.json --checkout "$T" --proposal $P --image $IMG --reviewed-diff-sha256 0000000000000000000000000000000000000000000000000000000000000000 --approve-shared-change --workspace $W --output $E/apply-wrong-digest.json
git -C "$T" status --porcelain --untracked-files=all > $E/approval-checkout-status-before.txt
run apply-approved $PY -m migrationproof.phase2 apply-reviewed --case cases/repository/sqlglot-8541.json --checkout "$T" --proposal $P --image $IMG --reviewed-diff-sha256 $D --approve-shared-change --workspace $W --output $E/apply-approved.json
git -C "$T" status --porcelain --untracked-files=all > $E/approval-checkout-status-after.txt
git -C "$T" diff --stat >> $E/approval-checkout-status-after.txt
run apply-repeated $PY -m migrationproof.phase2 apply-reviewed --case cases/repository/sqlglot-8541.json --checkout "$T" --proposal $P --image $IMG --reviewed-diff-sha256 $D --approve-shared-change --workspace $W --output $E/apply-repeated.json
# Agent run without credentials: must stop before any model call.
run run-without-key $PY -m migrationproof.phase2 run-repository --case cases/repository/sqlglot-8541.json --checkout "$(checkout 8541)" --image $IMG --mode none --output $E/run-without-key.json
log "done"
