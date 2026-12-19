#!/bin/bash
# Show run_all.sh progress (usage: ./scripts/experiments/progress.sh [run_name])

PROJ="$(cd "$(dirname "$0")/../.." && pwd)"
RUN_NAME="${1:-seed150}"
CAMPAIGN="$PROJ/results/$RUN_NAME"
if [[ ! -d "$CAMPAIGN/status" ]]; then
    echo "No sweep found at $CAMPAIGN"
    exit 1
fi

shopt -s nullglob
receipts=("$CAMPAIGN"/status/*.tsv)
printf '%s: %d summarized condition(s)\n' "$RUN_NAME" "${#receipts[@]}"
for condition in "$CAMPAIGN"/active/*; do
    [[ -d "$condition/done" ]] || continue
    done_runs=("$condition"/done/*)
    printf '  condition %s: %d completed directional runs\n' "${condition##*/}" "${#done_runs[@]}"
done
if [[ -s "$CAMPAIGN/shortfall.tsv" ]]; then
    echo "Shortfalls:"
    cat "$CAMPAIGN/shortfall.tsv"
fi
