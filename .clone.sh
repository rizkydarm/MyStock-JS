#!/bin/zsh
# Clone reference repos ONLY - strictly sequential, one at a time.
# No install, no build, no run.
set -u
cd /Users/rizkydarm/Projects/MyStock || exit 1

REPOS=(
  "TauricResearch/TradingAgents"
  "Fincept-Corporation/FinceptTerminal"
  "stefan-jansen/machine-learning-for-trading"
  "freqtrade/freqtrade"
  "AI4Finance-Foundation/FinRL"
  "AI4Finance-Foundation/FinRL-Trading"
)

for repo in "${REPOS[@]}"; do
  name="${repo##*/}"
  if [[ -d "$name/.git" ]] && git -C "$name" rev-parse HEAD >/dev/null 2>&1; then
    echo "SKIP  $name (already complete, $(du -sh "$name" | cut -f1))"
    continue
  fi
  rm -rf "$name"
  attempt=1
  while (( attempt <= 5 )); do
    echo "CLONE $repo (attempt $attempt)"
    if git clone "https://github.com/$repo.git" "$name"; then
      echo "OK    $name ($(du -sh "$name" | cut -f1))"
      break
    fi
    echo "RETRY $name"
    rm -rf "$name"
    (( attempt++ ))
    sleep 5
  done
  (( attempt > 5 )) && echo "FAIL  $repo after 5 attempts"
done

echo "=== FINAL SIZES ==="
for repo in "${REPOS[@]}"; do
  name="${repo##*/}"
  if [[ -d "$name/.git" ]] && git -C "$name" rev-parse HEAD >/dev/null 2>&1; then
    printf "%-32s %s\n" "$name" "$(du -sh "$name" | cut -f1)"
  else
    printf "%-32s %s\n" "$name" "MISSING/INCOMPLETE"
  fi
done
echo "TOTAL: $(du -sh . | cut -f1)"
