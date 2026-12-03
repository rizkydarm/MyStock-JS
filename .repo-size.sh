#!/bin/zsh
# Estimate GitHub repo clone size BEFORE cloning.
# Usage: zsh .repo-size.sh owner/repo [owner/repo ...]
# Note: GitHub API "size" is the bare object store in KB. Working tree adds ~10-15%.
set -u
total=0
for r in "$@"; do
  json=$(curl -sL -H "Accept: application/vnd.github+json" "https://api.github.com/repos/$r")
  size=$(print -r -- "$json" | python3 -c 'import sys,json
try:
    d=json.load(sys.stdin)
    print(d.get("size") if "size" in d else -1)
except Exception:
    print(-1)' 2>/dev/null)
  if [ "$size" = "-1" ] || [ "$size" = "" ]; then
    msg=$(print -r -- "$json" | python3 -c 'import sys,json
try: print(json.load(sys.stdin).get("message","unknown error"))
except Exception: print("bad response")' 2>/dev/null)
    printf "%-46s ERROR: %s\n" "$r" "$msg"
  else
    mb=$(python3 -c "print(f'{$size/1024:.0f} MB')")
    printf "%-46s %10s  (est. on disk ~%s)\n" "$r" "$mb" "$(python3 -c "print(f'{$size/1024*1.12:.0f} MB')")"
    total=$((total + size))
  fi
done
printf "%-46s %10s  (est. on disk ~%.1f GB)\n" "TOTAL" "$(python3 -c "print(f'{$total/1024:.0f} MB')")" "$(python3 -c "print($total/1024*1.12/1024)")"
