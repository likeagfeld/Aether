#!/bin/sh
# dreampi.service comes back whatever is interrupted: play_modem.sh and dreampi_lab.sh under a REAL systemd, with a fake
# DreamPi and a fake modem (systemd_dreampi.py), in containers. Opt-in and slow (over an hour for a whole run).
#   helper/tests/systemd_dreampi.sh [buster|bookworm] [containers, 1-3, default 3] [case name regex]
# DANGER: a systemd with write access to binfmt_misc wipes it for the whole Docker VM (x86 images then fail): never --privileged.
set -eu
HELPER=$(cd "$(dirname "$0")/.." && pwd)
REL=${1:-buster} N=${2:-3} ONLY=${3:-}
case "$REL" in buster|bookworm) ;; *) echo "buster or bookworm, not '$REL'" >&2; exit 2 ;; esac
case "$N" in 1|2|3) ;; *) echo "1 to 3 containers, not '$N'" >&2; exit 2 ;; esac
IMG=sb-systemd-test-$REL-$$
OUT=$(mktemp -d)
# killed, never stopped: an orderly shutdown of systemd is one more thing that may touch the kernel's tables
gone() { for i in 1 2 3; do docker rm -f "$IMG-$i" >/dev/null 2>&1 || true; done; }
end() { rc=$?; trap - EXIT; gone; docker rmi -f "$IMG" >/dev/null 2>&1 || true; rm -rf "$OUT"; exit $rc; }
trap end EXIT
trap 'exit 1' INT TERM HUP

# The VM's binfmt list, each handler with its text; a list that cannot be read, or is empty, ends the test.
binfmt() {
    docker run --rm --network none --entrypoint sh -v /proc/sys/fs/binfmt_misc:/b:ro "$IMG" -c \
        'cd /b && [ -e status ] && for f in *; do [ "$f" = register ] || { echo "== $f"; cat "$f"; }; done' > "$1" &&
        [ "$(grep -c '^== ' "$1")" -ge 2 ]
}
same() {
    binfmt "$OUT/binfmt.now" && cmp -s "$OUT/binfmt.before" "$OUT/binfmt.now" && return 0
    gone
    echo "!!! ABORTED ($1): the Docker VM's binfmt list changed, or cannot be read any more" >&2
    diff "$OUT/binfmt.before" "$OUT/binfmt.now" >&2 || true
    exit 1
}

docker build -q -t "$IMG" - <<DOCKER >/dev/null
FROM debian:$REL-slim
ENV DEBIAN_FRONTEND=noninteractive container=docker
RUN for u in systemd-binfmt.service proc-sys-fs-binfmt_misc.automount proc-sys-fs-binfmt_misc.mount \
      systemd-sysctl.service systemd-modules-load.service kmod-static-nodes.service modprobe@.service \
      systemd-udevd.service systemd-udevd-control.socket systemd-udevd-kernel.socket systemd-udev-trigger.service \
      systemd-udev-settle.service systemd-hwdb-update.service sys-kernel-config.mount sys-kernel-debug.mount \
      sys-kernel-tracing.mount sys-fs-fuse-connections.mount dev-hugepages.mount dev-mqueue.mount \
      systemd-random-seed.service systemd-boot-random-seed.service systemd-timesyncd.service \
      systemd-remount-fs.service systemd-pstore.service systemd-oomd.service systemd-logind.service \
      getty.target console-getty.service; do \
      mkdir -p /etc/systemd/system && ln -sf /dev/null "/etc/systemd/system/\$u"; done; \
    if [ $REL = buster ]; then ( echo "deb http://archive.debian.org/debian buster main"; \
      echo "deb http://archive.debian.org/debian-security buster/updates main" ) > /etc/apt/sources.list; fi; \
    apt-get -o Acquire::Check-Valid-Until=false update && apt-get install -y --no-install-recommends \
      systemd systemd-sysv dbus iproute2 procps python3 util-linux bsdutils && \
    { apt-get install -y --no-install-recommends python2.7 python-minimal || ln -s python3 /usr/bin/python; }; \
    useradd -m pi; : > /etc/machine-id
CMD ["/sbin/init"]
DOCKER
binfmt "$OUT/binfmt.before" || { echo "the Docker VM's binfmt list cannot be read; nothing was started" >&2; exit 1; }

mkdir "$OUT/src"
cp -R "$HELPER/lab" "$HELPER/tests" "$HELPER"/*.py "$OUT/src/"     # a run is of one state of the files
# No capability beyond Docker's own set, and its read-only /proc/sys; systemd needs only its own cgroup writable.
boot() {
    docker run -d --security-opt writable-cgroups=true --cgroupns=private --tmpfs /run --tmpfs /run/lock \
        -v "$OUT/src:/src:ro" --name "$IMG-$1" "$IMG" >/dev/null
    docker exec "$IMG-$1" sh -c 'grep -q "^[^ ]* /proc/sys [^ ]* ro[, ]" /proc/mounts &&
        ! grep -q binfmt_misc /proc/mounts' || { echo "container $1 could write to the kernel's settings" >&2; exit 1; }
    ready "$1"
}
ready() {
    i=0
    until docker exec "$IMG-$1" systemctl is-active --quiet basic.target 2>/dev/null; do
        i=$((i + 1))
        [ $i -le 30 ] || { echo "systemd did not start in container $1" >&2; docker logs "$IMG-$1" >&2; exit 1; }
        sleep 1
    done
}
inside() { c=$1; shift; docker exec "$IMG-$c" python3 -B /src/tests/systemd_dreampi.py "$@"; }

rc=0
boot 1
same "systemd has started"
docker exec "$IMG-1" sh -c 'systemctl --version | head -n 1; python -V 2>&1; python3 -V'
inside 1 1 1 '^wrapper killed$' > "$OUT/first" 2>&1 && ! grep -q FAIL "$OUT/first" || { cat "$OUT/first"; exit 1; }
same "one case"
inside 1 live
docker kill "$IMG-1" >/dev/null          # the power goes with a setting live; nothing of the lab's is on the disk
docker start "$IMG-1" >/dev/null
ready 1
inside 1 rebooted || rc=1
same "a power cut and a new start"

for i in $(seq 2 "$N"); do boot "$i"; done
pids=""
for i in $(seq 1 "$N"); do
    inside "$i" "$i" "$N" "$ONLY" > "$OUT/$i" 2>&1 &
    pids="$pids $!"
done
while kill -0 $pids 2>/dev/null; do sleep 20; same "during the cases"; done
wait
for i in $(seq 1 "$N"); do
    grep -q '^DONE$' "$OUT/$i" || { echo "container $i did not finish:"; tail -n 30 "$OUT/$i"; rc=1; }
done
cat "$OUT"/[1-3] | grep -v '^DONE$' | sort
if cat "$OUT"/[1-3] | grep -q FAIL; then rc=1; fi
gone
same "all containers removed"
[ $rc = 0 ] && echo OK
exit $rc
