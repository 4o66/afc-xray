# Guidler stop and ramming stall analysis for the FilamATrix CW2 (stdlib only). Reuses tool_stn_cutaways.py (same folder).
# 1. Spur-tooth mesh: tightest idler-to-drive center distance at which some idler phase clears the drive gear's teeth.
# 2. Printed or other contacts as the guidler (with its idler gear) swings in about its pivot bolt.
# 3. Where a 1.75 mm filament tip first touches both gears' tooth tips, and how that moves with center distance.
# Usage: python3 tools/guidler_stop.py [--afc-xray PATH]
import sys, os, math
_src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tool_stn_cutaways.py')).read().split('if __name__ == "__main__":')[0]
sys.argv = [sys.argv[0], '--no-png'] + sys.argv[1:]; g = {'__file__': os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tool_stn_cutaways.py')}; exec(_src.replace('os.makedirs(ARGS.out, exist_ok=True)', ''), g)
NPZ, N = g['NPZ_FULL'], g['NAMES_FULL']

# ---------------- 1. spur mesh
import math
sec = g['section']; pip = g['pip']; seg_inter = g['seg_inter']
CD = (4.675, 86.31); CI = (-3.825, 86.31)
def outer_loop(i, y, c):
    V, F = NPZ.part(i); L, O = sec(V, F, y)
    return max(L, key=lambda l: max(math.hypot(p[0]-c[0], p[1]-c[1]) for p in l))
yy = 8.5
D = [(p[0]-CD[0], p[1]-CD[1]) for p in outer_loop(108, yy, CD)]
I = [(p[0]-CI[0], p[1]-CI[1]) for p in outer_loop(116, yy, CI)]
# tooth count from radius peaks
def teeth(P):
    a = sorted((math.atan2(p[1], p[0]), math.hypot(*p)) for p in P)
    rmax = max(r for _, r in a); rmin = min(r for _, r in a); mid = (rmax + rmin) / 2
    n = 0; prev = a[-1][1] > mid
    for _, r in a:
        cur = r > mid
        if cur and not prev: n += 1
        prev = cur
    return n
print("teeth drive", teeth(D), "idler", teeth(I), "pts", len(D), len(I))
def rot(P, th, dx=0, dy=0):
    c, s = math.cos(th), math.sin(th); return [(c*x - s*y + dx, s*x + c*y + dy) for x, y in P]
def near_edges(P, xlo, xhi):
    return [(P[i-1], P[i]) for i in range(len(P)) if xlo <= P[i][0] <= xhi or xlo <= P[i-1][0] <= xhi]
DE = near_edges(D, -4.9, -3.4)
def overlap(B):
    BE = near_edges(B, -4.9, -3.4)
    for a, b in DE:
        for c, d in BE:
            if seg_inter(a, b, c, d): return True
    return False
# idler placed at (-C, 0) relative to drive center; drive fixed phase, idler phase phi
nt = teeth(I); pitch = 2*math.pi/nt
def ok(C, nphi=120):
    for k in range(nphi):
        phi = k * pitch / nphi
        B = rot(I, phi, -C, 0)
        if not overlap(B): return phi
    return None
print("CAD C=8.50 free phase:", ok(8.50))
for C in [8.48, 8.46, 8.44, 8.42, 8.40, 8.38, 8.36, 8.35, 8.34]:
    print(C, ok(C))
for C in [8.51, 8.52, 8.54, 8.56, 8.60, 8.65, 8.7, 8.8]:
    print(C, ok(C, 240))
# overlap depth at CAD phase (phi=0 as modeled)
B = rot(I, 0, -8.5, 0)
print("CAD phase overlap at 8.50:", overlap(B))
lo, hi = 8.49, 8.52
for _ in range(10):
    mid = (lo + hi) / 2
    if ok(mid, 480) is None: lo = mid
    else: hi = mid
print(f"spur mesh: tightest center distance with a free phase = {hi:.4f} (no free phase at {lo:.4f})")

# ---------------- 2. guidler swing contacts
import math
sec = g['section']; seg_inter = g['seg_inter']
PIV = (-5.40, 73.16); CI = (-3.825, 86.31); CD = (4.675, 86.31)
def rotp(p, th):
    dx, dz = p[0]-PIV[0], p[1]-PIV[1]; c, s = math.cos(th), math.sin(th)
    return (PIV[0] + dx*c - dz*s, PIV[1] + dx*s + dz*c)
# idler center vs angle; closing = negative th (moves the idler toward +X)
for deg in (0, -0.1, -0.25, -0.5, -1.0):
    c = rotp(CI, math.radians(deg)); print(f"th {deg:+.2f} deg idler center ({c[0]:.3f},{c[1]:.3f}) C {math.hypot(c[0]-CD[0], c[1]-CD[1]):.4f}")
# moving: guidler A, B, idler gear assembly, M3x6 FHCS002, insert 003/008, M3x16 SHCS001 (afc-xray's guid group)
MOV = [73, 74, 98, 85, 88, 93]
FIX = {"Main_Body_No_Switch": ("bod", 0), "Main_Body_Dual_Switch": ("full", 71), "Main_Body_One_Switch v1": ("bod", 1), "Motor_Plate": ("full", 70)}
def loops(npz, i, y):
    V, F = npz.part(i); L, O = sec(V, F, y); return L
def edges(L): return [(l[k-1], l[k]) for l in L for k in range(len(l))]
def bbox(E):
    xs = [p[0] for e in E for p in e]; zs = [p[1] for e in E for p in e]; return min(xs), max(xs), min(zs), max(zs)

ys = [y * 0.5 + 0.05 for y in range(-16, 32)]
FIXP = [("Main_Body_No_Switch", g['NPZ_BOD'], 0), ("Motor_Plate", NPZ, 70)]
fixE = {nm: {y: edges(loops(npz, i, y)) for y in ys} for nm, npz, i in FIXP}
def hit(i, nm, th):
    for y in ys:
        M = [(rotp(a, th), rotp(b, th)) for a, b in movE[i][y]]; Fx = fixE[nm][y]
        if not M or not Fx: continue
        bm, bf = bbox(M), bbox(Fx)
        if bm[1] < bf[0] or bf[1] < bm[0] or bm[3] < bf[2] or bf[3] < bm[2]: continue
        Fx2 = [e for e in Fx if max(e[0][0], e[1][0]) >= bm[0] and min(e[0][0], e[1][0]) <= bm[1] and max(e[0][1], e[1][1]) >= bm[2] and min(e[0][1], e[1][1]) <= bm[3]]
        for a, b in M:
            for c, d in Fx2:
                if seg_inter(a, b, c, d): return (y, a, c)
    return None
movE = {i: {y: edges(loops(NPZ, i, y)) for y in ys} for i in MOV + [116, 115]}
for i in MOV + [116, 115]:
    for nm, npz, j in FIXP:
        h0 = hit(i, nm, 0.0)
        if h0: print(N[i].split('/')[-1], "x", nm, ": already overlapping in the CAD at y", h0[0], "(pre-existing, not a stop)"); continue
        first = None
        for k in range(1, 81):
            th = -math.radians(0.05 * k)
            h = hit(i, nm, th)
            if h: first = (0.05 * k, h); break
        print(N[i].split('/')[-1], "x", nm, ": first contact closing at", (f"-{first[0]:.2f} deg, y {first[1][0]}, near ({first[1][1][0]:.2f},{first[1][1][1]:.2f})" if first else "none within 4 deg"))

# ---------------- 3. stall
import math
sec = g['section']
CD = (4.675, 86.31); CI = (-3.825, 86.31); ZO = g['ZO']
def env(i, c):
    V, F = NPZ.part(i); out = {}
    y = -1.8
    while y <= 1.4001:
        L, O = sec(V, F, y)
        lo = max(L, key=lambda l: max(math.hypot(p[0]-c[0], p[1]-c[1]) for p in l))
        rs = [math.hypot(p[0]-c[0], p[1]-c[1]) for p in lo]
        out[round(y, 3)] = (max(rs), min(rs)); y += 0.025
    return out
ED, EI = env(108, CD), env(116, CI)
print("tooth tip / root radius across the hob groove (Y = gear axis):")
for y in sorted(ED):
    if abs((y*1000) % 100) < 1e-6 or abs((y*1000) % 100 - 100) < 1e-6:
        print(f"y {y:+.2f}  drive tip {ED[y][0]:.3f} root {ED[y][1]:.3f}   idler tip {EI[y][0]:.3f} root {EI[y][1]:.3f}")
R = 0.875
def fits(Z, ci, cd, which, ys):
    # filament disc radius R centered (x0, ys); gears as solids of revolution with radius env(y) about their axes (along Y)
    lo = -1e9; hi = 1e9
    k = 0 if which == "tip" else 1
    n = 70
    for j in range(n + 1):
        yy = ys - R + 2 * R * j / n; w = math.sqrt(max(0.0, R*R - (yy - ys)**2))
        key = round(round(yy / 0.025) * 0.025, 3)
        if key not in ED: return None
        for (c, E, side) in ((ci, EI, "i"), (cd, ED, "d")):
            r = E[key][k]; dz = Z - c[1]
            if abs(dz) >= r: continue
            h = math.sqrt(r*r - dz*dz)
            if side == "i": lo = max(lo, c[0] + h + w)
            else: hi = min(hi, c[0] - h - w)
    return lo <= hi
def stall(ci, cd, which, ys):
    Z = 92.0
    while Z > 80.0:
        f = fits(Z, ci, cd, which, ys)
        if not f: return Z
        Z -= 0.005
    return None
for which in ("tip", "root"):
    for ys in (0.0, -0.1, -0.2, -0.3, -0.325):
        z = stall(CI, CD, which, ys)
        print(f"{which:4s} filament y {ys:+.3f}: first contact with both gears at drawing Z {z:.3f} = nozzle-face Z {z+ZO:.2f}, {z-86.31:+.2f} above the nip")
print("sensitivity (tooth tips, filament at Y 0) to the center distance:")
for dC in (0.0, -0.05, -0.1, -0.2, -0.3, -0.45):
    z = stall((CI[0] - dC, CI[1]), CD, "tip", 0.0); print(f"  C {8.5+dC:.2f}: {z-86.31:+.2f} above the nip (nozzle-face Z {z+ZO:.2f})")
