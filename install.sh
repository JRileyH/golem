#!/usr/bin/env bash
# Install golem on a fresh Linux box, as root:
#
#   curl -fsSL https://raw.githubusercontent.com/JRileyH/golem/stable/install.sh | sudo bash
#
# On Ubuntu or Debian it installs git and Docker if they're missing. Anywhere else, install
# git, curl, openssl and Docker with its compose plugin first, and start Docker; it checks.
# Then it clones golem (the stable channel), asks for
# what only you can give it, checks it with GitHub, starts golem and waits until
# it's healthy. Safe to run again: it keeps what's in .env and asks only for what's missing.
#
# Have these ready first (docs/runbook.md, "0. Before you start"):
#   - a domain whose wildcard record (*.<domain>) points at this box, and ports 80 and 443 open
#   - a GitHub org for the projects, and one classic token for its images (GitHub itself you
#     connect afterwards, from golem's Settings: it makes an App of its own on the org)
#   - a Claude Code token: `claude setup-token` on any machine you're signed in on
#
# To answer nothing, give the values in the environment instead, after sudo:
#   curl ... | sudo BASE_DOMAIN=example.com GITHUB_ORG=my-org CLAUDE_CODE_OAUTH_TOKEN=... bash
# Also: GOLEM_CHANNEL (stable or edge), GOLEM_DIR (where to clone), EDGE_PORT (behind your own
# proxy: docs/behind-a-proxy.md), GOLEM_SOURCE (owner/repo, for a fork), GOLEM_SKIP_CHECKS=1.
set -euo pipefail

source_repo=${GOLEM_SOURCE:-JRileyH/golem}
channel=${GOLEM_CHANNEL:-stable}

say() { printf '\033[1m==> %s\033[0m\n' "$*"; }
warn() { printf '\033[33mwarning: %s\033[0m\n' "$*" >&2; }
die() { printf '\033[31merror: %s\033[0m\n' "$*" >&2; exit 1; }

# --- Where ---------------------------------------------------------------------------------

[[ $(id -u) == 0 ]] || die "run it as root: curl -fsSL <this script's address> | sudo bash"
[[ $channel == stable || $channel == edge ]] || die "GOLEM_CHANNEL is stable or edge, not $channel"
[[ -r /etc/os-release ]] && . /etc/os-release
apt=false
case " ${ID:-} ${ID_LIKE:-} " in
  *" ubuntu "* | *" debian "*) apt=true ;;
esac
if ! $apt; then
  missing=()
  for tool in git curl openssl getent runuser usermod; do
    command -v "$tool" > /dev/null || missing+=("$tool")
  done
  docker compose version > /dev/null 2>&1 || missing+=("docker with its compose plugin")
  ((${#missing[@]} == 0)) \
    || die "on ${PRETTY_NAME:-this system}, install these first, then run this again: ${missing[*]}"
fi

# Who owns the checkout: whoever ran sudo, so they can work in it later; root otherwise.
owner=${SUDO_USER:-root}
group=$(id -gn "$owner")
home=$(getent passwd "$owner" | cut -d: -f6)
dir=${GOLEM_DIR:-$home/golem}

# A command as the checkout's owner, with their groups (docker's included, once they're in it).
as_owner() {
  if [[ $owner == root ]]; then "$@"; else runuser -u "$owner" -- "$@"; fi
}

# Asking needs a terminal; with `curl | bash` stdin is the script, so ask on /dev/tty.
tty=false
if { true < /dev/tty; } 2> /dev/null; then tty=true; fi

# --- git and Docker --------------------------------------------------------------------------

if $apt; then
  say "Packages: git, curl, openssl"
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -qq
  apt-get install -y -qq git curl ca-certificates openssl > /dev/null

  if ! docker compose version > /dev/null 2>&1; then
    say "Docker: installing it from get.docker.com (Docker Engine, compose and buildx)"
    curl -fsSL https://get.docker.com | sh
  fi
  systemctl enable --now docker > /dev/null 2>&1 || true
fi
docker compose version > /dev/null 2>&1 || die "Docker's compose plugin isn't working: see 'docker compose version'"
docker info > /dev/null 2>&1 || die "Docker isn't running: start its service (see 'docker info'), then run this again"
if [[ $owner != root ]] && ! id -nG "$owner" | tr ' ' '\n' | grep -qx docker; then
  usermod -aG docker "$owner"
  say "Added $owner to the docker group (it takes effect at their next login)"
fi

# --- golem -----------------------------------------------------------------------------------

if [[ -d $dir/.git ]]; then
  say "golem: already cloned at $dir ($(git -c safe.directory="$dir" -C "$dir" rev-parse --abbrev-ref HEAD))"
else
  say "golem: cloning $source_repo ($channel) into $dir"
  # Made here and handed over, so the owner can clone into it wherever it is (/opt/golem, say).
  mkdir -p "$dir"
  chown "$owner:$group" "$dir"
  as_owner git clone --quiet --branch "$channel" "https://github.com/$source_repo.git" "$dir" \
    || die "couldn't clone $channel from github.com/$source_repo into $dir (is $dir empty? does the repo have a $channel branch yet?)"
fi
cd "$dir"
env_file=.env
if [[ ! -f $env_file ]]; then
  as_owner cp .env.example "$env_file"
fi
chmod 600 "$env_file"

get() {
  awk -v k="$1" 'index($0, k "=") == 1 { v = substr($0, length(k) + 2) } END { print v }' "$env_file"
}
# ENVIRON, not -v: awk would read backslashes in a value as escapes.
put() {
  V="$2" awk -v k="$1" '
    index($0, k "=") == 1 { if (!done) print k "=" ENVIRON["V"]; done = 1; next }
    { print }
    END { if (!done) print k "=" ENVIRON["V"] }' "$env_file" > "$env_file.tmp"
  cat "$env_file.tmp" > "$env_file"
  rm -f "$env_file.tmp"
}

# KEY from the environment, else .env, else asked for ($2: what it is; $3: secret, to hide it).
ask() {
  local key=$1 what=$2 secret=${3:-} value=${!1:-}
  [[ -n $value ]] || value=$(get "$key")
  while [[ -z $value ]]; do
    $tty || die "$key isn't set: give it in the environment (see the top of this script)"
    if [[ -n $secret ]]; then
      read -r -s -p "$what: " value < /dev/tty
      echo > /dev/tty
    else
      read -r -p "$what: " value < /dev/tty
    fi
  done
  put "$key" "$value"
}

say "Settings (kept in $dir/.env; docs/runbook.md says what each is)"
ask BASE_DOMAIN "Your domain, whose *.<domain> points at this box (example.com)"
ask GITHUB_ORG "The GitHub org for golem's projects"
ask CLAUDE_CODE_OAUTH_TOKEN "Claude Code token (from 'claude setup-token')" secret
# Not asked for: golem's GitHub App, connected from Settings once it's up, does what these two
# tokens did. A box that has them (the environment, or .env from before) keeps using them until then.
for key in GOLEM_GITHUB_TOKEN DEPLOYER_GITHUB_TOKEN; do
  [[ -z ${!key:-} ]] || put "$key" "${!key}"
done
ask DEPLOYER_REGISTRY_USER "Your GitHub username (who owns the classic token)"
ask DEPLOYER_REGISTRY_TOKEN "Registry token (classic, only read:packages)" secret
[[ -z ${EDGE_PORT:-} ]] || put EDGE_PORT "$EDGE_PORT"

made_password=""
if [[ -z ${GOLEM_WEB_PASSWORD:-} && -z $(get GOLEM_WEB_PASSWORD) ]]; then
  made_password=$(openssl rand -base64 32 | tr -dc 'A-Za-z0-9' | head -c 24)
  put GOLEM_WEB_PASSWORD "$made_password"
elif [[ -n ${GOLEM_WEB_PASSWORD:-} ]]; then
  put GOLEM_WEB_PASSWORD "$GOLEM_WEB_PASSWORD"
fi
unsafe='[[:space:]$#"'\''\\]'  # what .env would misread in a value: Compose interpolates $, # starts a comment
if [[ $(get GOLEM_WEB_PASSWORD) =~ $unsafe ]]; then
  die "GOLEM_WEB_PASSWORD can't hold spaces or \$ # ' \" \\ (.env would misread it): pick another"
fi

# --- Checking the tokens with GitHub ---------------------------------------------------------

github() {  # an API call's HTTP status, with a token
  curl -s -o /dev/null -w '%{http_code}' -H "Authorization: Bearer $1" -H "Accept: application/vnd.github+json" "https://api.github.com$2"
}

if [[ ${GOLEM_SKIP_CHECKS:-} != 1 ]]; then
  say "Checking the org and the token with GitHub"
  org=$(get GITHUB_ORG)
  case $(curl -s -o /dev/null -w '%{http_code}' -H "Accept: application/vnd.github+json" "https://api.github.com/orgs/$org") in
    200) ;;
    404) die "GitHub has no org called $org (GITHUB_ORG): golem's projects live in an org, not a personal account" ;;
    *) warn "couldn't check $org with GitHub; carrying on" ;;
  esac
  for key in GOLEM_GITHUB_TOKEN DEPLOYER_GITHUB_TOKEN; do  # the old way, if the box has them
    [[ -n $(get "$key") ]] || continue
    case $(github "$(get "$key")" "/users/$org") in
      200) ;;
      401) die "$key isn't a working token (GitHub said 401): take it out of .env (golem's GitHub App replaces it) or fix it, and run this again" ;;
      *) warn "couldn't check $key with GitHub; carrying on" ;;
    esac
  done
  # A classic token says its scopes; ghcr.io takes only classic ones.
  scopes=$(curl -s -D - -o /dev/null -H "Authorization: token $(get DEPLOYER_REGISTRY_TOKEN)" https://api.github.com/user \
    | awk -F': ' 'tolower($1) == "x-oauth-scopes" { print $2 }' | tr -d '\r')
  [[ $scopes == *packages* ]] \
    || die "DEPLOYER_REGISTRY_TOKEN should be a classic token with read:packages (its scopes: ${scopes:-none, or not a classic token})"
  [[ $(getent hosts "golem.$(get BASE_DOMAIN)") ]] \
    || warn "golem.$(get BASE_DOMAIN) doesn't resolve yet: golem gets its certificates once *.$(get BASE_DOMAIN) points here"
fi

if [[ -z $(get EDGE_PORT) ]] && command -v ss > /dev/null && ss -Hltn '( sport = :80 or sport = :443 )' | grep -q .; then
  warn "something on this box already listens on port 80 or 443: golem's Traefik needs them (or set EDGE_PORT: docs/behind-a-proxy.md)"
fi

# --- Up --------------------------------------------------------------------------------------

chown "$owner:$group" "$env_file"
say "bin/bootstrap.sh server"
as_owner bin/bootstrap.sh server

say "Starting golem: pulling its images and bringing it up (a few minutes the first time)"
as_owner docker compose up -d

say "Waiting for golem and the deployer to be healthy"
healthy=false
for _ in $(seq 60); do
  ps=$(as_owner docker compose ps --format '{{.Service}} {{.Health}}' golem deployer 2> /dev/null || true)
  if [[ $(grep -c ' healthy$' <<< "$ps") == 2 ]]; then healthy=true; break; fi
  sleep 5
done
$healthy || die "golem didn't come up healthy within 5 minutes: cd $dir && docker compose logs golem deployer"

if [[ ${GOLEM_SKIP_CHECKS:-} != 1 ]]; then
  say "Checking Claude Code runs on your token (one short request)"
  if as_owner docker compose exec -T golem claude -p "Reply with exactly: golem ok" --max-turns 1 2>&1 | grep -q "golem ok"; then
    echo "golem ok"
  else
    warn "Claude Code didn't answer: check CLAUDE_CODE_OAUTH_TOKEN in .env, then 'just claude-check' in $dir"
  fi
fi

domain=$(get BASE_DOMAIN)
url="https://golem.$domain"
[[ -z $(get EDGE_PORT) ]] || url="https://golem.$domain (through your proxy, to $(get EDGE_PORT))"
echo
say "golem is up: $url"
if [[ -n $made_password ]]; then
  echo "Its web password (in $dir/.env as GOLEM_WEB_PASSWORD; shown only this once):"
  echo
  echo "    $made_password"
  echo
fi
cat << EOF
Next: open it, and under Settings sign in, then Connect GitHub: golem makes a GitHub App of
its own on $(get GITHUB_ORG) (Create there, then Install for all repositories). Nothing can be
built until it's connected. On your phone, add golem to the Home Screen and turn on notifications.
It follows the $channel channel: Settings → golem upgrades it, by hand or automatically. The
first certificate can take a minute after DNS reaches this box.
Everything else, from adopting projects to starting over: $dir/docs/runbook.md
EOF
