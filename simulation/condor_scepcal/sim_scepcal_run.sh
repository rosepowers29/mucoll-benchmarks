#!/bin/bash
# ddsim of a (generated) input file, or a range of its events, through MAIA_v0_SCEPCal.
#
# usage: sim_scepcal_run.sh INPUT OUTPUT SKIP NEVENTS SEED [extra ddsim args ...]
#   INPUT    generator file (e.g. fluka_to_edm4hep.py output), transferred into the job directory by
#            Condor (only its basename is used)
#   OUTPUT   output file name, written to the job directory
#   SKIP     events of INPUT to skip (--skipNEvents)
#   NEVENTS  events to simulate (--numberOfEvents; -1 = all remaining; 0 is rejected by ddsim)
#   SEED     Geant4 seed (--random.seed); steer_baseline.py sets enableEventSeed, so each event's seed
#            comes from (seed, event, run): reproducible
# environment: SCEPCAL_CERENKOV=0 disables the Cherenkov/optical physics (see steer_scepcal.py)
# Needs scepcal_tar.tar.gz (make_scepcal_tar.sh) next to it.

echo "$HOSTNAME"
# timings differ a lot between worker nodes; record which CPU this ran on
echo "CPU: $(grep -m1 'model name' /proc/cpuinfo | cut -d: -f2-), $(nproc) cores visible"
echo "<<<Singularity ENVIRONMENT:" $SINGULARITY_NAME
input="$PWD/$(basename "$1")"; output=$2; skip=$3; nevents=$4; seed=$5
shift 5
int='^[0-9]+$'
# NEVENTS: -1 or >= 1 (ddsim's batch mode treats --numberOfEvents 0 as "not set" and aborts)
if [[ ! -f "$input" || -z "$output" || ! "$skip" =~ $int || ! "$nevents" =~ ^(-1|[1-9][0-9]*)$ || ! "$seed" =~ $int ]]; then
    echo "usage: sim_scepcal_run.sh INPUT OUTPUT SKIP NEVENTS(-1 or >=1) SEED [extra]; got '$input' '$output' '$skip' '$nevents' '$seed'"
    exit 1
fi

top=$PWD
echo "<<<unpacking scepcal_tar.tar.gz"
tar xzf scepcal_tar.tar.gz || exit 1
cat scepcal_tar/VERSIONS

source /opt/setup_mucoll.sh
# The stack setup sets MUCOLL_GEO and LD_LIBRARY_PATH itself, so override them afterwards. The fork's libraries
# go first: the stack's own k4geo also provides SCEPCal_MainLayer, without the barrel/endcap split.
export LD_LIBRARY_PATH="$top/scepcal_tar/k4geo/lib:$LD_LIBRARY_PATH"
export MUCOLL_GEO="$top/scepcal_tar/k4geo/MuColl/MAIA/compact/MAIA_v0_SCEPCal/MAIA_v0_SCEPCal.xml"
echo "MUCOLL_GEO=$MUCOLL_GEO"
echo "SCEPCAL_CERENKOV=${SCEPCAL_CERENKOV:-1}"

echo "<<<$(basename "$input"): skip ${skip}, events ${nevents}, seed ${seed}, extra args: $@"
start=$(date +%s)
ddsim --steeringFile "$top/scepcal_tar/simulation/steer_scepcal.py" --compactFile "$MUCOLL_GEO" \
      --inputFiles "$input" --outputFile "$top/$output" \
      --skipNEvents "$skip" --numberOfEvents "$nevents" \
      --random.seed "$seed" "$@" || exit 1
echo "<<<ddsim took $(( $(date +%s) - start )) s"

# only OUTPUT is transferred back; drop the rest so the scratch space is freed early
rm -rf "$top/scepcal_tar" "$top/scepcal_tar.tar.gz" "$input"
ls -lh "$top/$output" || exit 1
echo "Done."
