#!/usr/bin/env python3
# Cutaway diagrams of where the filament sits for AFC's tool_stn, in three toolhead sensor setups.
# FilamATrix Stealthburner CW2 + Phaetus Rapido V2 UHF, meshes from afc-xray (github.com/4o66/afc-xray, cad/ is GPL-3.0).
# Stdlib only (no numpy). Sections the meshes with the plane Y = 0 through the filament axis (afc-xray's convention:
# X across, Z up, mm, drawing frame), fills each cut face with a hatch, draws the filament states, labels everything,
# and asserts the labeling rules before writing SVG. Raster copies are rendered from the SVGs with Inkscape, then
# converted to lossless WebP with cwebp (libwebp), the format the AFC docs use; --format png keeps the PNG instead.
#
# Usage: python3 tools/tool_stn_cutaways.py [--afc-xray PATH] [--out DIR] [--format webp|png] [--svg-only]
#        [--width PX]
import sys, os, json, re, math, subprocess, argparse, zipfile, struct, ast, array

ap = argparse.ArgumentParser()
ap.add_argument("--afc-xray", default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ap.add_argument("--out", default="build/tool_stn")
ap.add_argument("--format", choices=("webp", "png"), default="webp")
ap.add_argument("--svg-only", "--no-raster", "--no-png", dest="svg_only", action="store_true")
ap.add_argument("--inkscape", default="inkscape")
ap.add_argument("--cwebp", default="cwebp")
ap.add_argument("--width", "--png-width", dest="width", type=int, default=2600)
ARGS = ap.parse_args()
CAD = os.path.join(ARGS.afc_xray, "cad") + "/"
os.makedirs(ARGS.out, exist_ok=True)

# ---------------------------------------------------------------- mesh IO and sectioning
class Npz:
    def __init__(self, path): self.z = zipfile.ZipFile(path)
    def get(self, key):
        b = self.z.read(key + ".npy"); hl = struct.unpack("<H", b[8:10])[0]
        h = ast.literal_eval(b[10:10 + hl].decode()); a = array.array('f' if h['descr'] == '<f4' else 'i')
        a.frombytes(b[10 + hl:]); return a
    def part(self, i): return self.get("p%03d_V" % i), self.get("p%03d_F" % i)

Y0 = 0.0007   # plane just off Y = 0 so no vertex lies exactly on it

def section(V, F, y0=Y0):
    """Plane Y=y0 through a closed triangle mesh -> (closed loops, open chains) of (x, z) points."""
    above = [y >= y0 for y in V[1::3]]; segs = []
    def pt(a, b):
        pa = (V[3*a], V[3*a+1], V[3*a+2]); pb = (V[3*b], V[3*b+1], V[3*b+2])
        if pa > pb: pa, pb = pb, pa
        t = (y0 - pa[1]) / (pb[1] - pa[1])
        return (round(pa[0] + t * (pb[0] - pa[0]), 5), round(pa[2] + t * (pb[2] - pa[2]), 5))
    for k in range(0, len(F), 3):
        a, b, c = F[k], F[k+1], F[k+2]
        if above[a] == above[b] == above[c]: continue
        e = [pt(p, q) for p, q in ((a, b), (b, c), (c, a)) if above[p] != above[q]]
        if len(e) == 2 and e[0] != e[1]: segs.append((e[0], e[1]))
    adj = {}
    for s, t in segs: adj.setdefault(s, []).append(t); adj.setdefault(t, []).append(s)
    key = lambda a, b: (a, b) if a < b else (b, a)
    used = set(); loops = []; opens = []
    for s, t in segs:
        if key(s, t) in used: continue
        ch = [s, t]; used.add(key(s, t))
        while True:
            cur = ch[-1]; nx = next((n for n in adj[cur] if key(cur, n) not in used), None)
            if nx is None: break
            used.add(key(cur, nx)); ch.append(nx)
            if nx == ch[0]: break
        if ch[-1] == ch[0]: loops.append(ch[:-1])
        else: opens.append(ch)
    return loops, opens

# ---------------------------------------------------------------- geometry inputs (drawing frame, mm)
TIP = -8.9            # nozzle orifice
HB_TOP = 35.1         # heat-break top
SEAT, LINER_TOP = 39.5, 57.5   # PTFE liner (afc-xray: 2 mm ID, OD as modeled 3.74, seated on the heatsink bore step)
CUT_Z = 61.92         # cut plane in the blade
Z_END, Z_GEAR, Z_START = 76.19, 86.31, 99.12
BOWDEN_Z = 105.8
REM_TOP, REM_BOT = 52.92, 2.1      # remnant after the cut (retract 20, pushback 10, slicer retract 0, rip 1)
GAP_EMPTY = REM_BOT - TIP          # 11 mm of empty bore below the remnant
SETUPS = {
    "dual":    dict(title="Dual switch (tool_start + tool_end)", body="dual", stop=Z_START - 30.0,
                    stop_txt="Load stop, Z {stop}", stop_txt2=["tool_start + 30 mm: 10 mm steps", "until tool_end triggers"],
                    sensors=["start", "end"]),
    "ramming": dict(title="Ramming (no toolhead switches)", body="none", stop=Z_GEAR,
                    stop_txt="Load stop, Z {stop}", stop_txt2=["tip stalls at the gear nip", "(estimate; may be 1-2 mm higher)"],
                    sensors=[]),
    "single":  dict(title="Single switch (tool_start only)", body="single", stop=Z_START,
                    stop_txt="Load stop, Z {stop}", stop_txt2=["tool_start triggers"], sensors=["start"]),
}
# Hardware results, 2026-11-27, on the printer this models (FilamATrix CW2, Rapido V2 UHF, retract 20 / pushback 10,
# ASA at 255 C, each trial started from a full hotend), given as a footnote to the starred B values (open air). 
FOOTNOTE = {"dual":    "* Actual measurement in testing: 28.7 mm, likely due to small differences between the CAD and the real parts.",
            "single":  "* Actual measurement in testing: 58.7 mm, likely due to small differences between the CAD and the real parts.",
            "ramming": "* Actual measurement in testing: 49.4 mm. The filament tip stalls higher at the gears than this model places it."}
STALL_COL = "#c0262d"   # computed ramming stall marker
for s in SETUPS.values():
    s["A"] = round(s["stop"] - REM_TOP, 2); s["B"] = round(s["stop"] - (REM_TOP - GAP_EMPTY), 2)
# the values the brief gives; the figures must agree with them
assert (SETUPS["dual"]["A"], SETUPS["dual"]["B"]) == (16.2, 27.2)
assert (SETUPS["ramming"]["A"], SETUPS["ramming"]["B"]) == (33.39, 44.39)
assert (SETUPS["single"]["A"], SETUPS["single"]["B"]) == (46.2, 57.2)

# filament centerline and width, after afc-xray tools/path_data.py (PCHIP through the same control points)
GZ = Z_GEAR; DR = (4.675, 3.627); IR = (-3.825, 3.672)
CTRL = [(-12.0, 0), (66.1, 0), (76.19, -0.325), (GZ, (DR[0] - DR[1] + IR[0] + IR[1]) / 2), (99.12, -0.325), (105.8, 0), (150, 0)]
def _pchip(pts):
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]; n = len(xs)
    h = [xs[i+1] - xs[i] for i in range(n-1)]; d = [(ys[i+1] - ys[i]) / h[i] for i in range(n-1)]
    m = [0.0] * n
    for i in range(1, n-1):
        if d[i-1] * d[i] <= 0: m[i] = 0.0
        else:
            w1, w2 = 2*h[i] + h[i-1], h[i] + 2*h[i-1]; m[i] = (w1 + w2) / (w1 / d[i-1] + w2 / d[i])
    def end(h0, h1, d0, d1):
        v = ((2*h0 + h1) * d0 - h0 * d1) / (h0 + h1)
        if v * d0 <= 0: return 0.0
        if d0 * d1 <= 0 and abs(v) > abs(3*d0): return 3*d0
        return v
    m[0] = end(h[0], h[1], d[0], d[1]); m[-1] = end(h[-1], h[-2], d[-1], d[-2])
    def f(x):
        i = max(0, min(n-2, max(j for j in range(n-1) if xs[j] <= x) if x >= xs[0] else 0))
        t = (x - xs[i]) / h[i]; t2, t3 = t*t, t*t*t
        return (2*t3 - 3*t2 + 1) * ys[i] + (t3 - 2*t2 + t) * h[i] * m[i] + (-2*t3 + 3*t2) * ys[i+1] + (t3 - t2) * h[i] * m[i+1]
    return f
XC = _pchip(CTRL)
def _ctrl_for(sensors, seat=105.8):
    # Where a ball is fitted it pushes the filament to the far wall of the 2.4 mm guide bore (afc-xray's centerline).
    # Where none is fitted nothing pushes it: it runs within the guide bore (|x| <= 0.25, so 1.75 mm stays inside 2.4 mm)
    # on its way to the gear nip, and is centered inside the bowden tube (2 mm ID) from the tube's seat up.
    c = [(-12.0, 0), (66.1, 0)]
    c.append((76.19, -0.325) if "end" in sensors else (GZ - 4.5, 0.25))
    c.append((GZ, (DR[0] - DR[1] + IR[0] + IR[1]) / 2))
    c += [(99.12, -0.325), (105.8, 0)] if "start" in sensors else [(GZ + 4.5, 0.25), (seat, 0)]
    return c + [(150, 0)]
XC_BY_SENSORS = {tuple(s): _pchip(_ctrl_for(s)) for s in (["start", "end"], ["start"])}
assert all(abs(XC_BY_SENSORS[("start", "end")](z) - XC(z)) < 1e-12 for z in (70.0, 80.0, 90.0, 100.0))   # dual = afc-xray
def gap(z):
    dz = z - GZ
    if abs(dz) >= min(DR[1], IR[1]): return 9.0
    return (DR[0] - math.sqrt(DR[1]**2 - dz**2)) - (IR[0] + math.sqrt(IR[1]**2 - dz**2))
def _interp(x, xp, fp):
    if x <= xp[0]: return fp[0]
    for i in range(len(xp) - 1):
        if x <= xp[i+1]: return fp[i] + (fp[i+1] - fp[i]) * (x - xp[i]) / (xp[i+1] - xp[i])
    return fp[-1]
def bore(z):   # rapido_v2_uhf branch of path_data.py
    t = TIP
    if z < t - 0.1: return 0.0
    if z < t + 2.4: return _interp(z, [t - 0.1, t + 0.4, t + 0.9, t + 1.9, t + 2.4], [0.0, 0.28, 0.64, 1.8, 1.88])
    if z >= BOWDEN_Z: return 2.0
    if 57.5 <= z < 66.1: return 2.88
    if SEAT <= z < 57.5: return 2.0
    if t + 12.4 <= z < t + 29.4: return 1.75
    if 35.1 <= z < 39.5: return 1.75
    if t <= z < SEAT: return 1.85
    return 2.4
def fil_w(z): return min(1.75, gap(z), bore(z))

# ---------------------------------------------------------------- parts
NAMES_FULL = json.load(open(CAD + "full_names.json")); NAMES_HOT = json.load(open(CAD + "hotends.json"))
NAMES_BOD = json.load(open(CAD + "bodies_cw2.json"))
NPZ_FULL, NPZ_HOT, NPZ_BOD = Npz(CAD + "full_parts.npz"), Npz(CAD + "hotends.npz"), Npz(CAD + "bodies_cw2.npz")

# materials: (fill tint, hatch color, hatch angle, legend label)
MAT = {
    "printed": ("#e6e8e3", "#a2a89f", 45, "Printed plastic"),
    "accent":  ("#eee7d2", "#b3a476", 45, "Printed plastic (cutter arm, guidler)"),
    "steel":   ("#d9dee4", "#6f7a86", -45, "Steel (gears, balls, screws)"),
    "brass":   ("#f3e4b5", "#b08d2e", -45, "Brass (nozzle, inserts)"),
    "uhf":     ("#efe6c6", "#9c8a4a", 45, "UHF nozzle extension"),
    "copper":  ("#f1d5c1", "#b8693a", 45, "Heater block (copper)"),
    "alu":     ("#e3e8ee", "#8f9aa6", 45, "Heatsink (aluminum)"),
    "hbreak":  ("#d3d9e0", "#55606d", -45, "Heat break"),
    "blade":   ("#f7f8fa", "#4f5864", -45, "Cutter blade"),
    "sock":    ("#eef0f2", "#b9bec5", 0, "Silicone sock"),
    "ptfe":    ("#fbe0ea", "#d47fa4", -45, "PTFE (liner, bowden tube)"),
    "switch":  ("#cfd1d6", "#4a4d55", 45, "Switch body (Omron D2F)"),
}
def material(n):
    if re.search(r"Guilder_[AB]|Shuttle|Cutting_Arm|Blade_Holder", n): return "accent"
    if re.search(r"Main_Body_|SB_Rapido_UHF_V2_|Cable_Cover", n): return "printed"
    if re.search(r"Full Blade", n): return "blade"
    if re.search(r"Threaded|Heatset", n): return "brass"
    if re.search(r"Drive_Gear|Idler_Gear|Shaft|Needle_Bear|Ballbearing|DIN 913|5\.5mmBall|SHCS|BHCS|FHCS|STS|DIN EN ISO", n): return "steel"
    if re.search(r"Omron-D2F", n): return "switch"
    if n.endswith("uhf v015"): return "brass"
    if n.endswith("uhf v038"): return "uhf"
    if re.search(r"uhf v0(18|33)$", n): return "copper"
    if n.endswith("uhf v027"): return "alu"
    if n.endswith("uhf v012"): return "hbreak"
    if n.endswith("uhf v011"): return "sock"
    return None   # anything else (wiring, thermistor, LEDs, fans, alternates) is left out

XMIN, XMAX, ZMIN, ZMAX = -24.0, 18.0, -12.0, 112.0   # view window, mm

def load_setup_parts(body):
    """[(name, material, loops)], parts whose solids cross the plane, for one body variant. Switches the body has no
    pocket for (and their balls and screws) are left out entirely."""
    out = []; opens_report = []
    def add(npz, i, n):
        V, F = npz.part(i)
        if len(V) == 0: return None
        ys = V[1::3]
        if not (min(ys) < Y0 < max(ys)): return None
        xs, zs = V[0::3], V[2::3]
        if max(xs) < XMIN - 5 or min(xs) > XMAX + 5 or max(zs) < ZMIN or min(zs) > ZMAX: return None
        L, O = section(V, F)
        if O: opens_report.append((n, len(O)))
        return L
    skip_body = {"dual": [], "single": [r"FilamentSensor/", r"M2x10 STS v1$", r"M2x10 STS v002$"],
                 "none": [r"FilamentSensor", r"M2x10 STS v"]}[body]
    for i, n in enumerate(NAMES_FULL):
        if n.startswith("Hotends/") or "Stealthburner_Body" in n or "Olaf" in n or "Olfa" in n: continue
        m = material(n)
        if m is None: continue
        if n.endswith("Main_Body_Dual_Switch") and body != "dual": continue
        if any(re.search(r, n) for r in skip_body): continue
        L = add(NPZ_FULL, i, n)
        if L: out.append((n, m, L))
    for i, n in enumerate(NAMES_BOD):
        use = (n.endswith("Main_Body_One_Switch v1") and body == "single") or (n.endswith("Main_Body_No_Switch") and body == "none") \
              or n.endswith("Cable_Cover_EBB v1")
        if use:
            L = add(NPZ_BOD, i, n)
            if L: out.append((n, "printed", L))
    for i in range(82, 122):                       # Rapido V2 UHF and its printhead (hotends.json 82-121)
        n = NAMES_HOT[i]; m = material(n)
        if m is None: continue
        V, F = NPZ_HOT.part(i)
        if len(V) == 0: continue
        if not n.split("/")[-1].startswith("SB_") and min(V[2::3]) >= 51.9: continue   # parts afc-xray leaves out (stock collar)
        L = add(NPZ_HOT, i, n)
        if L: out.append((n, m, L))
    return out, opens_report

TUBE_RO, TUBE_RI = 1.97, 1.0   # bowden 4 x 2 mm PTFE, OD drawn 3.94 as afc-xray does
_SEAT_CACHE = {}
def bowden_seat(body):
    """Z where the fully inserted tube's flat end meets the body's seating shoulder: scanning down the 4.2 mm bowden bore
    in the section, the first Z where the bore wall (both sides) comes in to less than the tube's outer radius."""
    if body in _SEAT_CACHE: return _SEAT_CACHE[body]
    if body == "dual": npz, i = NPZ_FULL, NAMES_FULL.index(next(n for n in NAMES_FULL if n.endswith("Main_Body_Dual_Switch")))
    else:
        npz = NPZ_BOD; i = NAMES_BOD.index(next(n for n in NAMES_BOD if n.endswith({"single": "Main_Body_One_Switch v1", "none": "Main_Body_No_Switch"}[body])))
    V, F = npz.part(i); L, O = section(V, F); assert not O
    segs = [(l[k - 1], l[k]) for l in L for k in range(len(l))]
    def walls(z):
        xs = [a[0] + (b[0] - a[0]) * (z - a[1]) / (b[1] - a[1]) for a, b in segs if (a[1] > z) != (b[1] > z)]
        return max([x for x in xs if x < 0], default=-99), min([x for x in xs if x > 0], default=99)
    l, r = walls(110.0); assert abs(l + 2.1) < 0.05 and abs(r - 2.1) < 0.05, (body, l, r)   # inside the 4.2 mm bore
    z = 110.0
    while z > 85.0:
        l, r = walls(z)
        if -l < TUBE_RO or r < TUBE_RO: break
        z -= 0.005
    _SEAT_CACHE[body] = round(z + 0.005, 2); return _SEAT_CACHE[body]

# Displayed Z is measured from the nozzle face (the orifice face): the lowest point of the nozzle mesh (hotends.json 98,
# "uhf v015"). Internally everything stays in afc-xray's drawing frame; only labels, the ruler and printouts are shifted.
assert NAMES_HOT[98].endswith("uhf v015")
NOZZLE_FACE = min(NPZ_HOT.part(98)[0][2::3])
assert abs(NOZZLE_FACE - TIP) < 0.01, NOZZLE_FACE
ZO = -round(NOZZLE_FACE, 2)          # shift added to every displayed Z
def DZ(z): return z + ZO
def fz(z, nd=2): return f"{DZ(z) + 0.0:.{nd}f}"

# Ramming stall point. With no filament the guidler swings in until the idler's spur teeth mesh with the drive gear's
# at zero backlash; tools/guidler_stop.py finds that at a center distance of 8.502 mm, i.e. the CAD position (8.500), so the
# gears are used where the CAD has them. A flat-ended 1.75 mm filament coming down the axis (Y = 0) first touches both
# gears where its cross-section no longer fits between them. The gears are taken as solids of revolution about their
# axes (along Y) with the radius of their tooth tips at each Y (from mesh sections every 0.025 mm across the hob groove).
GEAR_D, GEAR_I = (108, (4.675, 86.31)), (116, (-3.825, 86.31))   # Drive_Gear, Idler_Gear: mesh index, axis (X, Z)
def _tip_envelope(i, c, y0=-1.8, y1=1.4, st=0.025):
    V, F = NPZ_FULL.part(i); out = {}; k = 0
    while y0 + k * st <= y1 + 1e-9:
        y = round(y0 + k * st, 3); L, O = section(V, F, y)
        lo = max(L, key=lambda l: max(math.hypot(p[0]-c[0], p[1]-c[1]) for p in l))
        out[y] = max(math.hypot(p[0]-c[0], p[1]-c[1]) for p in lo); k += 1
    return out
def ramming_stall(fy=0.0, r=0.875):
    assert NAMES_FULL[GEAR_D[0]].endswith("Drive_Gear") and NAMES_FULL[GEAR_I[0]].endswith("Idler_Gear")
    ED, EI = _tip_envelope(*GEAR_D), _tip_envelope(*GEAR_I)
    def fits(Z):
        lo, hi = -1e9, 1e9
        for j in range(71):
            yy = fy - r + 2 * r * j / 70; w = math.sqrt(max(0.0, r*r - (yy - fy)**2)); key = round(round(yy / 0.025) * 0.025, 3)
            for (c, E, side) in ((GEAR_I[1], EI, "i"), (GEAR_D[1], ED, "d")):
                rr = E[key]; dz = Z - c[1]
                if abs(dz) >= rr: continue
                h = math.sqrt(rr*rr - dz*dz)
                if side == "i": lo = max(lo, c[0] + h + w)
                else: hi = min(hi, c[0] - h - w)
        return lo <= hi
    Z = Z_GEAR + 5.0
    assert fits(Z)
    while fits(Z): Z -= 0.005
    return round(Z + 0.005, 3)
STALL_Z = ramming_stall()
assert 0.0 < STALL_Z - Z_GEAR < 3.0, STALL_Z

# ---------------------------------------------------------------- polygon helpers
def clip_rect(poly, x0, y0, x1, y1):
    def clip(p, inside, inter):
        out = []
        for i in range(len(p)):
            a, b = p[i - 1], p[i]
            ia, ib = inside(a), inside(b)
            if ib:
                if not ia: out.append(inter(a, b))
                out.append(b)
            elif ia: out.append(inter(a, b))
        return out
    def ix(xv):
        return lambda a, b: (xv, a[1] + (b[1] - a[1]) * (xv - a[0]) / (b[0] - a[0]))
    def iy(yv):
        return lambda a, b: (a[0] + (b[0] - a[0]) * (yv - a[1]) / (b[1] - a[1]), yv)
    p = poly
    for ins, it in ((lambda q: q[0] >= x0, ix(x0)), (lambda q: q[0] <= x1, ix(x1)),
                    (lambda q: q[1] >= y0, iy(y0)), (lambda q: q[1] <= y1, iy(y1))):
        if not p: break
        p = clip(p, ins, it)
    return p
def pip(pt, poly):
    x, y = pt; c = False; n = len(poly)
    for i in range(n):
        (x1, y1), (x2, y2) = poly[i - 1], poly[i]
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1): c = not c
    return c
def pip_evenodd(pt, loops): return sum(pip(pt, l) for l in loops) % 2 == 1
def seg_inter(p1, p2, p3, p4):
    def orient(a, b, c): return (b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0])
    d1, d2, d3, d4 = orient(p3, p4, p1), orient(p3, p4, p2), orient(p1, p2, p3), orient(p1, p2, p4)
    return ((d1 > 0) != (d2 > 0)) and ((d3 > 0) != (d4 > 0))
def rect_edges(r):
    x0, y0, x1, y1 = r; c = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    return [(c[i], c[(i + 1) % 4]) for i in range(4)]
def seg_hits_rect(a, b, r):
    x0, y0, x1, y1 = r
    if x0 <= a[0] <= x1 and y0 <= a[1] <= y1: return True
    if x0 <= b[0] <= x1 and y0 <= b[1] <= y1: return True
    return any(seg_inter(a, b, e0, e1) for e0, e1 in rect_edges(r))
def rect_hits_poly(r, poly):
    x0, y0, x1, y1 = r
    xs = [p[0] for p in poly]; ys = [p[1] for p in poly]
    if max(xs) < x0 or min(xs) > x1 or max(ys) < y0 or min(ys) > y1: return False
    if any(x0 <= p[0] <= x1 and y0 <= p[1] <= y1 for p in poly): return True
    if any(pip(c, poly) for c in [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]): return True
    for i in range(len(poly)):
        if seg_hits_rect(poly[i - 1], poly[i], r): return True
    return False
def rects_overlap(a, b, pad=0):
    return not (a[2] + pad <= b[0] or b[2] + pad <= a[0] or a[3] + pad <= b[1] or b[3] + pad <= a[1])
# self-test of the checkers, so a silent pass can't come from a broken test
_sq = [(0, 0), (10, 0), (10, 10), (0, 10)]
assert rect_hits_poly((2, 2, 3, 3), _sq) and rect_hits_poly((-5, -5, 15, 15), _sq) and rect_hits_poly((8, 4, 20, 5), _sq)
assert not rect_hits_poly((11, 0, 12, 10), _sq)
assert seg_hits_rect((-5, 5), (15, 5), (2, 2, 3, 8)) and not seg_hits_rect((-5, 9), (15, 9), (2, 2, 3, 8))
assert seg_inter((0, 0), (10, 10), (0, 10), (10, 0)) and not seg_inter((0, 0), (10, 0), (0, 1), (10, 1))
assert rects_overlap((0, 0, 5, 5), (4, 4, 8, 8)) and not rects_overlap((0, 0, 5, 5), (6, 0, 8, 5))

def nearest_inside(loops, hint):
    """Grid point inside the evenodd region nearest the hint (mm), kept off the edges where the part allows."""
    xs = [p[0] for l in loops for p in l]; zs = [p[1] for l in loops for p in l]
    bx0, bx1, bz0, bz1 = max(min(xs), XMIN + 0.3), min(max(xs), XMAX - 0.3), max(min(zs), ZMIN + 0.3), min(max(zs), ZMAX - 0.3)
    st = 0.1
    cands = []
    x = bx0
    while x <= bx1:
        z = bz0
        while z <= bz1:
            cands.append(((x - hint[0])**2 + (z - hint[1])**2, x, z)); z += st
        x += st
    cands.sort()
    for mg in (0.3, 0.15, 0.0):
        for d, x, z in cands[:20000]:
            if pip_evenodd((x, z), loops) and all(pip_evenodd((x + dx, z + dz), loops) for dx, dz in ((mg, 0), (-mg, 0), (0, mg), (0, -mg))):
                return (x, z)
    raise AssertionError("no interior point for hint %s" % (hint,))

# ---------------------------------------------------------------- drawing constants (SVG user units = px)
S = 7.0                         # px per mm
WIN_W, WIN_H = (XMAX - XMIN) * S, (ZMAX - ZMIN) * S
FONT = "Helvetica, Arial, 'DejaVu Sans', sans-serif"
FS = 12.5                       # label font size
CHAR_W = 0.58                   # conservative average glyph width, em
OUTLINE_W, LEADER_W = 1.2, 0.6  # part outline vs leader stroke
LEADER_COL = "#7d838c"          # neutral gray
FIL_NEW, FIL_NEW_EDGE = "#2fae4f", "#14532d"   # afc-xray filament green
FIL_OLD, FIL_OLD_EDGE = "#8a3fd0", "#3f1466"   # afc-xray outline color for the previous lane's cut-off piece
INK = "#1c1e22"; MUTED = "#4b5260"
assert LEADER_W <= 0.6 * OUTLINE_W

def esc(s): return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
def text_w(s, fs=FS): return CHAR_W * fs * len(s)

class Fig:
    def __init__(self):
        self.el = []          # svg elements (strings), in z order
        self.data = []        # in-scope data polygons, px
        self.boxes = []       # (rect, owner id, kind) for callouts/text
        self.leaders = []     # (a, b, owner id)
    def add(self, s): self.el.append(s)

def pattern_defs():
    out = []
    for k, (fill, hatch, ang, _) in MAT.items():
        sp = 4.2
        out.append(f'<pattern id="h_{k}" patternUnits="userSpaceOnUse" width="{sp}" height="{sp}" patternTransform="rotate({ang})">'
                   f'<rect width="{sp}" height="{sp}" fill="{fill}"/><line x1="0" y1="0" x2="0" y2="{sp}" stroke="{hatch}" stroke-width="0.8"/></pattern>')
    return "\n".join(out)

def place_column(items, ytop, ybot, gap=3.0):
    """items: dicts with 'want' (y px) and 'h'; sets 'y' (box top). Keeps order by want, no overlaps."""
    items.sort(key=lambda it: it["want"])
    y = ytop
    for it in items:
        it["y"] = max(it["want"] - it["h"] / 2, y); y = it["y"] + it["h"] + gap
    over = y - gap - ybot
    if over > 0:
        yb = ybot
        for it in reversed(items):
            it["y"] = min(it["y"], yb - it["h"]); yb = it["y"] - gap
    assert items[0]["y"] >= ytop - 0.01 if items else True, "label column overflow"

# ---------------------------------------------------------------- one panel
def draw_panel(fig, P, ox, oy, parts, state, setup, label_parts_left=False, label_parts_right=False, lcol_x=None, rcol_x=None, pid="", lcol_w=None, rcol_w=None):
    """state: 'cut' | 'A' | 'B'. ox, oy: top-left of the section window, px."""
    X = lambda x: ox + (x - XMIN) * S
    Y = lambda z: oy + (ZMAX - z) * S
    wx0, wy0, wx1, wy1 = ox, oy, ox + WIN_W, oy + WIN_H
    clipid = "clip" + pid
    fig.add(f'<clipPath id="{clipid}"><rect x="{wx0:.2f}" y="{wy0:.2f}" width="{WIN_W:.2f}" height="{WIN_H:.2f}"/></clipPath>')
    fig.add(f'<rect x="{wx0:.2f}" y="{wy0:.2f}" width="{WIN_W:.2f}" height="{WIN_H:.2f}" fill="#ffffff" stroke="#c9ced6" stroke-width="1"/>')
    g = [f'<g clip-path="url(#{clipid})">']
    # filament states
    if state == "cut": rem = (REM_BOT, REM_TOP); new_tip = None
    elif state == "A": rem = (REM_BOT, REM_TOP); new_tip = REM_TOP
    else: rem = (TIP, REM_TOP - GAP_EMPTY); new_tip = REM_TOP - GAP_EMPTY
    fil_new_present = new_tip is not None
    def fil_poly(z0, z1):
        zs = []; z = z0
        while z < z1: zs.append(z); z += 0.1
        zs.append(z1)
        L = [(XC(z) - fil_w(z) / 2, z) for z in zs]; R = [(XC(z) + fil_w(z) / 2, z) for z in reversed(zs)]
        return [(X(x), Y(z)) for x, z in L + R]
    def ppath(polys):
        return " ".join("M" + " L".join(f"{x:.2f},{y:.2f}" for x, y in p) + " Z" for p in polys if len(p) >= 3)
    # parts that must sit on top of the filament (gear teeth bite, balls press)
    top_mats = lambda n: bool(re.search(r"Drive_Gear|Idler_Gear|5\.5mmBall", n))
    ball_shift = {}
    for which, zb in (("start", Z_START), ("end", Z_END)):
        on = fil_new_present and new_tip <= zb
        ball_shift[which] = (XC(zb) + fil_w(zb) / 2 + 2.75 - 2.75) if on else 0.0
    def part_svg(n, m, loops):
        dx = 0.0
        if "5.5mmBall" in n: dx = ball_shift["start" if "(1)/" in n else "end"]
        polys = [[(X(x + dx), Y(z)) for x, z in l] for l in loops]
        for p in polys:
            c = clip_rect(p, wx0, wy0, wx1, wy1)
            if len(c) >= 3: fig.data.append(c)
        return (f'<path d="{ppath(polys)}" fill="url(#h_{m})" fill-rule="evenodd" stroke="#2b2f36" '
                f'stroke-width="{OUTLINE_W}" stroke-linejoin="round"/>')
    # drawn (not in CAD) PTFE pieces, from afc-xray's values
    ptfe = [[(1.0, SEAT), (1.87, SEAT), (1.87, LINER_TOP), (1.5, LINER_TOP), (1.0, LINER_TOP - 0.5)],
            [(-1.0, SEAT), (-1.87, SEAT), (-1.87, LINER_TOP), (-1.5, LINER_TOP), (-1.0, LINER_TOP - 0.5)],
            [(TUBE_RI, BOWDEN_Z), (TUBE_RO, BOWDEN_Z), (TUBE_RO, 146.0), (TUBE_RI, 146.0)],
            [(-TUBE_RI, BOWDEN_Z), (-TUBE_RO, BOWDEN_Z), (-TUBE_RO, 146.0), (-TUBE_RI, 146.0)]]
    for n, m, loops in parts:
        if not top_mats(n): g.append(part_svg(n, m, loops))
    g.append(part_svg("PTFE (drawn)", "ptfe", ptfe))
    # empty bore below the remnant (after the cut and A): outlined channel
    if state in ("cut", "A"):
        zs = []; z = TIP - 0.1
        while z < REM_BOT: zs.append(z); z += 0.1
        zs.append(REM_BOT)
        poly = [(X(XC(z) - bore(z) / 2), Y(z)) for z in zs] + [(X(XC(z) + bore(z) / 2), Y(z)) for z in reversed(zs)]
        g.append(f'<path d="{ppath([poly])}" fill="#ffffff" stroke="{FIL_OLD}" stroke-width="1.1" stroke-dasharray="3 2"/>')
        fig.data.append(poly)
    # remnant (previous filament)
    pr = fil_poly(*rem); fig.data.append(clip_rect(pr, wx0, wy0, wx1, wy1))
    g.append(f'<path d="{ppath([pr])}" fill="{FIL_OLD}" stroke="{FIL_OLD_EDGE}" stroke-width="1"/>')
    # new filament from above the window down to its tip
    if fil_new_present:
        pn = fil_poly(new_tip, ZMAX + 2); fig.data.append(clip_rect(pn, wx0, wy0, wx1, wy1))
        g.append(f'<path d="{ppath([pn])}" fill="{FIL_NEW}" stroke="{FIL_NEW_EDGE}" stroke-width="1"/>')
    for n, m, loops in parts:
        if top_mats(n): g.append(part_svg(n, m, loops))
    g.append("</g>")
    fig.add("\n".join(g))

    # ---------------- annotations
    right = []   # label items for the right column
    def item(txt, target, sub=None, kind="callout", tz=None):
        lines = [txt] + (list(sub) if isinstance(sub, list) else ([sub] if sub else []))
        w = max(text_w(l) for l in lines) + 8; h = len(lines) * (FS + 2) + 5
        return dict(lines=lines, w=w, h=h, target=target, want=target[1] if target else Y(tz), kind=kind)
    fx = lambda z: X(XC(z) + fil_w(z) / 2)   # right edge of the filament at z
    # dimension bracket for tool_stn
    if state in ("A", "B"):
        stop = setup["stop"]; tipz = new_tip; val = setup[state]
        bx = wx1 + 16
        ya, yb = Y(stop), Y(tipz)
        fig.add(f'<line x1="{fx(stop) + 2:.2f}" y1="{ya:.2f}" x2="{bx + 6:.2f}" y2="{ya:.2f}" stroke="{INK}" stroke-width="{LEADER_W}" stroke-dasharray="4 2"/>')
        fig.add(f'<line x1="{fx(tipz) + 2:.2f}" y1="{yb:.2f}" x2="{bx + 6:.2f}" y2="{yb:.2f}" stroke="{INK}" stroke-width="{LEADER_W}" stroke-dasharray="4 2"/>')
        fig.add(f'<line x1="{bx:.2f}" y1="{ya:.2f}" x2="{bx:.2f}" y2="{yb:.2f}" stroke="{INK}" stroke-width="1.3" marker-start="url(#arr)" marker-end="url(#arr)"/>')
        it = item(f"tool_stn = {val:g} mm" + ("*" if state == "B" else ""), None, sub="(load stop to new tip)", kind="dim", tz=(stop + tipz) / 2)
        it["bold"] = True; right.append(it)
        right.append(item(setup["stop_txt"].format(stop=fz(stop)), (fx(stop) + 1, ya), sub=setup["stop_txt2"]))
        if state == "A":
            right.append(item(f"New tip, Z {fz(tipz)}", (fx(tipz + 1.0) + 1, Y(tipz + 1.0)), sub="touching the remnant top"))
        else:
            right.append(item(f"New tip, Z {fz(tipz)}", (fx(tipz + 1.0) + 1, Y(tipz + 1.0)), sub=["remnant pushed down 11 mm,", "hotend full"]))
    if state == "cut" and setup["body"] == "none":
        sx0, sx1 = X(XC(STALL_Z) - 0.875), X(XC(STALL_Z) + 0.875); sy = Y(STALL_Z); ny = Y(Z_GEAR)
        lx0, lx1 = X(-9.0), X(10.5)    # reference lines across both gears
        fig.add(f'<line x1="{lx0:.2f}" y1="{ny:.2f}" x2="{lx1:.2f}" y2="{ny:.2f}" stroke="{MUTED}" stroke-width="1" stroke-dasharray="3 2"/>'
                f'<line x1="{lx0:.2f}" y1="{sy:.2f}" x2="{lx1:.2f}" y2="{sy:.2f}" stroke="{STALL_COL}" stroke-width="1.2" stroke-dasharray="5 2"/>'
                f'<line x1="{sx0:.2f}" y1="{sy:.2f}" x2="{sx1:.2f}" y2="{sy:.2f}" stroke="{STALL_COL}" stroke-width="3"/>')
        fig.data.append([(sx0, sy - 1.5), (sx1, sy - 1.5), (sx1, sy + 1.5), (sx0, sy + 1.5)])
        fig.data.append([(lx0, sy - 0.6), (lx1, sy - 0.6), (lx1, sy + 0.6), (lx0, sy + 0.6)])
        fig.data.append([(lx0, ny - 0.5), (lx1, ny - 0.5), (lx1, ny + 0.5), (lx0, ny + 0.5)])
        si = item(f"Computed tip stall, Z {fz(STALL_Z)}", (lx1, sy),
                  sub=[f"{STALL_Z - Z_GEAR:.2f} mm above the gear nip", "(gray line): the 1.75 mm tip", "meets the tooth tips with the", "guidler at its stop"])
        si["stall"] = True; right.append(si)
    if state == "cut":
        right.append(item(f"Remnant top, Z {fz(REM_TOP)}", (fx(REM_TOP - 1.0) + 1, Y(REM_TOP - 1.0)),
                          sub="(after retract 20 + pushback 10)"))
        right.append(item("New filament: unloaded,", None, sub="out of view above", kind="note", tz=ZMAX - 4))
    if state in ("cut", "A"):
        right.append(item(f"Remnant bottom, Z {fz(REM_BOT, 1)}", (fx(REM_BOT + 1.5) + 1, Y(REM_BOT + 1.5))))
        right.append(item(f"Empty bore, {GAP_EMPTY:g} mm", sub=f"Z {fz(TIP, 1)} to {fz(REM_BOT, 1)}", target= (X(XC(-3.0) + bore(-3.0) / 2) - 2, Y(-3.0))))
    if state == "B":
        right.append(item("Remnant bottom at the nozzle", (X(0.3), Y(TIP + 0.9)), sub=[f"face, Z {fz(TIP, 1)}:", "on the verge of extruding"]))
    # part labels
    left = []
    if label_parts_left or label_parts_right:
        byname = {}
        for n, m, loops in parts: byname.setdefault(n.split("/")[-1], loops)
        def pl(key, txt, hint, side, sub=None):
            loops = byname.get(key)
            if loops is None: return
            dx = ball_shift["start" if key == "5.5mmBall (1)" else "end"] if "5.5mmBall" in key else 0.0
            p = nearest_inside(loops, hint)
            it = item(txt, (X(p[0] + dx), Y(p[1])), sub=sub)
            (left if side == "L" else right).append(it)
        if label_parts_left:
            pl("Rapido_2.0_uhf v015", "Nozzle (brass)", (-2.0, -6.5), "L")
            pl("Rapido_2.0_uhf v038", "UHF nozzle extension", (-4.0, 4.0), "L")
            pl("Rapido_2.0_uhf v011", "Silicone sock", (-10.5, 12.0), "L")
            pl("Rapido_2.0_uhf v018", "Heater block", (-7.0, 20.0), "L", sub=f"Z {fz(5.1, 1)} to {fz(25.3, 1)}")
            pl("Rapido_2.0_uhf v012", "Heat break", (-1.2, 31.0), "L", sub=f"top at Z {fz(HB_TOP, 1)}")
            pl("Rapido_2.0_uhf v027", "Heatsink", (-6.0, 44.0), "L", sub=f"Z {fz(28.1, 1)} to {fz(54.1, 1)}")
            left.append(item("PTFE liner, 2 mm ID", (X(-1.45), Y(48.0)), sub="approximate, not in the CAD"))
            pl("SB_Rapido_UHF_V2_Rear", "Printhead (printed)", (-16.0, 30.0), "L")
            pl("M3 Threaded Insert (1) (3)002", "Lower blade insert", (-2.0, 59.0), "L", sub=f"Z {fz(57.5, 1)} to {fz(61.5, 1)}")
            pl("Full Blade (LDO) (1)", "Blade", (-12.0, 61.9), "L", sub=f"cut plane Z {fz(CUT_Z)}")
            pl("M3 Threaded Insert (1) (3)003", "Upper blade insert", (-2.0, 64.6), "L", sub=f"Z {fz(62.13, 1)} to {fz(66.13, 1)}")
            pl("Blade_Holder", "Cutter arm and blade holder", (-21.0, 64.0), "L")
            mb = {"dual": "Main_Body_Dual_Switch", "single": "Main_Body_One_Switch v1", "none": "Main_Body_No_Switch"}[setup["body"]]
            pl(mb, "Extruder main body (printed)", (-9.0, 100.0), "L")
            pl("Idler_Gear", "Idler gear", (-4.6, 83.6), "L", sub=f"gear nip Z {fz(Z_GEAR)}")
            pl("Guilder_A", "Guidler", (-12.0, 80.0), "L")
            left.append(item("Bowden tube, fully inserted", (X(-1.5), Y(BOWDEN_Z + 4.0)),
                             sub=[f"seat Z {fz(BOWDEN_Z, 1)} (body shoulder)", "approximate, not in the CAD"]))
        if label_parts_right:
            if setup["body"] in ("dual", "single"):
                pl("5.5mmBall (1)", "tool_start switch ball", (2.75, 99.12), "R", sub=f"trigger at ball center, Z {fz(Z_START)}")
            if setup["body"] == "dual":
                pl("5.5mmBall (1)001", "tool_end switch ball", (2.75, 76.19), "R", sub=f"trigger at ball center, Z {fz(Z_END)}")
            pl("Drive_Gear", "Drive gear", (5.2, 83.2), "R")
    # place and draw columns
    cols = []
    if left:
        place_column(left, wy0, wy1); cols.append(("L", left))
    if right:
        place_column(right, wy0, wy1); cols.append(("R", right))
    for side, items in cols:
        for k, it in enumerate(items):
            bx0 = (lcol_x - it["w"]) if side == "L" else rcol_x
            r = (bx0, it["y"], bx0 + it["w"], it["y"] + it["h"])
            oid = f"{pid}{side}{k}"
            it["rect"] = r; it["oid"] = oid
            if side == "L": assert r[0] >= lcol_x - lcol_w, f"{oid}: label wider than the left column ({it['lines']}, {it['w']:.0f})"
            else: assert r[2] <= rcol_x + rcol_w, f"{oid}: label wider than the right column ({it['lines']})"
            fig.boxes.append((r, oid, it["kind"]))
            if it["target"] is not None:
                ax = r[2] if side == "L" else r[0]; ay = r[1] + (FS + 2) / 2 + 2.5
                tx, ty = it["target"]
                fig.leaders.append(((ax, ay), (tx, ty), oid))
                fig.add(f'<line x1="{ax:.2f}" y1="{ay:.2f}" x2="{tx:.2f}" y2="{ty:.2f}" stroke="{LEADER_COL}" stroke-width="{LEADER_W}"/>'
                        f'<circle cx="{tx:.2f}" cy="{ty:.2f}" r="1.6" fill="{INK}"/>')
            fig.add(f'<rect x="{r[0]:.2f}" y="{r[1]:.2f}" width="{it["w"]:.2f}" height="{it["h"]:.2f}" fill="#ffffff" fill-opacity="0.92"/>')
            anchor = "end" if side == "L" else "start"; tx = (r[2] - 4) if side == "L" else (r[0] + 4)
            for j, line in enumerate(it["lines"]):
                wt = "700" if (it.get("bold") and j == 0) else "400"
                col = (STALL_COL if it.get("stall") else INK) if j == 0 else MUTED
                fig.add(f'<text x="{tx:.2f}" y="{r[1] + 2.5 + (j + 1) * (FS + 2) - 3:.2f}" font-family="{FONT}" font-size="{FS}" '
                        f'font-weight="{wt}" fill="{col}" text-anchor="{anchor}">{esc(line)}</text>')

def text_block(fig, x, y, lines, fs, weight="400", col=INK, anchor="start", oid="t", kind="text"):
    h = 0
    for j, line in enumerate(lines):
        fig.add(f'<text x="{x:.2f}" y="{y + (j + 1) * fs * 1.25 - fs * 0.25:.2f}" font-family="{FONT}" font-size="{fs}" font-weight="{weight}" '
                f'fill="{col}" text-anchor="{anchor}">{esc(line)}</text>')
        h += fs * 1.25
    w = max(text_w(l, fs) for l in lines)
    x0 = x - w if anchor == "end" else (x - w / 2 if anchor == "middle" else x)
    fig.boxes.append(((x0, y, x0 + w, y + h), oid, kind)); return h

CAPTION = "FilamATrix CW2 + Rapido V2 UHF, afc-xray CAD. Retract 20, pushback 10, slicer toolchange retract 0. Model prediction."

def build(setup_key):
    setup = SETUPS[setup_key]
    parts, opens = load_setup_parts(setup["body"])
    # every ball or switch drawn must belong to a sensor this setup has; nothing is drawn for one it lacks
    for n, m, l in parts:
        if re.search(r"5\.5mmBall|Omron-D2F|M2x10 STS", n):
            which = "start" if "FilamentSensor (1)/" in n or re.search(r"STS v00[34]$", n) else "end"
            assert which in setup["sensors"], f"{setup_key}: {n} drawn but sensor '{which}' is not fitted"
    for which in setup["sensors"]:
        assert any(re.search(r"5\.5mmBall", n) and (("FilamentSensor (1)/" in n) == (which == "start")) for n, m, l in parts), \
            f"{setup_key}: sensor '{which}' fitted but its ball is missing"
    global XC, BOWDEN_Z
    # afc-xray seats the dual-switch stub at Z 105.8; other bodies are offset by their shoulder's measured difference
    setup["seat_raw"] = bowden_seat(setup["body"])
    BOWDEN_Z = setup["seat"] = round(105.8 + setup["seat_raw"] - bowden_seat("dual"), 2)
    XC = XC_BY_SENSORS.get(tuple(setup["sensors"])) or _pchip(_ctrl_for(setup["sensors"], BOWDEN_Z))
    fig = Fig()
    M = 24; RULER_W = 46; LCOL = 250; RCOL = 262; GUT = 22
    top = 96
    panel_w = WIN_W + 34 + RCOL
    W = M + RULER_W + LCOL + 3 * panel_w + 2 * GUT + M
    title_h = 44
    oy = top + title_h
    legend_y = oy + WIN_H + 22
    H = legend_y + 118
    # title
    text_block(fig, M, 16, [f"Where the filament sits for AFC tool_stn: {setup['title']}"], 21, "700", oid="title")
    sub = {"dual": "The load stops 30 mm past tool_start (three 10 mm steps until tool_end triggers); tool_stn then pushes on from there.",
           "ramming": "The load stops where the tip stalls at the extruder gears; tool_stn then pushes on from there.",
           "single": "The load stops when tool_start triggers; tool_stn then pushes on from there."}[setup_key]
    text_block(fig, M, 46, [sub, "A = new filament just touching the leftover remnant. B = hotend full, the remnant's bottom at the nozzle orifice."],
               14, "400", MUTED, oid="sub")
    # Z ruler (shared by all panels)
    rx = M + RULER_W - 8
    fig.add(f'<line x1="{rx}" y1="{oy:.2f}" x2="{rx}" y2="{oy + WIN_H:.2f}" stroke="{MUTED}" stroke-width="1"/>')
    for zd in range(0, 121, 10):
        z = zd - ZO
        if not (ZMIN <= z <= ZMAX): continue
        y = oy + (ZMAX - z) * S
        fig.add(f'<line x1="{rx - 5}" y1="{y:.2f}" x2="{rx}" y2="{y:.2f}" stroke="{MUTED}" stroke-width="1"/>')
        if zd % 20 == 0:
            fig.add(f'<text x="{rx - 8}" y="{y + 4:.2f}" font-family="{FONT}" font-size="11" fill="{MUTED}" text-anchor="end">{zd}</text>')
            fig.boxes.append(((rx - 8 - text_w(str(zd), 11), y - 7, rx - 8, y + 5), f"tick{zd}", "tick"))
    text_block(fig, M - 4, oy - 34, ["Z, mm", "from nozzle face"], 11, "700", MUTED, oid="zlab")
    # panels
    titles = {"cut": ["After the cut, before the load"],
              "A": ["A: new tip touching the remnant", f"tool_stn {setup['A']:g} mm"],
              "B": ["B: hotend full, verge of extruding", f"tool_stn {setup['B']:g} mm*"]}
    x = M + RULER_W + LCOL
    for k, st in enumerate(("cut", "A", "B")):
        ox = x + k * (panel_w + GUT)
        text_block(fig, ox, top, titles[st][:1], 15.5, "700", oid=f"pt{k}")
        if len(titles[st]) > 1: text_block(fig, ox, top + 20, titles[st][1:], 14, "700", "#14532d", oid=f"pt{k}b")
        draw_panel(fig, None, ox, oy, parts, st, setup, label_parts_left=(k == 0), label_parts_right=(k == 0),
                   lcol_x=ox - 18, rcol_x=ox + WIN_W + 34, pid=f"p{k}", lcol_w=LCOL - 18, rcol_w=RCOL - 8)
    # legend
    ly = legend_y; lx = M + RULER_W
    sw = []
    sw.append(("fill", FIL_OLD, FIL_OLD_EDGE, "Previous filament (remnant), drawn as a solid column"))
    sw.append(("fill", FIL_NEW, FIL_NEW_EDGE, "New filament"))
    sw.append(("dash", FIL_OLD, None, "Empty bore below the remnant"))
    if setup_key == "ramming": sw.append(("stall", None, None, "Computed ramming tip stall (gears at the guidler stop)"))
    used = []
    for n, m, l in parts:
        if m not in used: used.append(m)
    used.append("ptfe")
    for m in ["printed", "accent", "steel", "brass", "uhf", "copper", "alu", "hbreak", "blade", "sock", "ptfe", "switch"]:
        if m in used: sw.append(("pat", m, None, MAT[m][3] + " (cut face)"))
    per_col = 4; colx = [lx]
    for c in range((len(sw) + per_col - 1) // per_col):
        colx.append(colx[-1] + 30 + max(text_w(t[3], 12) for t in sw[c * per_col:(c + 1) * per_col]) + 26)
    for i, (kind, a, b, txt) in enumerate(sw):
        cx = colx[i // per_col]; cy = ly + (i % per_col) * 21
        if kind == "fill": fig.add(f'<rect x="{cx}" y="{cy}" width="22" height="13" fill="{a}" stroke="{b}" stroke-width="1"/>')
        elif kind == "stall": fig.add(f'<line x1="{cx}" y1="{cy + 6.5}" x2="{cx + 22}" y2="{cy + 6.5}" stroke="{STALL_COL}" stroke-width="2.4"/>')
        elif kind == "dash": fig.add(f'<rect x="{cx}" y="{cy}" width="22" height="13" fill="#ffffff" stroke="{a}" stroke-width="1.1" stroke-dasharray="3 2"/>')
        else: fig.add(f'<rect x="{cx}" y="{cy}" width="22" height="13" fill="url(#h_{a})" stroke="#2b2f36" stroke-width="1"/>')
        text_block(fig, cx + 30, cy - 2, [txt], 12, "400", INK, oid=f"lg{i}", kind="legend")
    cap_y = ly + per_col * 21 + 8
    text_block(fig, lx, cap_y, [CAPTION + " Z is measured from the nozzle face. Switch triggers taken at ball centers. Section plane through the filament axis."],
               12, "400", MUTED, oid="cap")
    text_block(fig, lx, cap_y + 18, [FOOTNOTE[setup_key]], 12.5, "700", INK, oid="foot")
    H = cap_y + 48
    # ------------------------------------------------ labeling rule checks (hard assertions)
    callouts = [b for b in fig.boxes]
    nchk = dict(box_vs_data=0, box_vs_leader=0, box_vs_box=0, leader_vs_leader=0)
    for r, oid, kind in callouts:
        for poly in fig.data:
            nchk["box_vs_data"] += 1
            if rect_hits_poly(r, poly):
                xs=[q[0] for q in poly]; ys=[q[1] for q in poly]
                raise AssertionError(f"{setup_key}: callout {oid} ({kind}) {[round(v) for v in r]} overlaps in-scope data bbox {round(min(xs)),round(min(ys)),round(max(xs)),round(max(ys))}")
        for a, b, lo in fig.leaders:
            if lo == oid: continue
            nchk["box_vs_leader"] += 1
            assert not seg_hits_rect(a, b, r), f"{setup_key}: callout {oid} covers leader of {lo}"
    for i in range(len(callouts)):
        for j in range(i + 1, len(callouts)):
            nchk["box_vs_box"] += 1
            assert not rects_overlap(callouts[i][0], callouts[j][0]), f"{setup_key}: boxes {callouts[i][1]} and {callouts[j][1]} overlap"
    for i in range(len(fig.leaders)):
        for j in range(i + 1, len(fig.leaders)):
            a, b, _ = fig.leaders[i]; c, d, _ = fig.leaders[j]
            nchk["leader_vs_leader"] += 1
            assert not seg_inter(a, b, c, d), f"{setup_key}: leaders {fig.leaders[i][2]} and {fig.leaders[j][2]} cross"
    for r, oid, kind in callouts:
        assert 0 <= r[0] and r[2] <= W and 0 <= r[1] and r[3] <= H, f"{setup_key}: {oid} outside the canvas"
    # ------------------------------------------------ fit check: does the drawn filament (1.75 mm, bore-limited) cut into any
    # sectioned part other than the gears (whose teeth bite) and the balls? Reported, not asserted.
    hits = {}
    z = ZMIN + 0.5
    while z < ZMAX - 0.5:
        for side in (-1, 1):
            px = XC(z) + side * (fil_w(z) / 2 - 0.05)
            for n, m, loops in parts:
                if re.search(r"Drive_Gear|Idler_Gear|5\.5mmBall", n): continue
                if pip_evenodd((px, z), loops): hits.setdefault(n.split("/")[-1], []).append(round(z, 1))
        z += 0.1
    z = BOWDEN_Z
    while z < ZMAX:
        for side in (-1, 1):
            if abs(XC(z) + side * fil_w(z) / 2) > TUBE_RI + 1e-9: hits.setdefault("PTFE bowden tube (drawn)", []).append(round(z, 1))
        z += 0.1
    gear_top = max(p[1] for n, m, l in parts if re.search(r"Drive_Gear|Idler_Gear", n) for lp in l for p in lp)
    if BOWDEN_Z <= gear_top: hits.setdefault("PTFE tube reaches the gears", []).append(BOWDEN_Z)
    fit = {k: (min(v), max(v), len(v)) for k, v in hits.items()}
    # ------------------------------------------------ write
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W:.0f}" height="{H:.0f}" viewBox="0 0 {W:.0f} {H:.0f}">',
           "<defs>", pattern_defs(),
           f'<marker id="arr" viewBox="0 0 10 10" refX="5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
           f'<path d="M0,1 L10,5 L0,9 z" fill="{INK}"/></marker>', "</defs>",
           f'<rect x="0" y="0" width="{W:.0f}" height="{H:.0f}" fill="#ffffff"/>'] + fig.el + ["</svg>"]
    # the images must not mention the park pad or silicone pad anywhere (labels, caption, footnote, legend)
    _txt = " ".join(re.findall(r"<text[^>]*>([^<]*)</text>", "\n".join(svg)))
    assert not re.search(r"\bpads?\b", _txt, re.I), f"{setup_key}: image text mentions a pad"
    path = os.path.join(ARGS.out, f"tool_stn_{setup_key}.svg")
    open(path, "w").write("\n".join(svg))
    return path, nchk, opens, fit, len(fig.boxes), len(fig.leaders)

if __name__ == "__main__":
    print(f"ramming stall (tooth-tip envelope, guidler at its stop = CAD gear position): drawing Z {STALL_Z}, nozzle-face Z {fz(STALL_Z)}, {STALL_Z - Z_GEAR:.2f} mm above the nip")
    print(f"nozzle face (min Z of nozzle mesh, hotends.json 98): {NOZZLE_FACE:.4f} in the drawing frame; displayed Z = drawing Z + {ZO}")
    for key in ("dual", "ramming", "single"):
        path, nchk, opens, fit, nb, nl = build(key)
        print(f"{key}: {path}  bowden seat Z {fz(SETUPS[key]['seat'], 1)} from nozzle face (drawing frame {SETUPS[key]['seat']}, scan {SETUPS[key]['seat_raw']}), callouts {nb}, leaders {nl}, checks {nchk}")
        if opens: print("  open section chains (not filled):", opens)
        print("  filament edge inside a part section (zmin, zmax, samples):", fit or "none")
        if not ARGS.svg_only:
            png = path[:-4] + ".png"
            subprocess.run([ARGS.inkscape, "--export-type=png", "--export-width=%d" % ARGS.width, "--export-background=#ffffff",
                            "--export-background-opacity=1", f"--export-filename={png}", path], check=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            out = png
            if ARGS.format == "webp":
                out = path[:-4] + ".webp"
                subprocess.run([ARGS.cwebp, "-quiet", "-lossless", "-z", "9", "-metadata", "none", png, "-o", out],
                               check=True)
                os.remove(png)
            print("  ", out)
