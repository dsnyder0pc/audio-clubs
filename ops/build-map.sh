#!/usr/bin/env bash
# Build the Arizona drive-time map with OSRM's official container, on a machine with a few GB of
# memory (the server has too little), then copy it to the server (DESIGN.md D13).
#   MAP_DEST=host:/path/to/azavclub-map ops/build-map.sh
# Needs podman (or docker: PODMAN=docker). Rebuild every few months to pick up new roads; the
# server's osrm.service must use the same image as the build.
set -euo pipefail
: "${MAP_DEST:?Set MAP_DEST, for example myhost:/srv/azavclub-map}"
PODMAN=${PODMAN:-podman}
IMAGE=${OSRM_IMAGE:-ghcr.io/project-osrm/osrm-backend@sha256:6081dfad011a4fa3be237374cc3db30af95199177983a8bb30c0e9da554f1a9e}  # v26.4.0, amd64
WORK=${WORK:-$HOME/.cache/azavclub-map}
PROFILE="$(cd "$(dirname "$0")" && pwd)/osrm-car.lua"  # OSRM's car profile with Arizona freeway speeds
mkdir -p "$WORK" && cd "$WORK"

echo "Downloading the Arizona map from Geofabrik (about 300 MB)..."
curl -fL -z arizona-latest.osm.pbf -o arizona-latest.osm.pbf https://download.geofabrik.de/north-america/us/arizona-latest.osm.pbf
curl -fsL -o arizona-latest.osm.pbf.md5 https://download.geofabrik.de/north-america/us/arizona-latest.osm.pbf.md5
md5sum -c arizona-latest.osm.pbf.md5

rm -rf build && mkdir build && ln arizona-latest.osm.pbf build/arizona.osm.pbf 2>/dev/null || cp arizona-latest.osm.pbf build/arizona.osm.pbf
run() { "$PODMAN" run --rm -v "$WORK/build:/data" -v "$PROFILE:/opt/azavclub-car.lua:ro,Z" "$IMAGE" "$@"; }
run osrm-extract -p /opt/azavclub-car.lua /data/arizona.osm.pbf
run osrm-partition /data/arizona.osrm
run osrm-customize /data/arizona.osrm
rm build/arizona.osm.pbf
date -u +%Y-%m-%dT%H:%MZ > build/BUILT

echo "Copying $(du -sh build | cut -f1) to $MAP_DEST ..."
rsync -a --delete --info=progress2 build/ "$MAP_DEST/"
echo "Done. On the server: sudo systemctl restart azavclub-osrm"
