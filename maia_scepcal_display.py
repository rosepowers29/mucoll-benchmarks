#!/usr/bin/env python3
"""Event display for MAIA_v0_SCEPCal ddsim output (EDM4hep).

Writes one self-contained HTML page (the browser loads plotly.js from a CDN). For each event it shows:
  - a 3D view plus r-z and x-y projections
  - SCEPCal crystals hit, coloured by scintillation counts (S). Cherenkov (C) and Edep hits can be
    switched on in the legend.
  - HCal, yoke and tracker hits
  - MC particles as straight vertex -> endpoint lines. Charged tracks really curve in the 5 T field;
    their tracker hits show the true path.
  - outlines of the solenoid, the SCEPCal envelopes (computed with the same formulas as
    SCEPCal_MainLayer.cpp) and the HCal

Only the podio/edm4hep Python bindings are needed on the machine that reads the file.

Usage:
  python3 maia_scepcal_display.py sim.edm4hep.root -o display.html [--events 0 1 2] [--mc-ecut 0.1]
"""
import argparse
import json
import math
import sys

# ---------------------------------------------------------------------------------------------
# Geometry used for the outlines (mm). Keep in sync with k4geo MuColl/MAIA/compact/MAIA_v0_SCEPCal.
# ---------------------------------------------------------------------------------------------
SCEPCAL = dict(barrel_half_z=2311.0, barrel_inner_r=1875.0, len_f=50.0, len_r=180.0, rear_gap=10.0,
               proj_offset_r=100.0, theta_width=10.0, beampipe_opening=450.0,
               envelope_max_z=2575.5)
SOLENOID = dict(rmin=1500.0, rmax=1856.7, half_z=2292.0)
TRACKER = dict(rmax=1500.0, half_z=2306.0)
HCAL_BARREL = dict(rmin=2126.0, rmax=4113.5, half_z=2574.5, nsides=12)  # rmin is the inner apothem
HCAL_ENDCAP = dict(rmin=310.0, rmax=4113.5, zmin=2575.8, zmax=4600.0)

# SCEPCal readout: system:5,phi:7,theta:11,gamma:4,epsilon:4,depth:1,cherenkov:1
SCEPCAL_FIELDS = [("system", 5), ("phi", 7), ("theta", 11), ("gamma", 4), ("epsilon", 4), ("depth", 1),
                  ("cherenkov", 1)]


def decode_scepcal(cell_id):
    out, off = {}, 0
    for name, width in SCEPCAL_FIELDS:
        out[name] = (cell_id >> off) & ((1 << width) - 1)
        off += width
    return out


def scepcal_envelopes(p):
    """(z, r) polygons of the barrel and +z endcap envelopes, ported from SCEPCal_MainLayer.cpp."""
    hz, rin, off, w = p["barrel_half_z"], p["barrel_inner_r"], p["proj_offset_r"], p["theta_width"]
    length, gap = p["len_f"] + p["len_r"], p["rear_gap"]
    n_b, n_e = 2 * math.floor(hz / w), math.floor(rin / w)
    th_b, th_e = math.atan(hz / (rin + off)), math.atan((rin + off) / hz)
    d_b, d_e = 2 * th_b / n_b, th_e / n_e
    start = sum(1 for i in range(n_e) if hz * math.tan(d_e / 2 + i * d_e) < p["beampipe_opening"] + off)
    # barrel
    te, tb = th_b - d_b / 2, d_b / 2
    z1 = (rin + off) / math.cos(te) / math.cos(d_b / 2) * math.cos(te + d_b / 2) - off
    z2 = ((rin + off) / math.cos(tb) + length) / math.cos(d_b / 2) * math.cos(tb - d_b / 2) - off + gap
    y0, y2 = (z1 + off) * math.tan(te + d_b / 2), (z2 + off) * math.tan(te + d_b / 2)
    zc, rc = y2, z2
    if p.get("envelope_max_z") and p["envelope_max_z"] < y2:
        zc = p["envelope_max_z"]
        rc = z1 + (z2 - z1) * (zc - y0) / (y2 - y0)
    barrel = [(-zc, rc), (-y0, z1), (y0, z1), (zc, rc), (zc, z2), (-zc, z2), (-zc, rc)]
    # endcap (+z)
    tee, teb = th_e - d_e / 2, d_e / 2 + start * d_e
    ez1 = hz / math.cos(tee) / math.cos(d_e / 2) * math.cos(tee + d_e / 2)
    ez2 = (hz / math.cos(teb) + length) / math.cos(d_e / 2) * math.cos(teb - d_e / 2) + gap
    rmin0, rmin2 = ez1 * math.tan(teb - d_e / 2) - off, ez2 * math.tan(teb - d_e / 2) - off
    rmax0, rmax2 = ez1 * math.tan(tee + d_e / 2) - off, ez2 * math.tan(tee + d_e / 2) - off
    endcap = [(ez1, rmin0), (ez1, rmax0), (ez2, rmax2), (ez2, rmin2), (ez1, rmin0)]
    return barrel, endcap, (z1, z2)


# ---------------------------------------------------------------------------------------------
# Outlines
# ---------------------------------------------------------------------------------------------
OUTLINE_STYLE = {"Tracker": "#b0b0b0", "Solenoid": "#2a9d8f", "SCEPCal": "#1d4ed8", "HCal": "#e76f51"}


def rect(z0, z1, r0, r1):
    return [(z0, r0), (z1, r0), (z1, r1), (z0, r1), (z0, r0)]


def rz_outlines():
    barrel, endcap, _ = scepcal_envelopes(SCEPCAL)
    shapes = {
        "Tracker": [rect(-TRACKER["half_z"], TRACKER["half_z"], 0, TRACKER["rmax"])],
        "Solenoid": [rect(-SOLENOID["half_z"], SOLENOID["half_z"], SOLENOID["rmin"], SOLENOID["rmax"])],
        "SCEPCal": [barrel, endcap, [(-z, r) for z, r in endcap]],
        "HCal": [rect(-HCAL_BARREL["half_z"], HCAL_BARREL["half_z"], HCAL_BARREL["rmin"], HCAL_BARREL["rmax"]),
                 rect(HCAL_ENDCAP["zmin"], HCAL_ENDCAP["zmax"], HCAL_ENDCAP["rmin"], HCAL_ENDCAP["rmax"]),
                 rect(-HCAL_ENDCAP["zmax"], -HCAL_ENDCAP["zmin"], HCAL_ENDCAP["rmin"], HCAL_ENDCAP["rmax"])],
    }
    traces = []
    for name, polys in shapes.items():
        xs, ys = [], []
        for poly in polys:
            for sign in (1, -1):  # signed r: draw above and below the beam line
                xs += [z for z, _ in poly] + [None]
                ys += [sign * r for _, r in poly] + [None]
        traces.append(dict(type="scatter", mode="lines", x=xs, y=ys, name=name + " outline",
                           legendgroup="outlines", line=dict(color=OUTLINE_STYLE[name], width=1),
                           hoverinfo="skip"))
    return traces


def polygon(r, nsides, phase):
    pts = [(r * math.cos(phase + 2 * math.pi * k / nsides), r * math.sin(phase + 2 * math.pi * k / nsides))
           for k in range(nsides + 1)]
    return [x for x, _ in pts], [y for _, y in pts]


def hcal_barrel_inner():
    # 12-sided, flat face towards -y ("phi0=0: lower face parallel to the floor"), i.e. face normals at
    # multiples of 30 deg: vertices at 15 deg + k*30 deg on the circumscribed radius.
    n = HCAL_BARREL["nsides"]
    return polygon(HCAL_BARREL["rmin"] / math.cos(math.pi / n), n, math.pi / n)


def xy_outlines():
    _, _, (sc_rin, sc_rout) = scepcal_envelopes(SCEPCAL)
    rings = {"Tracker": [TRACKER["rmax"]], "Solenoid": [SOLENOID["rmin"], SOLENOID["rmax"]],
             "SCEPCal": [sc_rin, sc_rout]}
    traces = []
    for name, radii in rings.items():
        xs, ys = [], []
        for r in radii:
            px, py = polygon(r, 128, 0.0)
            xs += px + [None]
            ys += py + [None]
        traces.append(dict(type="scatter", mode="lines", x=xs, y=ys, name=name + " outline",
                           legendgroup="outlines", line=dict(color=OUTLINE_STYLE[name], width=1),
                           hoverinfo="skip"))
    hx, hy = hcal_barrel_inner()
    traces.append(dict(type="scatter", mode="lines", x=hx, y=hy, name="HCal outline", legendgroup="outlines",
                       line=dict(color=OUTLINE_STYLE["HCal"], width=1), hoverinfo="skip"))
    return traces


def outlines_3d():
    """End rings and a few longitudinal lines for the solenoid, SCEPCal barrel and HCal barrel."""
    _, _, (sc_rin, _) = scepcal_envelopes(SCEPCAL)
    items = [("Solenoid", SOLENOID["rmax"], SOLENOID["half_z"], 128, 0.0),
             ("SCEPCal", sc_rin, SCEPCAL["barrel_half_z"], 128, 0.0),
             ("HCal", HCAL_BARREL["rmin"] / math.cos(math.pi / 12), HCAL_BARREL["half_z"], 12, math.pi / 12)]
    traces = []
    for name, r, hz, n, phase in items:
        px, py = polygon(r, n, phase)
        xs, ys, zs = [], [], []
        for zend in (-hz, hz):
            xs += px + [None]; ys += py + [None]; zs += [zend] * len(px) + [None]
        for k in range(0, len(px) - 1, max(1, (len(px) - 1) // 8)):
            xs += [px[k], px[k], None]; ys += [py[k], py[k], None]; zs += [-hz, hz, None]
        traces.append(dict(type="scatter3d", mode="lines", x=zs, y=xs, z=ys, name=name + " outline",
                           legendgroup="outlines", line=dict(color=OUTLINE_STYLE[name], width=2),
                           hoverinfo="skip"))
    return traces


# ---------------------------------------------------------------------------------------------
# Reading events
# ---------------------------------------------------------------------------------------------
def collection_kind(coll):
    """'calo', 'tracker', 'mc' or None. Uses the Python class name first: depending on the cppyy version,
    getTypeName() returns a std::string_view whose str() is not the plain type name."""
    labels = []
    for get in (lambda: type(coll).__name__, lambda: getattr(type(coll), "__cpp_name__", ""),
                lambda: bytes(coll.getTypeName()).decode(), lambda: str(coll.getTypeName())):
        try:
            labels.append(str(get()))
        except Exception:
            pass
    label = " ".join(labels)
    for key, kind in (("SimCalorimeterHitCollection", "calo"), ("SimTrackerHitCollection", "tracker"),
                      ("MCParticleCollection", "mc")):
        if key in label:
            return kind, label
    return None, label


def read_events(path, wanted, mc_ecut, mc_max):
    from podio.root_io import Reader

    out = []
    for i, frame in enumerate(Reader(path).get("events")):
        if wanted and i > max(wanted):
            break
        if wanted and i not in wanted:
            continue
        ev = {"index": i, "calo": {}, "tracker": [], "mc": []}
        found, skipped = [], []
        for name in frame.getAvailableCollections():
            name = str(name)
            coll = frame.get(name)
            kind, label = collection_kind(coll)
            if kind is None:
                skipped.append(name)
                continue
            found.append(f"{name}[{len(coll)}]")
            if kind == "calo":
                ev["calo"][name] = [(h.getPosition().x, h.getPosition().y, h.getPosition().z, h.getEnergy(),
                                     h.getCellID()) for h in coll]
            elif kind == "tracker":
                ev["tracker"] += [(h.getPosition().x, h.getPosition().y, h.getPosition().z, h.getEDep(), name)
                                  for h in coll]
            elif kind == "mc" and name == "MCParticles":
                parts = [p for p in coll if p.getEnergy() >= mc_ecut or p.getGeneratorStatus() == 1]
                parts.sort(key=lambda p: -p.getEnergy())
                for p in parts[:mc_max]:
                    v, e = p.getVertex(), p.getEndpoint()
                    ev["mc"].append(dict(pdg=p.getPDG(), E=p.getEnergy(), gen=p.getGeneratorStatus(),
                                         q=p.getCharge(), v=(v.x, v.y, v.z), e=(e.x, e.y, e.z)))
        print(f"event {i}: drawing {', '.join(found) or 'NOTHING'}")
        if not found:
            print(f"  collections present but not recognised: {', '.join(skipped)}")
            print(f"  e.g. type label for {skipped[0] if skipped else '?'}: "
                  f"{collection_kind(frame.get(skipped[0]))[1] if skipped else '?'}")
        out.append(ev)
        if not wanted and len(out) >= 3:
            break
    return out


# ---------------------------------------------------------------------------------------------
# Building the traces
# ---------------------------------------------------------------------------------------------
PDG_NAMES = {11: "e-", -11: "e+", 13: "mu-", -13: "mu+", 22: "gamma", 211: "pi+", -211: "pi-", 111: "pi0",
             2212: "p", -2212: "pbar", 2112: "n", -2112: "nbar", 321: "K+", -321: "K-", 130: "K0L"}


def r1(v):
    return round(v, 1)


def views(x, y, z):
    """Coordinates for the three views: 3D (beam axis horizontal), r-z (signed r) and x-y."""
    rs = [math.copysign(math.hypot(a, b), b) for a, b in zip(x, y)]
    return dict(d3=(list(map(r1, z)), list(map(r1, x)), list(map(r1, y))), rz=(list(map(r1, z)), list(map(r1, rs))),
                xy=(list(map(r1, x)), list(map(r1, y))))


def hit_traces(name, hits, marker, text, visible=True):
    """One trace per view for a list of (x, y, z, ...) hits."""
    if not hits:
        return {}
    v = views([h[0] for h in hits], [h[1] for h in hits], [h[2] for h in hits])
    vis = True if visible else "legendonly"
    common = dict(mode="markers", name=name, legendgroup=name, text=text, hoverinfo="text", visible=vis)
    m3 = dict(marker); m3["size"] = marker.get("size3d", 3)
    m2 = dict(marker); m2["size"] = marker.get("size2d", 5)
    for m in (m3, m2):
        m.pop("size3d", None); m.pop("size2d", None)
    return {"d3": dict(type="scatter3d", x=v["d3"][0], y=v["d3"][1], z=v["d3"][2], marker=m3, **common),
            "rz": dict(type="scatter", x=v["rz"][0], y=v["rz"][1], marker=m2, **common),
            "xy": dict(type="scatter", x=v["xy"][0], y=v["xy"][1], marker=m2, **common)}


def scepcal_trace(name, hits, colorscale, unit, visible, colorbar):
    vals = [h[3] for h in hits]
    ids = [decode_scepcal(h[4]) for h in hits]
    text = [f"{name}: {val:.4g} {unit}<br>system {d['system']} phi {d['phi']} theta {d['theta']} "
            f"gamma {d['gamma']} {'rear' if d['depth'] else 'front'}" for val, d in zip(vals, ids)]
    marker = dict(color=[round(math.log10(max(val, 1e-6)), 3) for val in vals], colorscale=colorscale,
                  symbol=["square" if d["depth"] else "circle" for d in ids], size3d=3, size2d=6, opacity=0.9)
    if colorbar:
        marker["colorbar"] = dict(title=f"log10({unit})", len=0.6)
        marker["showscale"] = True
    return hit_traces(name, hits, marker, text, visible)


def event_figures(ev):
    per_view = {"d3": [], "rz": [], "xy": []}

    def add(tr):
        for k, t in tr.items():
            per_view[k].append(t)

    calo = ev["calo"]
    summary = []

    def scepcal(suffix):
        # SCEPCal_Main<suffix> (single detector) or SCEPCal_MainBarrel<suffix> + SCEPCal_MainEndcap<suffix>
        names = [n for n in calo if n.startswith("SCEPCal_Main") and n.endswith(suffix)]
        return [h for n in names for h in calo[n]] if names else None

    s = scepcal("Scounts")
    if s is not None:
        add(scepcal_trace("SCEPCal S", s, "Viridis", "S counts", True, True))
        summary.append(f"SCEPCal S = {sum(h[3] for h in s):.0f} (S/2000 = {sum(h[3] for h in s) / 2000:.2f} GeV)")
    c = scepcal("Ccounts")
    if c is not None:
        add(scepcal_trace("SCEPCal C", c, "Blues", "C counts", False, False))
        summary.append(f"C = {sum(h[3] for h in c):.0f}")
    e = scepcal("Edep")
    if e is not None:
        add(scepcal_trace("SCEPCal Edep", e, "Reds", "GeV", False, False))
    for group, key, color in (("HCal hits", "HCal", "#f4a261"), ("Yoke hits", "Yoke", "#8d6e63")):
        hits = [h for name, hs in calo.items() if key in name for h in hs]
        if hits:
            text = [f"{group}: {h[3] * 1000:.3g} MeV" for h in hits]
            add(hit_traces(group, hits, dict(color=color, size3d=2, size2d=4, opacity=0.8), text))
            summary.append(f"{group.split()[0]} Edep = {sum(h[3] for h in hits):.2f} GeV")
    other = [h for name, hs in calo.items() if not name.startswith("SCEPCal") and "HCal" not in name
             and "Yoke" not in name for h in hs]
    if other:
        add(hit_traces("Other calo hits", other, dict(color="#9c27b0", size3d=2, size2d=4),
                       [f"{h[3] * 1000:.3g} MeV" for h in other]))
    if ev["tracker"]:
        add(hit_traces("Tracker hits", ev["tracker"], dict(color="#444444", size3d=1.5, size2d=3),
                       [f"{h[4]}: {h[3] * 1e6:.3g} keV" for h in ev["tracker"]]))
    for p in ev["mc"]:
        label = f"{PDG_NAMES.get(p['pdg'], p['pdg'])} {p['E']:.3g} GeV" + (" (primary)" if p["gen"] == 1 else "")
        (vx, vy, vz), (ex, ey, ez) = p["v"], p["e"]
        v = views([vx, ex], [vy, ey], [vz, ez])
        color = "#e63946" if p["q"] < 0 else "#11beff" if p["q"] > 0 else "#ffb703"
        width = 4 if p["gen"] == 1 else 2
        common = dict(mode="lines", name=label, legendgroup="MC particles", showlegend=False,
                      line=dict(color=color, width=width), text=[label, label], hoverinfo="text")
        per_view["d3"].append(dict(type="scatter3d", x=v["d3"][0], y=v["d3"][1], z=v["d3"][2], **common))
        per_view["rz"].append(dict(type="scatter", x=v["rz"][0], y=v["rz"][1], **common))
        per_view["xy"].append(dict(type="scatter", x=v["xy"][0], y=v["xy"][1], **common))
    if ev["mc"]:
        for k in per_view:  # one legend entry that toggles all MC lines
            per_view[k][-1]["showlegend"] = True
            per_view[k][-1]["name"] = "MC particles (straight lines)"
    primaries = [f"{PDG_NAMES.get(p['pdg'], p['pdg'])} {p['E']:.3g} GeV" for p in ev["mc"] if p["gen"] == 1]
    per_view["d3"] = outlines_3d() + per_view["d3"]
    per_view["rz"] = rz_outlines() + per_view["rz"]
    per_view["xy"] = xy_outlines() + per_view["xy"]
    title = f"Event {ev['index']}" + (f": {', '.join(primaries)}" if primaries else "")
    return dict(title=title, summary=" | ".join(summary), traces=per_view)


# ---------------------------------------------------------------------------------------------
# HTML
# ---------------------------------------------------------------------------------------------
HTML = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>{title}</title>
<script src="https://cdn.plot.ly/plotly-2.35.2.min.js"></script>
<style>
 body {{ font-family: sans-serif; margin: 16px; }}
 .row {{ display: flex; gap: 8px; }}
 .p3d {{ width: 100%; height: 720px; }}
 .p2d {{ width: 50%; height: 560px; }}
 .note {{ color: #555; font-size: 0.9em; }}
</style></head><body>
<h1>{title}</h1>
<p class="note">Click legend entries to show/hide (SCEPCal C and Edep start hidden). In SCEPCal, circles are
front crystals and squares are rear crystals. In the 3D view the beam axis is horizontal. In the r-z view
r is signed by y. MC particles are drawn as straight vertex-to-endpoint lines.</p>
<div id="events"></div>
<script>
const EVENTS = {data};
const container = document.getElementById("events");
const axis = (t) => ({{ title: t, zeroline: false }});
EVENTS.forEach((ev, i) => {{
  container.insertAdjacentHTML("beforeend",
    `<h2>${{ev.title}}</h2><p>${{ev.summary}}</p><div id="d3_${{i}}" class="p3d"></div>` +
    `<div class="row"><div id="rz_${{i}}" class="p2d"></div><div id="xy_${{i}}" class="p2d"></div></div>`);
  Plotly.newPlot(`d3_${{i}}`, ev.traces.d3, {{
    margin: {{ l: 0, r: 0, t: 0, b: 0 }}, legend: {{ itemsizing: "constant" }},
    scene: {{ aspectmode: "data", xaxis: axis("z [mm]"), yaxis: axis("x [mm]"), zaxis: axis("y [mm]") }} }});
  Plotly.newPlot(`rz_${{i}}`, ev.traces.rz, {{
    title: "r-z", xaxis: axis("z [mm]"), yaxis: {{ ...axis("signed r [mm]"), scaleanchor: "x" }},
    legend: {{ itemsizing: "constant" }}, showlegend: false }});
  Plotly.newPlot(`xy_${{i}}`, ev.traces.xy, {{
    title: "x-y", xaxis: axis("x [mm]"), yaxis: {{ ...axis("y [mm]"), scaleanchor: "x" }},
    legend: {{ itemsizing: "constant" }}, showlegend: false }});
}});
</script></body></html>
"""


def write_html(figures, title, out):
    with open(out, "w") as f:
        f.write(HTML.format(title=title, data=json.dumps(figures, separators=(",", ":"))))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", help="EDM4hep file from ddsim")
    ap.add_argument("-o", "--output", default="maia_scepcal_display.html")
    ap.add_argument("--events", type=int, nargs="+", help="event indices (default: first 3)")
    ap.add_argument("--mc-ecut", type=float, default=0.1, help="minimum energy [GeV] of MC particles drawn")
    ap.add_argument("--mc-max", type=int, default=200, help="maximum number of MC particles drawn per event")
    args = ap.parse_args()

    events = read_events(args.input, set(args.events or []), args.mc_ecut, args.mc_max)
    if not events:
        sys.exit(f"No events read from {args.input}")
    write_html([event_figures(ev) for ev in events], f"MAIA_v0_SCEPCal: {args.input}", args.output)
    print(f"Wrote {args.output} ({len(events)} events)")


if __name__ == "__main__":
    main()
