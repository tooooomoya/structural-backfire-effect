#!/bin/bash
# Full sensitivity sweep (usage: [RUN_NAME=name] [SEED_MAX=149] ./scripts/experiments/run_all.sh [condition IDs...])
set -euo pipefail

PROJ="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$PROJ"

conditions=()
for mu in 0.5 0.6 0.7 0.8 0.9; do
    for eps in 0.1 0.3 0.5 0.7 0.9; do
        for pt in 0.0 0.3; do
            conditions+=("HolmeKim $mu $eps m=2 A=1 pt=$pt")
        done
    done
done
for network in 'CNNR p=0.50 r=0.01' 'WS K=4 beta=0.1' 'ER p=0.002'; do
    read -r topology params <<< "$network"
    for mu in 0.5 0.6 0.7 0.8 0.9; do
        for eps in 0.1 0.3 0.5 0.7 0.9; do
            conditions+=("$topology $mu $eps $params")
        done
    done
done

if [[ "${1:-}" == --list ]]; then
    for i in "${!conditions[@]}"; do printf '%d\t%s\n' "$((i+1))" "${conditions[i]}"; done
    exit 0
fi

SEED_MAX="${SEED_MAX:-149}"
MAX_PARALLEL=18
if ! [[ "$SEED_MAX" =~ ^(0|[1-9][0-9]{0,5})$ ]]; then
    echo "Invalid SEED_MAX." >&2
    exit 2
fi
RUN_NAME="${RUN_NAME:-seed$(( SEED_MAX + 1 ))}"
if ! [[ "$RUN_NAME" =~ ^[a-zA-Z0-9][a-zA-Z0-9_-]*$ ]]; then
    echo "Invalid RUN_NAME." >&2
    exit 2
fi
declare -A requested=()
for id in "$@"; do
    if ! [[ "$id" =~ ^[1-9][0-9]{0,2}$ ]] || (( id > ${#conditions[@]} )); then
        echo "Unknown condition ID: $id" >&2
        exit 2
    fi
    requested[$id]=1
done

CAMPAIGN="$PROJ/results/$RUN_NAME"
if [[ "$RUN_NAME" == summary || "$RUN_NAME" == ablation || "$RUN_NAME" == robustness ]]; then
    echo "Reserved RUN_NAME: $RUN_NAME" >&2
    exit 2
fi
mkdir -p "$CAMPAIGN"/{summary,status,logs}
exec 9>"$CAMPAIGN/.lock"
flock -n 9 || { echo "Already running: $CAMPAIGN" >&2; exit 1; }

PY="$PROJ/venv/bin/python"
JUPYTER="$PROJ/venv/bin/jupyter"
export PATH="$PROJ/venv/bin:$PATH"
NOTEBOOK="$PROJ/notebooks/00_build_summary.ipynb"
fingerprint=$({
    printf 'seed_max=%s\n' "$SEED_MAX"
    printf '%s\n' "${conditions[@]}"
    find src lib -type f -print0 | sort -z | xargs -0 sha256sum
    sha256sum "$NOTEBOOK"
} | sha256sum)
if [[ -f "$CAMPAIGN/fingerprint.txt" ]] && [[ "$(cat "$CAMPAIGN/fingerprint.txt")" != "$fingerprint" ]]; then
    echo "Seed limit, condition list, or simulation inputs changed. Use a new RUN_NAME." >&2
    exit 1
fi
printf '%s\n' "$fingerprint" > "$CAMPAIGN/fingerprint.txt"
git rev-parse HEAD > "$CAMPAIGN/git_head.txt"
cp "$NOTEBOOK" "$CAMPAIGN/00_build_summary.ipynb"

BIN="$CAMPAIGN/bin"
mkdir -p "$BIN"
LIBCP="$(find "$PROJ/lib" -name '*.jar' -printf '%p:' | sort)$BIN"
javac -cp "$LIBCP" -d "$BIN" src/**/*.java

run_one() {
    local seed=$1 direction=$2
    local key="${seed}_${direction}"
    [[ ! -f "done/$key" ]] || return 0
    rm -rf "results/run_${seed}_dir_${direction}" || return
    java -Xmx2g -XX:+ExitOnOutOfMemoryError -cp "$LIBCP" \
        dynamics.OpinionDynamics "$seed" "$direction" > "logs/$key.log" 2>&1 || return
    touch "done/$key"
}
export -f run_one
export LIBCP

run_condition() {
    local id=$1 spec=$2
    local dir="$CAMPAIGN/active/$id" rel dest
    local receipt="$CAMPAIGN/status/$id.tsv"
    if [[ -f "$receipt" ]]; then
        printf '[SKIP] %s\n' "$(cat "$receipt")"
        return
    fi
    echo "[START] $id $spec"
    mkdir -p "$dir"/{done,logs,results}
    rel=$("$PY" - "$dir/config.yaml" $spec <<'PY'
import hashlib
import json
import sys

import yaml

path, topology, mu, eps, *params = sys.argv[1:]
network = {k: yaml.safe_load(v) for k, v in (pair.split("=", 1) for pair in params)}
cfg = dict(topology=topology, network_params=network, mu=float(mu), epsilon_s=float(eps))
with open(path, "w") as f:
    yaml.safe_dump(cfg, f, sort_keys=False)
net = "_".join(f"{k}_{v}" for k, v in sorted(network.items()))
exp_id = hashlib.md5(json.dumps(cfg, sort_keys=True).encode()).hexdigest()[:8]
print(f"{topology}/{net}/{exp_id}")
PY
)
    dest="$CAMPAIGN/summary/$rel"
    (
        cd "$dir"
        for ((seed=0; seed<=SEED_MAX; seed++)); do
            printf '%d 1.0\n%d -1.0\n' "$seed" "$seed"
        done | xargs -n 2 -P "$MAX_PARALLEL" bash -c 'run_one "$1" "$2"' _
    )
    rm -rf "$dir/staged"
    BACKFIRE_RUNS_DIR="$dir/results" BACKFIRE_SUMMARY_DIR="$dir/staged" \
        BACKFIRE_RUN_CONFIG="$dir/config.yaml" "$JUPYTER" nbconvert \
        --to notebook --execute --output-dir "$dir" --output executed.ipynb \
        --ExecutePreprocessor.timeout=7200 "$CAMPAIGN/00_build_summary.ipynb"

    "$PY" - "$dir" "$rel" "$SEED_MAX" "$id" "$dest" > "$receipt.tmp" <<'PY'
import json
from pathlib import Path
import sys

directory, rel, limit, condition, destination = sys.argv[1:]
directory = Path(directory)
limit = int(limit)
expected = {f"run_{seed}_dir_{direction}" for seed in range(limit + 1) for direction in (1.0, -1.0)}
if {p.name for p in (directory / "results").glob("run_*")} != expected:
    raise SystemExit("Raw run set does not match the requested seeds and directions")
summary = directory / "staged" / rel
selection = json.loads((summary / "selected_seeds.json").read_text())
seeds, n_valid = selection["selected"], selection["n_valid"]
if not 0 <= n_valid <= limit + 1 or len(seeds) != min(50, n_valid) or len(set(seeds)) != len(seeds):
    raise SystemExit(f"Invalid seed counts for condition {condition}")
if any(type(seed) is not int or not 0 <= seed <= limit for seed in seeds):
    raise SystemExit(f"Invalid seed ID for condition {condition}")
if (summary / "config.yaml").read_bytes() != (directory / "config.yaml").read_bytes():
    raise SystemExit(f"Config mismatch for condition {condition}")
if not (summary / "post_count_100step.csv").is_file():
    raise SystemExit(f"Missing posting summary for condition {condition}")
print(condition, limit + 1, n_valid, len(seeds), destination, sep="\t")
PY
    mkdir -p "$(dirname "$dest")"
    rm -rf "$dest"
    mv "$dir/staged/$rel" "$dest"
    mv "$dir/executed.ipynb" "$CAMPAIGN/logs/$id.ipynb"
    mv "$receipt.tmp" "$receipt"
    printf '[N-CHECK] %s\n' "$(cat "$receipt")"
    rm -rf "$dir"
}

for i in "${!conditions[@]}"; do
    id=$((i+1))
    if (( ${#requested[@]} == 0 )) || [[ -v "requested[$id]" ]]; then
        run_condition "$id" "${conditions[i]}"
    fi
done
awk -F '\t' '$4 < 50' "$CAMPAIGN"/status/*.tsv > "$CAMPAIGN/shortfall.tsv"
echo "Selected conditions complete. Summary: $CAMPAIGN/summary"
if [[ -s "$CAMPAIGN/shortfall.tsv" ]]; then
    echo "Conditions with fewer than 50 eligible seeds:"
    cat "$CAMPAIGN/shortfall.tsv"
fi
