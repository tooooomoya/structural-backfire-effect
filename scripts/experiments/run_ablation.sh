#!/bin/bash
# Manipulation ablation sweep (usage: [SEED_FILE=...] [OUTROOT=...] ./scripts/experiments/run_ablation.sh [TAG ...])
set -euo pipefail

PROJ="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$PROJ"

BASE_M=2; BASE_A=1; BASE_PT=0.3
BASE_MU=0.7; BASE_EPS=0.5

TARGET_SEEDS="$(seq 0 79 | tr '\n' ' ')"
MAX_PARALLEL=18
JAVA_HEAP="2g"
OUTROOT="${OUTROOT:-results/ablation}"
if ! [[ "$OUTROOT" =~ ^results/ablation([_-][a-zA-Z0-9_-]+)?$ ]]; then
    echo "OUTROOT must be results/ablation or a suffixed ablation directory." >&2
    exit 2
fi
if [[ -n "${SEED_FILE:-}" ]]; then
    TARGET_SEEDS=$(python3 - "$SEED_FILE" <<'PYEOF'
import json
import sys
with open(sys.argv[1]) as f:
    seeds = json.load(f)["selected"]
if len(seeds) != 50 or any(type(seed) is not int or seed < 0 for seed in seeds) or len(set(seeds)) != 50:
    raise SystemExit("Expected 50 distinct nonnegative integer seed IDs")
print(" ".join(map(str, sorted(seeds))))
PYEOF
    )
    mkdir -p "$OUTROOT"
    if [[ -f "$OUTROOT/seeds.txt" ]]; then
        if [[ "$(cat "$OUTROOT/seeds.txt")" != "$TARGET_SEEDS" ]]; then
            echo "Seed list changed. Use a new OUTROOT." >&2
            exit 1
        fi
    elif compgen -G "$OUTROOT/*/" > /dev/null; then
        echo "Existing output has no recorded seed list. Use a new OUTROOT." >&2
        exit 1
    fi
    printf '%s\n' "$TARGET_SEEDS" > "$OUTROOT/seeds.txt"
elif [[ -f "$OUTROOT/seeds.txt" ]]; then
    echo "Use the original SEED_FILE to resume this run." >&2
    exit 1
fi

# tag shift rho_mode rho_value
CONDITIONS=(
  "A      false free   0.5"
  "B      false fixed  0.5"
  "C      true  free   0.5"
  "Cprime true  freeze 0.5"
  "D      true  fixed  0.5"
  "E10    true  fixed  0.1"
  "E20    true  fixed  0.2"
  "E30    true  fixed  0.3"
  "E40    true  fixed  0.4"
)
# (rho_value is ignored unless mode == fixed)

SELECT=("$@")

# config.yaml is a tracked file that the runs overwrite per condition: keep a copy and
# restore it on exit (normal end, error or interrupt).
CONFIG_BACKUP="$(mktemp)"
cp config.yaml "$CONFIG_BACKUP"
trap 'cp "$CONFIG_BACKUP" config.yaml; rm -f "$CONFIG_BACKUP"' EXIT

echo "=== Compiling ==="
LIBCP="$(find lib -name '*.jar' 2>/dev/null | tr '\n' ':')bin"
rm -rf bin && mkdir -p bin
javac -cp "$LIBCP" -d bin src/**/*.java

run_one() {
    local seed=$1 dir=$2 tag=$3
    java -Xmx${JAVA_HEAP} -XX:+ExitOnOutOfMemoryError -cp "${LIBCP}:bin" \
         dynamics.OpinionDynamics "$seed" "$dir" "${OUTROOT#results/}/${tag}" \
         > "logs/${OUTROOT#results/}_${tag}_${seed}_${dir}.log" 2>&1
}
export -f run_one
export LIBCP JAVA_HEAP OUTROOT

mkdir -p logs
for cond in "${CONDITIONS[@]}"; do
    read -r tag shift mode val <<< "$cond"
    if [[ ${#SELECT[@]} -gt 0 ]] && [[ ! " ${SELECT[*]} " =~ " ${tag} " ]]; then continue; fi
    if [[ -d "$OUTROOT/$tag" ]]; then
        # A directory may have been created by an interrupted sweep.
        for seed in $TARGET_SEEDS; do
            for direction in 1.0 -1.0; do
                run="$OUTROOT/$tag/run_${seed}_dir_${direction}"
                if [[ ! -f "$run/posts/post_result_40000_40000.csv" &&
                      ! -f "$run/posts/post_result_20000_20000.csv" ]]; then
                    echo "[ERROR] Incomplete output in $run. Move the condition directory aside to rerun." >&2
                    exit 1
                fi
            done
        done
        echo "[SKIP] $tag: output exists for all requested trials"
        continue
    fi

    echo "------------------------------------------------------"
    echo "  condition $tag : shift=$shift rho_mode=$mode rho_value=$val"
    echo "------------------------------------------------------"
    # config.yaml is read by every JVM at start-up, so conditions run sequentially.
    cat > config.yaml <<EOF
topology: HolmeKim
network_params:
  m: $BASE_M
  A: $BASE_A
  pt: $BASE_PT
mu: $BASE_MU
epsilon_s: $BASE_EPS
manip_shift: $shift
manip_rho_mode: $mode
manip_rho_value: $val
EOF
    mkdir -p "$OUTROOT/$tag"
    cp config.yaml "$OUTROOT/$tag/config.yaml"   # provenance

    for seed in $TARGET_SEEDS; do echo "$seed 1.0 $tag"; echo "$seed -1.0 $tag"; done \
        | xargs -n 3 -P "$MAX_PARALLEL" bash -c 'run_one "$1" "$2" "$3"' _
    echo "  done: $tag"
done
echo "=== ablation finished ==="
