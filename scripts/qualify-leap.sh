#!/bin/bash
# Fetch the build dependencies before starting the RPM transaction. A slow
# metadata transfer must leave time for another source within the build limit.
set -eu

scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
for host in download.opensuse.org cdn.opensuse.org; do
    # Ignore the image's auto-refreshed services. A partial cache from one
    # endpoint must not supply metadata or packages to the next attempt.
    dir="$scratch/$host"
    mkdir "$dir"
    zypp=(zypper --non-interactive --reposd-dir "$dir" --servicesd-dir "$dir"
          --cache-dir "$dir/cache")
    "${zypp[@]}" addrepo --no-check --gpgcheck-strict \
        "https://$host/distribution/leap/16.0/repo/oss/x86_64" oss
    if timeout --kill-after=15s 360s "${zypp[@]}" install --download-only "$@"; then
        "${zypp[@]}" --no-refresh install "$@"
        exit 0
    fi
    echo "Leap dependency download failed on $host" >&2
done
exit 1
