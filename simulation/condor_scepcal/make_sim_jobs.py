#!/usr/bin/env python3
"""Write a job list for sim_scepcal.sub (one line per Condor job).

One job per input file (all its events):
  python make_sim_jobs.py --input /path/to/bib_mp/*.edm4hep.root --tag bib_mp \\
      --seed-offset 1000000 -o jobs_bib_mp.txt
Split files into event ranges (e.g. files written with fluka_to_edm4hep.py --split); 'auto' counts the
events of each file with podio, so run it inside the container:
  python make_sim_jobs.py --input ../../converted_flukabib_mp.edm4hep.root --events-per-file auto \\
      --events-per-job 100 --tag bib_mp --seed-offset 1000000 -o jobs_bib_mp.txt

Line format: input output skip nevents seed [extra]. Outputs are <tag>_<input stem>[_<range>].edm4hep.root.
Seeds are seed_offset + job number, so give every job list its own --seed-offset block (e.g. multiples
of 1e6): ddsim seeds each event from (seed, event number, run number).
"""
import argparse
import os
import re

SEED_MAX = 2**31 - 1


def stem(path):
    name = os.path.basename(path.rstrip("/"))
    return re.sub(r"(\.edm4hep)?\.(root|slcio|hepmc3?|hepevt|stdhep)$", "", name)


def count_events(path):
    from podio.root_io import Reader

    return len(Reader(path).get("events"))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", nargs="+", required=True,
                    help="input files: paths relative to the submit directory, absolute paths, or URLs (osdf://...)")
    ap.add_argument("--tag", required=True, help="output name prefix")
    ap.add_argument("--seed-offset", type=int, required=True, help="first seed; use a distinct block per job list")
    ap.add_argument("--events-per-file", help="events in each input file (needed to split files), or 'auto' "
                    "to count them with podio (local files; run inside the container)")
    ap.add_argument("--events-per-job", type=int, help="split each file into jobs of this many events")
    ap.add_argument("--extra", default="", help="further ddsim arguments, appended to every line")
    ap.add_argument("-o", "--output", required=True)
    args = ap.parse_args()

    if bool(args.events_per_file) != bool(args.events_per_job):
        ap.error("--events-per-file and --events-per-job go together")
    if args.events_per_job is not None and args.events_per_job < 1:
        ap.error("--events-per-job must be >= 1")

    lines = []
    for inp in args.input:
        if args.events_per_job:
            n_file = count_events(inp) if args.events_per_file == "auto" else int(args.events_per_file)
            print(f"{inp}: {n_file} events")
            nchunks = -(-n_file // args.events_per_job)
            width = max(2, len(str(nchunks - 1)))
            for k in range(nchunks):
                skip = k * args.events_per_job
                n = min(args.events_per_job, n_file - skip)
                lines.append((inp, f"{args.tag}_{stem(inp)}_{k:0{width}d}.edm4hep.root", skip, n))
        else:
            lines.append((inp, f"{args.tag}_{stem(inp)}.edm4hep.root", 0, -1))

    outputs = [l[1] for l in lines]
    if len(set(outputs)) != len(outputs):
        ap.error("output names are not unique: input files share a basename")
    if args.seed_offset < 1 or args.seed_offset + len(lines) > SEED_MAX:
        ap.error(f"seeds must lie in [1, {SEED_MAX}]")

    with open(args.output, "w") as f:
        for i, (inp, out, skip, n) in enumerate(lines):
            f.write(f"{inp} {out} {skip} {n} {args.seed_offset + i} {args.extra}".rstrip() + "\n")
    print(f"{args.output}: {len(lines)} jobs from {len(args.input)} files, seeds {args.seed_offset}-"
          f"{args.seed_offset + len(lines) - 1}" + (f", extra: {args.extra}" if args.extra else ""))


if __name__ == "__main__":
    main()
