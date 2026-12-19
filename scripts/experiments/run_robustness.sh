#!/bin/bash
# One-factor-at-a-time robustness sweep for N, S_fol, and Delta.
set -euo pipefail
PROJ="$(cd "$(dirname "$0")/../.." && pwd)"; cd "$PROJ"

BASE_M=2; BASE_A=1; BASE_PT=0.3; BASE_MU=0.7; BASE_EPS=0.5
TARGET_SEEDS="${SEEDS:-$(seq 0 79 | tr '\n' ' ')}"
MAX_PARALLEL=18; JAVA_HEAP="2g"
OUTROOT="${OUTROOT:-results/robustness}"

# tag  n_agents  max_followees  manip_delta
CONDITIONS=(
  "N500   500  10 0.01"
  "N2000  2000 10 0.01"
  "S5     1000 5  0.01"
  "S20    1000 20 0.01"
  "S40    1000 40 0.01"
  "DL005  1000 10 0.005"
  "DL02   1000 10 0.02"
  "DL05   1000 10 0.05"
)
SELECT=("$@")

CONFIG_BACKUP="$(mktemp)"; cp config.yaml "$CONFIG_BACKUP"
trap 'cp "$CONFIG_BACKUP" config.yaml; rm -f "$CONFIG_BACKUP"' EXIT

echo "=== Compiling ==="
LIBCP="$(find lib -name '*.jar' 2>/dev/null | tr '\n' ':')bin"
rm -rf bin && mkdir -p bin
javac -cp "$LIBCP" -d bin src/**/*.java

run_one() {
    java -Xmx${JAVA_HEAP} -XX:+ExitOnOutOfMemoryError -cp "${LIBCP}:bin" \
         dynamics.OpinionDynamics "$1" "$2" "${OUTROOT#results/}/$3" > "logs/rob_$3_$1_$2.log" 2>&1
}
export -f run_one; export LIBCP JAVA_HEAP OUTROOT

mkdir -p logs
for cond in "${CONDITIONS[@]}"; do
    read -r tag n sfol delta <<< "$cond"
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
    echo "--- $tag : N=$n S_fol=$sfol delta=$delta ---"
    # config.yaml is read at JVM start-up, so conditions run sequentially.
    cat > config.yaml <<EOF
topology: HolmeKim
network_params:
  m: $BASE_M
  A: $BASE_A
  pt: $BASE_PT
mu: $BASE_MU
epsilon_s: $BASE_EPS
manip_shift: true
manip_rho_mode: fixed
manip_rho_value: 0.5
manip_delta: $delta
n_agents: $n
max_followees: $sfol
EOF
    mkdir -p "$OUTROOT/$tag"; cp config.yaml "$OUTROOT/$tag/config.yaml"
    for seed in $TARGET_SEEDS; do echo "$seed 1.0 $tag"; echo "$seed -1.0 $tag"; done \
        | xargs -n 3 -P "$MAX_PARALLEL" bash -c 'run_one "$1" "$2" "$3"' _
    echo "  done: $tag"
done
echo "=== robustness finished ==="
