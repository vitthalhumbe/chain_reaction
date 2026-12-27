#!/usr/bin/env bash
# Run from the development machine. Only the packaged application goes to EC2.
set -euo pipefail
cd "$(dirname "$(realpath "$0")")"
case "${1:-}" in
  --check|'') ;;
  *) echo 'Usage: ./deploy.sh [--check]' >&2; exit 2 ;;
esac

host=${DEPLOY_HOST:-13.232.225.170}
key=${DEPLOY_KEY:-/mnt/Data/Downloads/AWS-keyparis/chainreaction-key.pem}
backup_dir=${DEPLOY_BACKUPS:-"$HOME/.local/share/chainreaction/backups"}
[[ "$host" =~ ^[a-zA-Z0-9][a-zA-Z0-9.-]*$ ]] || exit 2
target="ubuntu@$host"
# Use the same explicit connection settings for SSH uploads and SCP backups.
# Skip machine-specific SSH includes while retaining known_hosts verification.
opts=(-F /dev/null -i "$key" -o BatchMode=yes -o IdentitiesOnly=yes -o StrictHostKeyChecking=yes
      -o ConnectTimeout=12 -o ServerAliveInterval=15 -o ServerAliveCountMax=4)
release="$(date -u +%Y%m%dT%H%M%SZ)-$(git rev-parse --short HEAD)-$RANDOM"
remote=".chainreaction/releases/$release"
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT

echo "Checking current working tree for release $release"
git status --short
.venv/bin/python -m pytest -q tests
(
  mkdir "$tmp/frontend"
  cp -R frontend/{package.json,package-lock.json,tsconfig.json,vite.config.ts,vitest.config.ts,index.html,src,public} "$tmp/frontend/"
  cd "$tmp/frontend"
  npm ci --prefer-offline --no-audit --no-fund
  npm run typecheck
  npm test
  VITE_API_BASE_URL='' VITE_ENABLE_V1_MOCK=false npm run build -- --outDir "$tmp/site"
)
test -s "$tmp/site/index.html"
# Include new Python sources even before a commit. No checkout, secrets or local data.
find backend schemas -type f \( -name '*.py' -o -name '*.sql' -o -path 'backend/datasets/*.json' \
    -o -path 'backend/agents/prompts/*.txt' -o -path 'backend/requirements.txt' \) ! -path '*/.*' -print0 |
    tar -cf "$tmp/release.tar" --null -T -
if find "$tmp/site" \( -type l -o -name '.*' -o -name '*.pem' -o -name '*.db*' -o -name '*.sqlite*' \) -print -quit | grep -q .; then
  echo 'Unexpected private file or symlink in frontend build' >&2; exit 1
fi
tar -rf "$tmp/release.tar" -C "$tmp" site
tar -rf "$tmp/release.tar" deployment/install.py
tar -tf "$tmp/release.tar" > "$tmp/list"
for file in backend/main.py backend/requirements.txt schemas/business.py site/index.html deployment/install.py \
    backend/agents/prompts/{orchestrator,procurement,production,logistics,finance}.txt; do
  grep -Fxq "$file" "$tmp/list"
done
if [[ "${1:-}" == --check ]]; then
  echo "Local checks and packaging passed. No connection to EC2."
  exit 0
fi

test -r "$key" || { echo 'Set DEPLOY_KEY to your SSH key path.' >&2; exit 1; }
umask 077
mkdir -p "$backup_dir"
echo "Staging $release on $target"
ssh "${opts[@]}" "$target" "set -e; umask 077; mkdir -p .chainreaction/releases; mkdir '$remote'; tar -xf - -C '$remote'" < "$tmp/release.tar"
ssh "${opts[@]}" "$target" "cd '$remote' && python3 deployment/install.py"
echo "Downloading the verified pre-deploy backup"
local_copy="$backup_dir/$host-$release.sqlite3"
scp "${opts[@]}" "$target:.chainreaction/backups/$release.sqlite3" "$local_copy.part" || {
  echo "Site deployed. Backup download failed. EC2 copy: ~/.chainreaction/backups/$release.sqlite3" >&2
  exit 1
}
chmod 600 "$local_copy.part"
mv "$local_copy.part" "$local_copy"
echo "Deployment complete. Local SQLite backup: $local_copy"
