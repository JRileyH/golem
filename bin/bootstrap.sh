#!/usr/bin/env bash
# First-time setup for golem: `bin/bootstrap.sh server` on the box that serves it,
# `bin/bootstrap.sh local` on a laptop; plain `bin/bootstrap.sh` again later keeps the
# mode .env is in. Safe to re-run. Never prints secret values.
set -euo pipefail

cd "$(dirname "$0")/.."

env_file=.env
mode=${1:-}
if [[ -z $mode && -f $env_file ]]; then
  # Again on a box set up before: the mode it's in (local mode reads repos from var/git).
  if grep -q '^DEPLOYER_GIT_SOURCE=local$' "$env_file"; then mode=local; else mode=server; fi
fi
if [[ $mode != local && $mode != server ]]; then
  echo "usage: bin/bootstrap.sh local|server" >&2
  exit 2
fi

if [[ ! -f $env_file ]]; then
  cp .env.example "$env_file"
  echo "created .env from .env.example"
fi
chmod 600 "$env_file"

# The value of KEY in .env (empty if missing).
get() {
  awk -v k="$1" 'index($0, k "=") == 1 { v = substr($0, length(k) + 2) } END { print v }' "$env_file"
}

# Set KEY=VALUE in .env, replacing any existing line.
put() {
  awk -v k="$1" -v v="$2" '
    index($0, k "=") == 1 { if (!done) print k "=" v; done = 1; next }
    { print }
    END { if (!done) print k "=" v }' "$env_file" > "$env_file.tmp"
  mv "$env_file.tmp" "$env_file"
  chmod 600 "$env_file"
}

# Remove KEY from .env, if it's there.
drop() {
  if [[ -n $(awk -v k="$1" 'index($0, k "=") == 1' "$env_file") ]]; then
    awk -v k="$1" 'index($0, k "=") != 1' "$env_file" > "$env_file.tmp"
    mv "$env_file.tmp" "$env_file"
    chmod 600 "$env_file"
    echo "removed $1"
  fi
}

# Set KEY only if it is missing or empty.
default() {
  if [[ -z $(get "$1") ]]; then
    put "$1" "$2"
    echo "set $1"
  fi
}

# Mode settings: always applied, so the file matches the box it's on.
mode_setting() {
  if [[ $(get "$1") != "$2" ]]; then
    put "$1" "$2"
    echo "set $1=$2"
  fi
}

# Git in this checkout, whoever owns it (the deployer runs this as the owner; an installer may not).
checkout_git() {
  git -c safe.directory="$PWD" "$@"
}

if [[ -z $(get DEPLOYER_SECRET) ]]; then
  put DEPLOYER_SECRET "$(openssl rand -hex 32)"
  echo "generated DEPLOYER_SECRET"
fi
if [[ -z $(get DEPLOYER_ADMIN_SECRET) ]]; then
  put DEPLOYER_ADMIN_SECRET "$(openssl rand -hex 32)"
  echo "generated DEPLOYER_ADMIN_SECRET"
fi
default HARNESS claude
# Where this checkout is, for upgrades from the web app (the deployer mounts it at this path).
mode_setting GOLEM_HOST_DIR "$(pwd)"
# Replaced by COMPOSE_FILE (compose.http.yml, below).
drop COMPOSE_PROFILES

# --- Which golem this box runs ---------------------------------------------------------
# The channel is the branch this checkout is on: stable or edge, whose images GitHub Actions
# built, or main, which only a golem dev's box follows, building golem itself.
branch=$(checkout_git rev-parse --abbrev-ref HEAD 2>/dev/null) || branch=""
if [[ -z $(get GOLEM_DEV) ]]; then
  # First time: a checkout of main is a golem dev's (every box was, before channels); local
  # mode is someone working on golem.
  if [[ $mode == local || $branch == main ]]; then put GOLEM_DEV true; else put GOLEM_DEV false; fi
  echo "set GOLEM_DEV=$(get GOLEM_DEV)"
fi
dev=$(get GOLEM_DEV)
if [[ $dev != true && $dev != false ]]; then
  echo "GOLEM_DEV must be true or false, not $dev" >&2
  exit 1
fi
# Local mode always builds golem from the checkout, its own changes and all.
build=$dev
[[ $mode == local ]] && build=true
if [[ $build == false && $branch != stable && $branch != edge ]]; then
  echo "this checkout is on ${branch:-no branch}: a box that isn't a golem dev's (GOLEM_DEV=false) follows stable or edge," >&2
  echo "which have images built for them. Switch with: git switch stable" >&2
  exit 1
fi

# golem's source on GitHub (owner/repo), from where this checkout came from: its images are at
# ghcr.io/<owner>, and reports sent to its maintainers become issues there. A fork is its own.
origin=$(checkout_git remote get-url origin 2>/dev/null) || origin=""
source=$(printf '%s\n' "$origin" | sed -nE 's#^(.*[@/])?github\.com[:/]([^/]+/[^/]+)$#\2#p')
source=${source%.git}
if [[ -n $source ]]; then
  mode_setting GOLEM_SOURCE "$source"
  owner=$(printf '%s' "${source%%/*}" | tr '[:upper:]' '[:lower:]')
  mode_setting GOLEM_IMAGES "ghcr.io/$owner"
elif [[ $build == false ]]; then
  echo "this checkout's origin isn't on GitHub ($origin), so there are no images for it: clone golem from GitHub" >&2
  exit 1
else
  default GOLEM_IMAGES local  # built here, so only a name
fi
# The images for this very commit; an upgrade runs this again after moving the checkout.
mode_setting GOLEM_IMAGE_TAG "$(checkout_git rev-parse HEAD)"

case $mode in
  local)
    mode_setting BASE_DOMAIN localhost
    mode_setting DEPLOYER_GIT_SOURCE local
    mode_setting DEPLOYER_REQUIRE_CHECKS false
    # No GitHub locally; the org only names images (ghcr.io/<org>/<slug>).
    default GITHUB_ORG local
    # Not 80: local dev stacks often hold it.
    default EDGE_PORT 8800
    mkdir -p var/git
    ;;
  server)
    # Local mode's placeholders; a server needs real ones.
    if [[ $(get BASE_DOMAIN) == localhost ]]; then
      put BASE_DOMAIN ""
      put EDGE_PORT ""
    fi
    [[ $(get GITHUB_ORG) != local ]] || put GITHUB_ORG ""
    mode_setting DEPLOYER_GIT_SOURCE github
    mode_setting DEPLOYER_REQUIRE_CHECKS true
    mkdir -p var/git
    ;;
esac

# --- Compose files ---------------------------------------------------------------------
# The front door: golem's Traefik on 80 and 443 with its own certificates, or plain HTTP
# on EDGE_PORT behind something else (compose.http.yml). And golem built here
# (compose.dev.yml), or the images GitHub Actions built.
files=compose.yml
edge=$(get EDGE_PORT)
if [[ -z $edge ]]; then
  echo "front door: golem takes ports 80 and 443 and gets its own certificates"
elif [[ $edge =~ ^([0-9]{1,3}(\.[0-9]{1,3}){3}:)?[0-9]{1,5}$ ]]; then
  files+=:compose.http.yml
  if [[ $mode == local ]]; then
    echo "front door: http://golem.localhost:${edge##*:}"
  else
    echo "front door: plain HTTP on $edge, for your reverse proxy to forward to (docs/behind-a-proxy.md)"
  fi
else
  echo "EDGE_PORT must be a port (8800) or IPv4 address:port (127.0.0.1:8800), not $edge" >&2
  exit 1
fi
if [[ $build == true ]]; then
  files+=:compose.dev.yml
  echo "golem: built on this box from the checkout ($branch)"
else
  echo "golem: $(get GOLEM_IMAGES)'s images for $branch, $(get GOLEM_IMAGE_TAG | cut -c1-7)"
fi
if [[ $files == compose.yml ]]; then
  drop COMPOSE_FILE
else
  mode_setting COMPOSE_FILE "$files"
fi

missing=()
for key in CLAUDE_CODE_OAUTH_TOKEN GOLEM_WEB_PASSWORD; do
  [[ -n $(get "$key") ]] || missing+=("$key")
done
if [[ $mode == server ]]; then
  # Not GOLEM_GITHUB_TOKEN or DEPLOYER_GITHUB_TOKEN: golem's GitHub App, connected from Settings, replaces them.
  for key in BASE_DOMAIN GITHUB_ORG DEPLOYER_REGISTRY_USER DEPLOYER_REGISTRY_TOKEN; do
    [[ -n $(get "$key") ]] || missing+=("$key")
  done
fi
if (( ${#missing[@]} )); then
  echo "still to fill in by hand in .env: ${missing[*]}" >&2
fi

docker compose config --quiet
echo "ok: .env is complete enough for 'docker compose up -d --build'"
