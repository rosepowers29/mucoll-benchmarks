#!/bin/bash
# Build scepcal_tar.tar.gz, the self-contained payload for sim_scepcal.sub. Run it on the submit machine,
# inside the same container image the jobs use (the k4geo libraries must match the image's stack).
#
# usage: make_scepcal_tar.sh K4GEO_DIR [K4GEO_INSTALL]
#   K4GEO_DIR      the k4geo fork checkout (branch maia-scepcal), e.g. /scratch/rosep8/k4geo
#   K4GEO_INSTALL  its install prefix (default: K4GEO_DIR/install); its lib/ is shipped
#
# Contents (paths kept relative, so the compact includes ../MAIA_v0/ and ../../../../FCCee/... resolve):
#   scepcal_tar/simulation/{steer_baseline.py,steer_scepcal.py}      from this mucoll-benchmarks checkout
#   scepcal_tar/k4geo/lib/                                           the fork's built libraries + .components
#   scepcal_tar/k4geo/MuColl/MAIA/compact/{MAIA_v0,MAIA_v0_SCEPCal}/
#   scepcal_tar/k4geo/FCCee/IDEA/compact/IDEA_o2_v01/SCEPCal_properties_o1_v01.xml
#   scepcal_tar/VERSIONS                                             git commits of both repos
# Rebuild the tarball after every change to the fork (rebuild + install first) or to the steering files.
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
bench=$(cd "$here/../.." && pwd)
k4geo=${1:?usage: make_scepcal_tar.sh K4GEO_DIR [K4GEO_INSTALL]}
k4geo=$(cd "$k4geo" && pwd)
install=${2:-$k4geo/install}

compact=MuColl/MAIA/compact
props=FCCee/IDEA/compact/IDEA_o2_v01/SCEPCal_properties_o1_v01.xml
for p in "$k4geo/$compact/MAIA_v0_SCEPCal/MAIA_v0_SCEPCal.xml" "$k4geo/$compact/MAIA_v0" "$k4geo/$props" \
         "$install/lib" "$bench/simulation/steer_baseline.py" "$bench/simulation/steer_scepcal.py"; do
    [[ -e "$p" ]] || { echo "missing: $p (is the k4geo checkout on branch maia-scepcal and installed?)"; exit 1; }
done
ls "$install"/lib/*.components >/dev/null 2>&1 || { echo "no .components file in $install/lib"; exit 1; }

stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
t=$stage/scepcal_tar
mkdir -p "$t/simulation" "$t/k4geo/$compact" "$t/k4geo/$(dirname "$props")"
cp "$bench/simulation/steer_baseline.py" "$bench/simulation/steer_scepcal.py" "$t/simulation/"
cp -r "$k4geo/$compact/MAIA_v0" "$k4geo/$compact/MAIA_v0_SCEPCal" "$t/k4geo/$compact/"
cp "$k4geo/$props" "$t/k4geo/$props"
cp -a "$install/lib" "$t/k4geo/lib"

{
    echo "built $(date -u +%Y-%m-%dT%H:%MZ) on $(hostname)"
    echo "k4geo           $(git -C "$k4geo" rev-parse --abbrev-ref HEAD) $(git -C "$k4geo" rev-parse --short HEAD)$(git -C "$k4geo" diff --quiet HEAD -- . || echo ' (+ uncommitted changes)')"
    echo "mucoll-benchmarks $(git -C "$bench" rev-parse --abbrev-ref HEAD) $(git -C "$bench" rev-parse --short HEAD)$(git -C "$bench" diff --quiet HEAD -- simulation || echo ' (+ uncommitted changes)')"
} > "$t/VERSIONS"
cat "$t/VERSIONS"

tar czf "$here/scepcal_tar.tar.gz" -C "$stage" scepcal_tar
echo "wrote $here/scepcal_tar.tar.gz ($(du -h "$here/scepcal_tar.tar.gz" | cut -f1))"
