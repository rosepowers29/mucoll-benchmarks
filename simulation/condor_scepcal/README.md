# ddsim through MAIA_v0_SCEPCal on Condor

Simulates generated events, such as BIB MCParticle files from `generation/bib/fluka_to_edm4hep.py`, with the
SCEPCal geometry from the k4geo fork (branch `maia-scepcal`) and `../steer_scepcal.py`. There is one job per
input file, or per range of events within a file.

| File | Purpose |
|---|---|
| `make_scepcal_tar.sh` | Packs the job payload `scepcal_tar.tar.gz`: the fork's libraries, the compact files and the steering files |
| `make_sim_jobs.py` | Writes the job list: `input output skip nevents seed [extra ddsim args]` |
| `sim_scepcal.sub` | Condor submit file; queues one job per line of the job list |
| `sim_scepcal_run.sh` | Job executable: unpacks the payload, sets `MUCOLL_GEO` and `LD_LIBRARY_PATH`, runs ddsim |

## Workflow (from this directory, on the submit machine)

```bash
# 1. payload: run inside the image the fork was built in (the same image the jobs use);
#    redo after every rebuild of the fork or change to the steering files
./make_scepcal_tar.sh /scratch/rosep8/k4geo

# 2. job lists: give each sample its own seed block
python3 make_sim_jobs.py --input /path/to/bib/mp/*.edm4hep.root --tag bib_mp --seed-offset 1000000 -o jobs_bib_mp.txt
python3 make_sim_jobs.py --input /path/to/bib/mm/*.edm4hep.root --tag bib_mm --seed-offset 2000000 -o jobs_bib_mm.txt

# 3. one test job first (check time, memory, output size), then all of them
head -1 jobs_bib_mp.txt > jobs_test.txt; mkdir -p out_test
condor_submit -a tag=test -a jobs=jobs_test.txt -a outdir=out_test sim_scepcal.sub
mkdir -p out_bib_mp out_bib_mm
condor_submit -a tag=bib_mp -a jobs=jobs_bib_mp.txt -a outdir=out_bib_mp sim_scepcal.sub
condor_submit -a tag=bib_mm -a jobs=jobs_bib_mm.txt -a outdir=out_bib_mm sim_scepcal.sub
```

If a whole file takes too long, split it into event ranges with `--events-per-file N --events-per-job K`.
`--events-per-file auto` counts each file's events with podio, so it needs the stack, e.g. inside the
container. Every job transfers the whole input file, so keep the number of jobs per file reasonable.
Splitting only makes sense for files holding many events, such as those written with
`fluka_to_edm4hep.py --split`.

## Notes

- **Cherenkov cost.** Every Cherenkov photon produced in PbWO is a Geant4 track. The SD action kills it on its
  first step, but at BIB occupancy this can still dominate the CPU time. Measure it on the test job:
  submit with `-a cerenkov=0` and compare the run times. With Cherenkov off, the `*Ccounts` collections are
  empty.
- **Output collections.** `SCEPCal_MainBarrel{Edep,Scounts,Ccounts}` and `SCEPCal_MainEndcap{...}`, alongside
  the unchanged collections of the other MAIA subdetectors.
- **Physics settings.** Apart from the SCEPCal additions, the settings are those of `../steer_baseline.py`.
  Pass any BIB-specific ddsim options with `make_sim_jobs.py --extra "..."`.
