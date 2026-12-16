set dotenv-load

default:
    @just --list

# Run both test suites
test:
    cd deployer && uv run pytest -q
    cd golem && uv run pytest -q

# Every word the web app shows, page by page, in copy.md: rendered from demo data on a throwaway golem (needs nothing running)
copy:
    cd golem && uv run python -m golem.copytext ../copy.md

# golem on this laptop to click around: demo projects, faked workers, no Docker; restarts on changes (--fresh starts over, --port N)
dev *args:
    cd golem && uv run python -m golem.dev {{args}}

# Write what each built-in agent block is told to golem/tests/golden/composed, then review the diff
compose-builtins:
    cd golem && uv run python -m golem.compose

# First-time setup: fills in .env for this box (local or server)
bootstrap mode:
    bin/bootstrap.sh {{mode}}

# Prove Claude Code runs headless in the golem image on the subscription token
claude-check:
    docker compose run --rm --no-deps golem claude -p "Reply with exactly: golem ok" --output-format json --max-turns 1 \
        | jq '{result, is_error, model: (.modelUsage | keys), cost_usd: .total_cost_usd}'

# Ask the deployer to deploy a commit (the secret is expanded inside the golem container)
deploy slug sha:
    docker compose exec -T golem sh -c 'curl -sS -X POST http://deployer:8000/deploy \
        -H "X-Deployer-Secret: $DEPLOYER_SECRET" -H "Content-Type: application/json" \
        -d "{\"slug\": \"{{slug}}\", \"sha\": \"{{sha}}\"}"' | jq .

# Deployer status for a project
status slug:
    docker compose exec -T golem sh -c 'curl -sS "http://deployer:8000/status?slug={{slug}}" \
        -H "X-Deployer-Secret: $DEPLOYER_SECRET"' | jq .

# Stop a project (keeps its volumes)
stop slug:
    docker compose exec -T golem sh -c 'curl -sS -X POST http://deployer:8000/stop \
        -H "X-Deployer-Secret: $DEPLOYER_SECRET" -H "Content-Type: application/json" \
        -d "{\"slug\": \"{{slug}}\"}"' | jq .

# Local mode: push examples/hello to the bare repo, build its image, deploy it
hello-local:
    #!/usr/bin/env bash
    set -euo pipefail
    repo=var/git/hello.git
    [[ -d $repo ]] || git init -q --bare --initial-branch=main "$repo"
    work=$(mktemp -d)
    trap 'rm -rf "$work"' EXIT
    git clone -q "$repo" "$work" 2>/dev/null
    cp -R examples/hello/. "$work"/
    git -C "$work" add -A
    git -C "$work" -c user.name=golem -c user.email=golem@localhost commit -qm "Update hello" || true
    git -C "$work" push -q origin HEAD:main
    sha=$(git -C "$work" rev-parse HEAD)
    # What CI and the deployer do between them on a server: the commit's image, in Docker under its name.
    docker build -q -t "golem.local/hello:$sha" examples/hello >/dev/null
    just deploy hello "$sha"

# Two projects side by side in one CSV for a model to compare, in compare/
compare a b:
    #!/usr/bin/env bash
    set -euo pipefail
    mkdir -p compare
    out="compare/{{a}}-vs-{{b}}.csv"
    trap 'rm -f "$out.part"' EXIT
    docker compose run --rm --no-deps -T golem python -m golem.compare "{{a}}" "{{b}}" > "$out.part"
    mv "$out.part" "$out"
    docker compose run --rm --no-deps -T golem python -m golem.compare --columns > compare/columns.txt
    echo "Wrote $out, and compare/columns.txt saying what each column means: give the model both."

# How much of a project's runs went on its memory (lessons, decisions, docs/memory/, golem memory) and golem's lessons, and what a run does in all (turns, tool calls, tokens); --before/--after a UTC time to compare (changes nothing)
memory-baseline slug *args:
    docker compose run --rm --no-deps -T golem python -m golem.memorybaseline "{{slug}}" {{args}}

# Read finished runs' logs again for their glances, once golem reads them differently (F54: test runs told apart; U48: runs of everything CI runs), and say what changed; --dry-run only says (changes nothing else)
reglance *args:
    docker compose exec -T golem python -m golem.reglance {{args}}

# Delete every project and start from zero (says what will go, asks first)
nuke:
    bin/nuke.sh

# Delete every report about golem, its fixes to itself and its triage, to start afresh after big changes to golem (says what will go, asks first)
reset-reports: (_reset "resetreports")

# Start Insights' time and usage over from now, once changes to golem have made them out of date (deletes nothing; says what, asks first)
reset-insights: (_reset "resetinsights")

# Start trials over from now: Trials tabs and Insights list only newer ones, once mode changes made old picks out of date (deletes nothing; says what, asks first)
reset-trials: (_reset "resettrials")

# One of golem's resets (golem/golem/reset*.py): says what it would do, then does it if you type reset
_reset module:
    #!/usr/bin/env bash
    set -euo pipefail
    # In the running golem, so it's the code that's live: the image holds golem's code, so a pulled checkout isn't enough.
    if ! docker compose exec -T golem python -c "import golem.{{module}}" 2>/dev/null; then
        echo "The running golem doesn't have this command yet (or isn't running): upgrade it first, from Settings or with just up, then run this again." >&2
        exit 1
    fi
    reset() { docker compose exec -T golem python -m golem.{{module}} "$@"; }
    status=0
    reset || status=$?
    if (( status == 3 )); then exit 0; elif (( status != 0 )); then exit "$status"; fi
    echo
    answer=
    read -r -p "Type reset to go ahead: " answer || true
    if [[ $answer != reset ]]; then echo "Nothing changed."; exit 1; fi
    reset --yes

# Build and start the stack
up:
    docker compose up -d --build

# Stop the stack, keeping volumes
down:
    docker compose down

# Show service state
ps:
    docker compose ps

# Follow a service's logs
logs svc:
    docker compose logs -f {{svc}}

# Print what Settings held before modes (each kind of step's model, changed stage texts) as mode files to save in modes/
modes-export:
    docker compose run --rm --no-deps -T golem python -m golem.modes export /var/lib/golem/golem.db

# Upgrade by hand: the checkout's channel from GitHub, .env pointed at its images, then the stack on them
update:
    git pull --ff-only
    bin/bootstrap.sh
    docker compose up -d --build

# Promote to stable what's been tried on edge: edge's latest, or a commit edge has had (.github/workflows/promote.yml)
promote sha="":
    gh workflow run promote.yml -f sha={{sha}}
