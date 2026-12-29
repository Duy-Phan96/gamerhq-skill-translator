#!/usr/bin/env bash
# Translation service next to the GamerHQ bot. Run as root on the server.
# AREA is "staging" or "production".
#
#   bash translator.sh AREA install COMMIT  build the image of this commit and start it
#   bash translator.sh AREA start | stop
#   bash translator.sh AREA status          state, memory and the last log lines (never message texts)
#   bash translator.sh AREA remove          delete container and images
#
# Staging runs in its own rootless Docker and starts only by hand. Production runs in the
# normal Docker and starts again after a reboot. The bots, their data, the firewall and
# SELinux are not changed. No port is published: only the bot of the same area reaches it.
set -euo pipefail

REPOSITORY=Duy-Phan96/gamerhq-skill-translator
NAME=gamerhq-translator
FREE_GB=12
CHECK='import json, urllib.request as r
q = r.Request("http://127.0.0.1:8080/v1/translate", json.dumps({"text": "Guten Morgen", "source": "de", "target": "en"}).encode())
print("Test: Guten Morgen =", json.load(r.urlopen(q, timeout=30))["text"])'

fail() { echo "TRANSLATOR_FAILED: $*" >&2; exit 1; }
[[ "$(id -u)" == 0 ]] || fail 'run as root'
AREA="${1:-}"
[[ $# -eq 0 ]] || shift
case "$AREA" in
    staging)
        ACCOUNT=gamerhq-staging-bridge
        STORAGE=/var/lib/gamerhq-staging-auto-deploy
        NETWORK=gamerhq-staging-private
        RESTART=no
        ACCOUNT_UID="$(id -u "$ACCOUNT" 2>/dev/null)" || fail "account $ACCOUNT missing"
        SOCKET="/run/user/$ACCOUNT_UID/docker.sock"
        [[ -S "$SOCKET" ]] || fail 'the Docker of Staging is not running'
        engine() {
            runuser -u "$ACCOUNT" -- env -i PATH=/usr/local/bin:/usr/bin:/bin HOME="$STORAGE" \
                XDG_RUNTIME_DIR="/run/user/$ACCOUNT_UID" DOCKER_HOST="unix://$SOCKET" docker "$@"
        } ;;
    production)
        STORAGE=/var/lib/docker
        NETWORK=app_default
        RESTART=unless-stopped
        engine() { docker "$@"; } ;;
    *) fail 'usage: translator.sh staging|production install COMMIT | start | stop | status | remove' ;;
esac

wait_healthy() {
    for _ in $(seq 60); do
        # Healthy only means that it answers; one real sentence proves that it translates.
        if [[ "$(engine inspect --format '{{.State.Health.Status}}' "$NAME")" == healthy ]]; then
            engine exec "$NAME" python -c "$CHECK" && return 0
            break
        fi
        sleep 2
    done
    engine logs --tail 20 "$NAME" >&2
    return 1
}

install_commit() {
    local commit="$1" work image="$NAME:${1:0:12}"
    engine network inspect "$NETWORK" >/dev/null 2>&1 || fail "network $NETWORK missing: start the bot first"
    local free
    free="$(df --output=avail -BG "$STORAGE" | tail -1 | tr -dc 0-9)"
    (( free >= FREE_GB )) || fail "only $free GB free, $FREE_GB GB needed"
    work="$(mktemp -d)"
    # shellcheck disable=SC2064
    trap "rm -rf '$work'" EXIT
    echo 'Downloading the source ...'
    curl --fail --silent --show-error --location --proto '=https' \
        "https://codeload.github.com/$REPOSITORY/tar.gz/$commit" | tar -xz -C "$work" --strip-components=1
    echo 'Building the image, about 2.5 GB of language models are downloaded ...'
    tar -C "$work/service" -c . | engine build --quiet --tag "$image" - >/dev/null
    engine rm --force "$NAME" >/dev/null 2>&1 || true
    engine run --detach --name "$NAME" --network "$NETWORK" --restart "$RESTART" --init --pull never \
        --memory 768m --memory-swap 768m --cpus 2 --pids-limit 128 \
        --read-only --tmpfs /tmp:rw,noexec,nosuid,size=128m,mode=1777 \
        --cap-drop ALL --security-opt no-new-privileges:true \
        --log-opt max-size=5m --log-opt max-file=2 "$image" >/dev/null
    wait_healthy || fail 'the service does not translate'
    echo "TRANSLATOR_READY $AREA $image"
}

case "${1:-} $#" in
    'install 2')
        [[ "$2" =~ ^[0-9a-f]{40}$ ]] || fail 'COMMIT must have 40 characters'
        install_commit "$2" ;;
    'start 1') engine start "$NAME" >/dev/null; wait_healthy || fail 'the service does not translate'; echo TRANSLATOR_READY ;;
    'stop 1') engine stop "$NAME" >/dev/null; echo TRANSLATOR_STOPPED ;;
    'status 1')
        engine ps --all --filter "name=^$NAME\$" --format '{{.Names}} {{.Image}} {{.Status}}'
        engine stats --no-stream --format '{{.Name}} {{.MemUsage}}' "$NAME"
        engine logs --tail 10 "$NAME" ;;
    'remove 1')
        engine rm --force "$NAME" >/dev/null 2>&1 || true
        engine image ls "$NAME" --quiet | sort -u | while read -r id; do engine image rm --force "$id" >/dev/null </dev/null; done
        echo TRANSLATOR_REMOVED ;;
    *) fail 'usage: translator.sh staging|production install COMMIT | start | stop | status | remove' ;;
esac
