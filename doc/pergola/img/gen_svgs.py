"""Generate the pergola design-doc diagrams (doc/pergola/img/*.svg) from the slat geometry.

Usage (repo root): python3 -I doc/pergola/img/gen_svgs.py   (writes next to this script)
Every number and curve is computed here from the constants and formulas below, which mirror
packages/pergola.yaml (YAML wins). Keep them in sync: doc/pergola/notes.md, "Formula sync".
Baseline: w 22, d 20, t 3 cm, max_tilt 122, wall azimuth 204, SAFETY 5, LB_BUFFER 2, DB 5.
Side views: standing under the roof looking south (east left, west right).
"""
import math
import sys
from pathlib import Path

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent
W, D, T, MT, WALL, SAFETY, LB_BUF, DB = 22.0, 20.0, 3.0, 122.0, 204.0, 5.0, 2.0, 5.0
K = D / math.hypot(W, T)
BETA = math.degrees(math.atan(T / W))

# Palette: default categorical slots 1-3 (validated all-pairs) plus text inks.
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
SUN = "#f2a600"
INK, INK2, GRID, LIGHT = "#191919", "#666666", "#d9d9d9", "#fff4cc"
FONT = "font-family=\"-apple-system, 'Segoe UI', Helvetica, Arial, sans-serif\""


def moe(a):
    return a - BETA + math.degrees(math.asin(K * math.sin(math.radians(a))))


def mow(a):
    return a + BETA - math.degrees(math.asin(K * math.sin(math.radians(a))))


A_FLIP = max(a for a in range(1, 91) if moe(a) <= MT - SAFETY)
LB = math.floor(mow(A_FLIP) - LB_BUF)


def f(x):
    return f"{x:.1f}".rstrip("0").rstrip(".")


def svg(width, height, title, desc, body):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" {FONT} font-size="13" fill="{INK}">\n'
        f"<title>{title}</title>\n<desc>{desc}</desc>\n"
        "<defs>\n"
        f'  <marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{INK2}"/></marker>\n'
        f'  <marker id="sunarr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="{SUN}"/></marker>\n'
        f'  <pattern id="hatch" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="8" stroke="{GRID}" stroke-width="3"/></pattern>\n'
        "</defs>\n"
        f'<rect width="{width}" height="{height}" fill="#ffffff"/>\n'
        f"{body}</svg>\n"
    )


def text(x, y, s, size=13, anchor="start", color=INK, weight="normal", italic=False):
    st = ' font-style="italic"' if italic else ""
    return (f'<text x="{f(x)}" y="{f(y)}" font-size="{size}" text-anchor="{anchor}" '
            f'fill="{color}" font-weight="{weight}"{st}>{s}</text>\n')


def line(x1, y1, x2, y2, color=INK2, w=1.5, dash=None, marker=None, start_marker=None):
    ds = f' stroke-dasharray="{dash}"' if dash else ""
    me = f' marker-end="url(#{marker})"' if marker else ""
    ms = f' marker-start="url(#{start_marker})"' if start_marker else ""
    return (f'<line x1="{f(x1)}" y1="{f(y1)}" x2="{f(x2)}" y2="{f(y2)}" stroke="{color}" '
            f'stroke-width="{w}"{ds}{me}{ms}/>\n')


def poly(points, fill="none", stroke="none", w=1.5, closed=True, dash=None):
    tag = "polygon" if closed else "polyline"
    pts = " ".join(f"{f(x)},{f(y)}" for x, y in points)
    ds = f' stroke-dasharray="{dash}"' if dash else ""
    return (f'<{tag} points="{pts}" fill="{fill}" stroke="{stroke}" stroke-width="{w}" '
            f'stroke-linejoin="round"{ds}/>\n')


def arc(cx, cy, r, a0, a1, color=INK2, w=1.2, marker=None, mirror=False):
    """Arc from math angle a0 to a1 (degrees, y up). mirror=True: angle measured from the
    LEFT (east) horizon, i.e. a side view with west on the right."""
    m = -1 if mirror else 1
    x0, y0 = cx + m * r * math.cos(math.radians(a0)), cy - r * math.sin(math.radians(a0))
    x1, y1 = cx + m * r * math.cos(math.radians(a1)), cy - r * math.sin(math.radians(a1))
    large = 1 if abs(a1 - a0) > 180 else 0
    sweep = (0 if a1 > a0 else 1) ^ (1 if mirror else 0)
    me = f' marker-end="url(#{marker})"' if marker else ""
    return (f'<path d="M{f(x0)},{f(y0)} A{f(r)},{f(r)} 0 {large} {sweep} {f(x1)},{f(y1)}" '
            f'fill="none" stroke="{color}" stroke-width="{w}"{me}/>\n')


def slat(cx, cy, theta, s, front=BLUE, back=ORANGE, body="#eef3fa"):
    """Slat cross-section w × t around pivot (cx, cy), screen y down, scale s px/cm.

    Front face = the face on top when flat (blue), back face = bottom when flat (orange)."""
    tr = math.radians(theta)
    # Side view with east on the LEFT and west on the RIGHT: world x (east) is flipped on screen.
    ux, uy = -math.cos(tr), -math.sin(tr)  # long axis on screen
    vx, vy = math.sin(tr), -math.cos(tr)  # front-face normal on screen (up-west at 45 deg)
    hw, ht = W / 2 * s, T / 2 * s
    c = [(cx + sw * hw * ux + st * ht * vx, cy + sw * hw * uy + st * ht * vy)
         for sw, st in ((-1, 1), (1, 1), (1, -1), (-1, -1))]
    out = poly(c, fill=body, stroke=INK2, w=0.8)
    out += line(*c[0], *c[1], color=front, w=3)
    out += line(*c[2], *c[3], color=back, w=3)
    out += f'<circle cx="{f(cx)}" cy="{f(cy)}" r="2.2" fill="{INK}"/>\n'
    return out


def slat_corners(px, theta):
    """Corners of a slat (cm, y up) with pivot at (px, 0)."""
    tr = math.radians(theta)
    ux, uy, vx, vy = math.cos(tr), math.sin(tr), -math.sin(tr), math.cos(tr)
    return [(px + sw * W / 2 * ux + st * T / 2 * vx, sw * W / 2 * uy + st * T / 2 * vy)
            for sw, st in ((-1, 1), (1, 1), (1, -1), (-1, -1))]


VIEWNOTE = "View: standing under the roof looking south (along the pivot axis, toward wall_azimuth 204°): east on the left, west on the right."


# Slat profile (cm; x grows toward WEST = screen right, y up, pivot at (0, PT/2)), device SBP-30.
# Measured: hook leg (east end, U open down) 2.75 cm, resting on the neighbour's U floor;
# U leg (west end, U open up, rain drain) 3.25 cm. Not measured, drawn: wall, U width, and the
# overall thickness PT (the U leg tip just meets the hook flange underside).
HOOK_LEG, U_LEG, WALLT, GW = 2.75, 3.25, 0.2, 4.0
PT = U_LEG + WALLT
FLOOR = PT - HOOK_LEG  # top of the U floor = where the hook leg rests
OVERLAP = U_LEG - FLOOR  # vertical leg overlap in the closed joint (t_eff for mow, PG-4.2)
HE = W / 2
GB = HE - GW
PROFILE = [(-GB, 0), (-GB, PT - WALLT), (-HE + WALLT, PT - WALLT), (-HE + WALLT, FLOOR), (-HE, FLOOR),
           (-HE, PT), (GB, PT), (GB, FLOOR), (HE - WALLT, FLOOR), (HE - WALLT, U_LEG), (HE, U_LEG), (HE, 0)]
BODY, BODY2 = "#dce8f8", "#fde3d3"


def prof_pts(px, py, sc, off=0.0, ymap=None):
    """Screen polygon of the profile with pivot at screen (px, py); off = pivot shift in cm."""
    return [(px + (x + off) * sc, py - (y - PT / 2) * sc) for x, y in PROFILE]


def profile(px, py, sc, fill=BODY, off=0.0):
    out = poly(prof_pts(px, py, sc, off), fill=fill, stroke=INK2, w=1)
    ty, by = py - PT / 2 * sc, py + PT / 2 * sc
    out += line(px + (-HE + off) * sc, ty, px + (GB + off) * sc, ty, BLUE, 3)
    out += line(px + (-GB + off) * sc, by, px + (HE + off) * sc, by, ORANGE, 3)
    return out


def num(x, y, n):
    return (f'<circle cx="{f(x)}" cy="{f(y)}" r="8" fill="#ffffff" stroke="{INK}" stroke-width="1"/>\n'
            + text(x, y + 4, str(n), 11, "middle", INK, "bold"))


def geometry():
    b = text(24, 34, "Pergola slat geometry and the shared angle line", 18, weight="bold")
    b += text(24, 54, "doc/pergola/design.md PG-3.1, PG-3.2 · all angles in the plane perpendicular to the slat pivot axis", 12, color=INK2)
    b += text(24, 72, VIEWNOTE, 11, color=INK2)
    # Panel A: one real slat profile inside its bounding rectangle.
    s = 20
    x0, y0 = 50, 150
    wpx, tpx = W * s, T * s
    px, py = x0 + wpx / 2, y0 + tpx / 2
    b += text(24, 100, "A · One slat (cross-section, flat) and its bounding rectangle", 14, weight="bold")
    b += profile(px, py, s)
    b += poly([(x0, y0), (x0 + wpx, y0), (x0 + wpx, y0 + tpx), (x0, y0 + tpx)], stroke=INK2, w=1, dash="5 3")
    b += f'<circle cx="{f(px)}" cy="{f(py)}" r="2.6" fill="{INK}"/>\n'
    b += text(px + 8, py + 4, "pivot", 10, "start", INK2)
    b += line(x0, y0 + tpx, x0 + wpx, y0, INK2, 1, dash="2 3")
    # hook (east end, left) and gutter (west end, right) labels
    b += text(x0, y0 - 26, "hook: U open down (east end)", 12)
    b += line(px - 9 * s, y0 - 22, px - 9 * s, y0 - 2, INK2, 0.8)
    b += text(x0 + wpx, y0 - 26, "gutter: U open up = rain drain (west end)", 12, "end")
    b += line(px + 8.8 * s, y0 - 22, px + 8.8 * s, y0 + 8, INK2, 0.8)
    # beta, diagonal
    b += arc(x0, y0 + tpx, 70, 0, BETA, INK, 1.6)
    b += line(x0 + 66, y0 + tpx - 8, x0 + 90, y0 + tpx + 26, INK2, 0.8)
    b += text(x0 + 94, y0 + tpx + 32, f"β = atan(t/w) = {BETA:.2f}°  (between face and diagonal)", 12, weight="bold")
    b += line(x0 + wpx, y0, x0 + wpx + 16, y0 - 8, INK2, 0.8)
    b += text(x0 + wpx + 20, y0 - 5, f"diagonal √(w²+t²) = {f(math.hypot(W, T))} cm", 11, "start", INK2)
    # bounding rectangle label, t dimension
    b += text(x0 + wpx + 22, y0 + tpx + 22, "dashed: w × t rectangle", 11, color=INK2)
    b += text(x0 + wpx + 22, y0 + tpx + 36, "(used by the formulas)", 11, color=INK2)
    b += line(x0 + wpx + 12, y0, x0 + wpx + 12, y0 + tpx, INK2, 1, marker="arr", start_marker="arr")
    b += text(x0 + wpx + 22, y0 + tpx / 2 + 4, f"t = {f(T)} cm", 12)
    b += text(x0 + wpx + 22, y0 + tpx / 2 + 19, "(…_slat_thickness)", 11, color=INK2)
    yw = y0 + tpx + 62
    b += line(x0, y0 + tpx + 4, x0, yw + 4, GRID, 1) + line(x0 + wpx, y0 + tpx + 4, x0 + wpx, yw + 4, GRID, 1)
    b += line(x0, yw, x0 + wpx, yw, INK2, 1, marker="arr", start_marker="arr")
    b += text(x0 + wpx / 2, yw + 17, f"w = {f(W)} cm end to end (…_slat_width)", 12, "middle")
    b += line(x0, yw + 38, x0 + 26, yw + 38, BLUE, 3) + text(x0 + 32, yw + 42, "front face (top when flat)", 12)
    b += line(x0 + 210, yw + 38, x0 + 236, yw + 38, ORANGE, 3) + text(x0 + 242, yw + 42, "back face", 12)
    b += text(x0, yw + 62, f"Measured legs (device SBP-30): hook {HOOK_LEG:.2f} cm, U {U_LEG:.2f} cm. Drawn, not measured: wall {WALLT:.1f} cm,", 11, color=INK2)
    b += text(x0, yw + 77, f"U {f(GW)} cm wide, overall ≈ {PT:.2f} cm. The dashed w × t rectangle is the thickness helper (t = {f(T)} cm).", 11, color=INK2)
    # Panel B: closed row of three interlocked slats.
    pyb = 470
    b += text(24, 392, "B · Slat row closed (θ = 0°): pivots in one plane, ends interlock", 14, weight="bold")
    s2 = 10
    xp = [140, 140 + D * s2, 140 + 2 * D * s2]
    b += line(xp[0] - 130, pyb, xp[2] + 130, pyb, INK2, 0.8, dash="6 4")
    b += text(xp[0] - 130, pyb - 20, "pivot plane", 10, color=INK2)
    for i, x in enumerate(xp):
        b += profile(x, pyb, s2, BODY if i % 2 == 0 else BODY2)
        b += f'<circle cx="{f(x)}" cy="{f(pyb)}" r="2.4" fill="{INK}"/>\n'
    for i in (0, 1):
        cxj = xp[i] + (GB + 1.0) * s2
        b += text(cxj, pyb - 38, "rain drain channel", 11, "middle", INK2)
        b += line(cxj, pyb - 33, cxj, pyb - 14, INK2, 0.8, marker="arr")
    b += poly([(xp[0] + 5 * s2, pyb - 26), (xp[0] + 15 * s2, pyb - 26), (xp[0] + 15 * s2, pyb + 26), (xp[0] + 5 * s2, pyb + 26)], stroke=INK2, w=1, dash="1 3")
    b += text(xp[0] + 5 * s2, pyb + 40, "dotted: enlarged in B2", 10, color=INK2)
    b += line(xp[0], pyb + 54, xp[1], pyb + 54, INK2, 1, marker="arr", start_marker="arr")
    b += line(xp[0], pyb + 4, xp[0], pyb + 58, GRID, 1) + line(xp[1], pyb + 4, xp[1], pyb + 58, GRID, 1)
    b += text((xp[0] + xp[1]) / 2, pyb + 70, f"d = {f(D)} cm (…_slat_pivot_spacing)", 12, "middle")
    b += line(xp[1] - HE * s2, pyb + 18, xp[1] - HE * s2, pyb + 90, GRID, 1) + line(xp[1] + HE * s2, pyb + 18, xp[1] + HE * s2, pyb + 90, GRID, 1)
    b += line(xp[1] - HE * s2, pyb + 86, xp[1] + HE * s2, pyb + 86, INK2, 1, marker="arr", start_marker="arr")
    b += text(xp[1] + HE * s2 + 8, pyb + 90, f"w = {f(W)} cm", 12)
    b += text(24, pyb + 118, f"Flat, level top and bottom; overlap per joint w − d = {f(W - D)} cm. Leg lengths measured, other sizes drawn.", 11, color=INK2)
    # Panel C: derived constants and inputs table.
    yc = 620
    b += text(24, yc, "C · Inputs and derived constants (baseline values)", 14, weight="bold")
    rows = [
        ("w, d, t", "input_number.pergola_slat_width, _pivot_spacing, _thickness", "22 / 20 / 3 cm"),
        ("max_tilt", "input_number.pergola_max_tilt_angle", "122°"),
        ("D_RATIO", "d / √(w² + t²)  (pivot spacing over slat diagonal)", f"{K:.3f}"),
        ("β", "atan(t / w)  (angle between face and diagonal)", f"{BETA:.2f}°"),
        ("SAFETY", "fixed: standard flip guard and lower-bound loop (moe ≤ max_tilt − 5)", "5°"),
        ("LB_BUFFER", "fixed: lower bound kept inside the shade limit", "2°"),
        ("DB", "input_number.pergola_deadband_angle (optimized buffer above moe)", "5°"),
    ]
    for i, (n, src, v) in enumerate(rows):
        y = yc + 26 + i * 21
        b += text(36, y, n, 12, weight="bold") + text(130, y, src, 12) + text(630, y, v, 12, "end")
    # Panel D: shared angle line with slat examples (east/0° left, west/180° right).
    cx, cy, r = 940, 300, 170
    b += text(700, 100, "D · One number line for sun and slat", 14, weight="bold")
    b += arc(cx, cy, r, 0, 180, GRID, 1.2, mirror=True)
    x122, y122 = cx - r * math.cos(math.radians(122)), cy - r * math.sin(math.radians(122))
    b += f'<path d="M{f(x122)},{f(y122)} A{r},{r} 0 0 1 {f(cx + r)},{f(cy)} L{cx},{cy} z" fill="url(#hatch)" stroke="none"/>\n'
    b += line(cx - r - 20, cy, cx + r + 20, cy, INK2, 1)
    for a in range(0, 181, 30):
        xa, ya = cx - r * math.cos(math.radians(a)), cy - r * math.sin(math.radians(a))
        xb, yb2 = cx - (r + 8) * math.cos(math.radians(a)), cy - (r + 8) * math.sin(math.radians(a))
        b += line(xa, ya, xb, yb2, INK2, 1)
        xt, yt = cx - (r + 22) * math.cos(math.radians(a)), cy - (r + 22) * math.sin(math.radians(a)) + 4
        b += text(xt, yt, f"{a}°", 11, "middle", INK2)
    b += text(cx - r - 24, cy + 22, "east horizon (0°)", 11, "start", INK2)
    b += text(cx + r + 24, cy + 22, "west horizon (180°)", 11, "end", INK2)
    b += text(cx + 30, cy - r - 18, "zenith", 11, "start", INK2)
    for th in (0, 45, 90, 122):
        rr = 104
        px_, py_ = cx - rr * math.cos(math.radians(th)), cy - rr * math.sin(math.radians(th))
        b += slat(px_, py_, th, 2.6)
        lx_, ly_ = cx - (rr - 42) * math.cos(math.radians(th)), cy - (rr - 42) * math.sin(math.radians(th)) + 4
        if th == 0:
            lx_, ly_ = px_, py_ - 14
        b += text(lx_, ly_, f"θ {th}°", 11, "middle")
    b += text(cx + 120, cy - 30, "unreachable", 11, "middle", INK2)
    b += text(cx + 120, cy - 16, "122°–180°", 11, "middle", INK2)
    # Sun ray example A = 60 (east side, left).
    a = 60
    sx, sy = cx - (r - 6) * math.cos(math.radians(a)), cy - (r - 6) * math.sin(math.radians(a))
    b += f'<circle cx="{f(sx)}" cy="{f(sy)}" r="9" fill="{SUN}"/>\n'
    b += text(sx - 14, sy - 6, "sun at A_eff", 11, "end", INK)
    yl = cy + 52
    lines = [
        ("A_eff", "sensor.pergola_effective_sun_angle: 0° east horizon, 90° zenith, 180° west (PG-4.1)"),
        ("θ", "slat angle, sensor.pergola_slat_angle: 0° flat, 90° vertical, max 122°"),
        ("", "one-way drive: at 45° the front face looks up-west, past 90° the back face looks east"),
        ("", "heating: θ = A_eff (parallel to the rays); cooling: θ near A_eff ± 90°"),
    ]
    for i, (n, s_) in enumerate(lines):
        b += text(700, yl + i * 19, n, 12, weight="bold") + text(748, yl + i * 19, s_, 12 if i != 2 else 11)
    b += text(700, yl + 80, "Slat icons are the bounding rectangle w × t (real profile: panels A, B).", 11, color=INK2)
    # Inset B2: enlarged joint.
    Z = 44
    wx, wy0, ww, wh = 700, 540, 440, 202
    b += text(700, 510, "B2 · Joint enlarged (dotted box in B): hook of the east slat nests in the gutter", 14, weight="bold")
    b += f'<clipPath id="win"><rect x="{wx}" y="{wy0}" width="{ww}" height="{wh}"/></clipPath>\n<g clip-path="url(#win)">\n'

    def X2(x):
        return wx + (x - 5) * Z

    def Y2(y):
        return wy0 + (3.9 - y) * Z
    for i, off in enumerate((0.0, D)):
        b += profile(X2(off), Y2(PT / 2), Z, BODY if i == 0 else BODY2)
    b += poly([(X2(9), Y2(FLOOR + 0.12)), (X2(9 + WALLT), Y2(FLOOR + 0.12)), (X2(9 + WALLT), Y2(FLOOR)), (X2(9), Y2(FLOOR))], fill=INK)
    b += '</g>\n'
    b += line(X2(14.3), Y2(FLOOR), X2(14.3), Y2(U_LEG), INK, 1.2, marker="arr", start_marker="arr")
    b += line(X2(9), Y2(FLOOR), X2(14.6), Y2(FLOOR), INK2, 0.8, dash="2 2") + line(X2(11), Y2(U_LEG), X2(14.6), Y2(U_LEG), INK2, 0.8, dash="2 2")
    b += text(X2(14.4), Y2((FLOOR + U_LEG) / 2) - 6, "leg overlap", 11, "end", INK, "bold")
    b += text(X2(14.4), Y2((FLOOR + U_LEG) / 2) + 9, f"≈ {OVERLAP:.2f} cm", 11, "end", INK, "bold")
    b += f'<rect x="{wx}" y="{wy0}" width="{ww}" height="{wh}" fill="none" stroke="{GRID}"/>\n'
    b += line(X2(9), Y2(3.1), X2(9), Y2(3.8), GRID, 1) + line(X2(11), Y2(3.1), X2(11), Y2(3.8), GRID, 1)
    b += line(X2(9), Y2(3.65), X2(11), Y2(3.65), INK2, 1, marker="arr", start_marker="arr")
    b += text(X2(9) - 8, Y2(3.65) + 4, f"overlap w − d = {f(W - D)} cm", 11, "end")
    b += num(X2(7.9), Y2(1.9), 1) + num(X2(9.2), Y2(0.7), 2) + num(X2(10.8), Y2(2.3), 3) + num(X2(12.3), Y2(3.55), 4)
    b += text(wx + 6, Y2(-0.4), "left slat: gutter end", 11, "start", INK2)
    b += text(wx + ww - 6, Y2(-0.4), "right slat: hook end", 11, "end", INK2)
    for i, s_ in enumerate(["open drain channel: stays uncovered, rain runs along the slat",
                            f"hook leg (east end of the right slat, {HOOK_LEG:.2f} cm) rests on the gutter floor (rubber seal)",
                            f"gutter leg (west end of the left slat, {U_LEG:.2f} cm) stands inside the hook",
                            "hook flange covers the rest of the gutter: legs overlap, no light path"]):
        yy = wy0 + wh + 24 + i * 20
        b += num(wx + 8, yy - 4, i + 1) + text(wx + 24, yy, s_, 12)
    return svg(1240, 840, "Pergola slat geometry and the shared angle line",
               "Real interlocking slat profile with its bounding rectangle w by t and the angle beta, the closed "
               "slat row with pivot spacing d and an enlarged joint, the input helpers and derived constants, and "
               "the 0 to 180 degree number line (east left, west right) shared by the effective sun angle and the "
               "slat angle.", b)


# ── 2. Effective sun angle (PG-4.1) ──────────────────────────────────────────────────────
def effective():
    b = text(24, 34, "Effective sun angle A_eff: the sun projected onto the slat plane", 18, weight="bold")
    b += text(24, 54, "doc/pergola/design.md PG-4.1 · sensor.pergola_effective_sun_angle · example: azimuth 150°, elevation 40°", 12, color=INK2)
    az, el = 150.0, 40.0
    dphi = az - WALL
    A = math.degrees(math.atan(math.tan(math.radians(el)) / abs(math.sin(math.radians(dphi)))))
    # Panel A: top view, north up.
    cx, cy, r = 330, 300, 170
    b += text(24, 92, "A · Top view (north up, true compass)", 14, weight="bold")
    b += f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{GRID}"/>\n'
    for lab, bear in (("N", 0), ("E", 90), ("S", 180), ("W", 270)):
        xb = cx + (r + 16) * math.sin(math.radians(bear))
        yb = cy - (r + 16) * math.cos(math.radians(bear)) + 4
        b += text(xb, yb, lab, 12, "middle", INK2, "bold")

    def pt(bear, rr):
        return cx + rr * math.sin(math.radians(bear)), cy - rr * math.cos(math.radians(bear))

    def barc(b0, b1, rr, color, w=1.2, marker=None, dash=None):
        """Compass arc clockwise from bearing b0 to b1 (b1 > b0) at radius rr."""
        (x0, y0), (x1, y1) = pt(b0, rr), pt(b1, rr)
        large = 1 if b1 - b0 > 180 else 0
        me = f' marker-end="url(#{marker})"' if marker else ""
        da = f' stroke-dasharray="{dash}"' if dash else ""
        return (f'<path d="M{f(x0)},{f(y0)} A{rr},{rr} 0 {large} 1 {f(x1)},{f(y1)}" fill="none" '
                f'stroke="{color}" stroke-width="{w}"{da}{me}/>\n')
    # Bearing ticks every 30° so each bearing can be read off the ring.
    for bear in range(0, 360, 30):
        b += line(*pt(bear, r - 6), *pt(bear, r), GRID, 1)
    # North reference ray: every bearing below is measured clockwise from it.
    b += line(cx, cy, *pt(0, r), GRID, 1, dash="3 3")
    def loc(u, v):
        """Point u px out of the house (bearing WALL) and v px along the wall (toward WALL + 90)."""
        (ux, uy), (vx, vy) = pt(WALL, 1), pt(WALL + 90, 1)
        return cx + u * (ux - cx) + v * (vx - cx), cy + u * (uy - cy) + v * (vy - cy)

    def quad(pts, fill, stroke="none"):
        d = " ".join(f"{f(x)},{f(y)}" for x, y in pts)
        return f'<polygon points="{d}" fill="{fill}" stroke="{stroke}" stroke-width="1"/>\n'
    # House: hatched band behind the wall (toward WALL − 180).
    hw = math.sqrt(r * r - 36 * 36)
    b += quad([loc(0, -r), loc(0, r), loc(-36, hw), loc(-36, -hw)], "url(#hatch)")
    xh, yh = loc(-22, 0)
    b += text(xh + 20, yh + 4, "house", 11, "start", INK2, "bold")
    # Pergola roof on the terrasse in front of the wall; slats are long along WALL.
    L, S = 125, 70
    b += quad([loc(0, -S), loc(0, S), loc(L, S), loc(L, -S)], "#eef3fa", BLUE)
    for v in range(-S + 14, S, 14):
        b += line(*loc(0, v), *loc(L, v), BLUE, 0.8)
    # House wall along WALL ± 90: east end 114° (A_eff 0°), west end 294° (A_eff 180°).
    b += line(*pt(WALL - 90, r), *pt(WALL + 90, r), INK, 3)
    xe, ye = pt(WALL - 90, r + 4)
    b += text(xe + 6, ye + 16, f"wall, east end {f(WALL - 90)}°", 11, "start", INK)
    b += text(xe + 6, ye + 30, "(A_eff 0°)", 11, "start", INK2)
    xo, yo = pt(WALL + 90, r + 4)
    b += text(xo - 4, yo - 24, f"wall, west end {f(WALL + 90)}°", 11, "end", INK)
    b += text(xo - 4, yo - 10, "(A_eff 180°)", 11, "end", INK2)
    # Slat pivot axis: perpendicular to the wall, out of the window along WALL.
    b += line(cx, cy, *pt(WALL, r), INK, 2.5, dash="10 4")
    # Legend under the compass (the axis end is too close to the left edge for a label).
    b += text(24, cy + r + 34, f"dashed: view out of the window = wall_azimuth {f(WALL)}° "
              "(input_number.pergola_wall_azimuth)", 12)
    b += text(24, cy + r + 52, "blue: pergola roof; the slats and their pivot axes run along it, "
              "perpendicular to the wall", 11, color=BLUE)
    # Right-angle mark between the wall and the pivot axis.
    q = 12
    p1, p3 = pt(WALL, q), pt(WALL + 90, q)
    p2 = (p1[0] + p3[0] - cx, p1[1] + p3[1] - cy)
    b += (f'<path d="M{f(p1[0])},{f(p1[1])} L{f(p2[0])},{f(p2[1])} L{f(p3[0])},{f(p3[1])}" '
          f'fill="none" stroke="{INK}" stroke-width="1"/>\n')
    # Bearing arcs from north: wall azimuth (outer) and sun azimuth (inner).
    b += barc(0, WALL, 135, INK, 1.2, marker="arr")
    xa, ya = pt(WALL / 2 - 40, 135 + 12)
    b += text(xa + 4, ya, f"{f(WALL)}°", 12, "start", INK, "bold")
    b += barc(0, az, 105, SUN, 1.4, marker="sunarr")
    xb, yb = pt(az / 2 - 25, 105 - 16)
    b += text(xb - 2, yb + 4, f"{f(az)}°", 12, "end", SUN, "bold")
    # Sun azimuth.
    b += line(cx, cy, *pt(az, r - 14), SUN, 2.5, marker="sunarr")
    xs, ys = pt(az, r - 4)
    b += f'<circle cx="{f(xs)}" cy="{f(ys)}" r="9" fill="{SUN}"/>\n'
    b += text(xs + 14, ys + 4, f"sun azimuth {f(az)}°", 12)
    # delta phi arc between sun azimuth and wall azimuth.
    rr = 60
    b += barc(az, WALL, rr, INK, 1.6)
    xm, ym = pt((az + WALL) / 2, rr + 16)
    b += text(xm, ym + 4, f"|Δφ| = {f(abs(dphi))}°", 12, "middle", weight="bold")
    b += text(24, 565, "Δφ = azimuth − wall_azimuth; the sun is on the east side while azimuth &lt; wall_azimuth.", 12)
    b += text(24, 585, "The sun window is wall_azimuth ± 90° (114° east side – 294° west side); at Δφ = 0 the sun is straight out of the window, along the pivot axes, and A_eff = 90°.", 12, color=INK2)
    # Panel B: side view in the slat plane.
    ox, oy, R = 860, 470, 200
    b += text(600, 92, "B · Side view along the pivot axis (the slat plane)", 14, weight="bold")
    b += line(ox - R - 10, oy, ox + R + 10, oy, INK2, 1)
    b += text(ox - R - 10, oy + 18, "east side (A_eff 0°)", 11, "start", INK2)
    b += text(ox + R + 10, oy + 18, "west side (A_eff 180°)", 11, "end", INK2)
    b += line(ox, oy, ox, oy - R - 10, GRID, 1, dash="4 4")
    b += text(ox, oy - R - 16, "zenith 90°", 11, "middle", INK2)
    sx, sy = ox - R * math.cos(math.radians(A)), oy - R * math.sin(math.radians(A))
    b += line(ox, oy, sx, sy, SUN, 2.5)
    b += f'<circle cx="{f(sx)}" cy="{f(sy)}" r="10" fill="{SUN}"/>\n'
    b += arc(ox, oy, 80, 0, A, INK, 1.4, mirror=True)
    b += text(ox - 92, oy - 24, f"A_eff = {A:.1f}°", 14, "end", weight="bold")
    b += text(sx - 14, sy + 4, "projected sun", 12, "end")
    b += slat(ox + 120, oy - 40, 30, 3.2) + slat(ox + 40, oy - 40, 30, 3.2)
    b += text(ox + 80, oy - 72, "slats", 11, "middle", INK2)
    b += text(600, oy + 50, "View: standing under the roof looking south (along the pivot axis,", 11, color=INK2)
    b += text(600, oy + 65, "toward wall_azimuth 204°): east on the left, west on the right.", 11, color=INK2)
    fy = 124
    for i, s_ in enumerate([
        "sun_height = atan( tan(elevation) / |sin(Δφ)| )",
        "A_eff = sun_height          (azimuth &lt; wall_azimuth, morning)",
        "A_eff = 180° − sun_height   (azimuth ≥ wall_azimuth, afternoon)",
    ]):
        b += text(600, fy + i * 20, s_, 13, weight="bold" if i == 0 else "normal")
    b += text(600, fy + 70, f"Example: atan(tan 40° / |sin(150° − 204°)|) = {A:.1f}° (morning).", 12, color=INK2)
    b += text(600, fy + 88, "The elevation grows when projected: the slats only see the sun's angle in their plane.", 12, color=INK2)
    b += text(600, fy + 106, "Inputs: sun.sun attributes azimuth and elevation; available only while elevation &gt; 0.", 12, color=INK2)
    return svg(1140, 610, "Effective sun angle A_eff",
               "Top view of the house wall, the terrasse facing wall_azimuth with the slat pivot axes along it, "
               "and the sun azimuth; side view in the slat "
               "plane where the sun's projected angle A_eff is measured from the east horizon.", b)


# ── 3. Full-shade condition (PG-4.2) ─────────────────────────────────────────────────────
def gap_beams(theta, a, n=5):
    """Light beams (n-axis intervals) between adjacent slats, cm units."""
    ar = math.radians(a)
    nx, ny = -math.sin(ar), math.cos(ar)
    iv = []
    for i in range(n):
        ps = [x * nx + y * ny for x, y in slat_corners(i * D, theta)]
        iv.append((min(ps), max(ps)))
    iv.sort()
    gaps, cov = [], iv[0][1]
    for lo, hi in iv[1:]:
        if lo > cov + 1e-9:
            gaps.append((cov, lo))
        cov = max(cov, hi)
    return gaps


def _seg_hit(p0, p1, q0, q1):
    """Parameter t on p0→p1 where it crosses segment q0→q1, or None."""
    rx, ry = p1[0] - p0[0], p1[1] - p0[1]
    sx, sy = q1[0] - q0[0], q1[1] - q0[1]
    den = rx * sy - ry * sx
    if abs(den) < 1e-12:
        return None
    qpx, qpy = q0[0] - p0[0], q0[1] - p0[1]
    t = (qpx * sy - qpy * sx) / den
    u = (qpx * ry - qpy * rx) / den
    return t if 0 < t <= 1 and 0 <= u <= 1 else None


def _first_hit(p0, p1, polys):
    """Smallest crossing parameter of p0→p1 with any polygon edge (None = clear)."""
    best = None
    for pg in polys:
        for i in range(len(pg)):
            t = _seg_hit(p0, p1, pg[i], pg[(i + 1) % len(pg)])
            if t is not None and (best is None or t < best):
                best = t
    return best


_PANEL = [0]


def shade_panel(ox, oy, a, theta, s, label, verdict, color, sub=None):
    """One side-view panel: 5 slats, sun rays at A stopped by the slats or reaching the floor.

    (ox, oy) = screen position of the east-most pivot; the floor strip shows shade (grey) and sun
    (yellow) under the row."""
    _PANEL[0] += 1
    cid = f"pc{_PANEL[0]}"
    ar = math.radians(a)
    ux, uy = math.cos(ar), math.sin(ar)  # toward the sun (cm, y up)
    nx, ny = -uy, ux
    out = ""
    ground = 120  # px below pivots
    top = -95  # px above pivots where rays start
    left, right = ox - 40, ox + 4 * D * s + 40
    polys = [slat_corners(i * D, theta) for i in range(-3, 8)]  # row continues past the panel edges

    def scr(x, y):
        return ox + 4 * D * s - x * s, oy - y * s  # east on the left: world x flipped

    def wx(px):
        return (ox + 4 * D * s - px) / s
    y_top, y_gnd = -top / s, -ground / s
    out += f'<clipPath id="{cid}"><rect x="{f(left)}" y="{f(oy + top)}" width="{f(right - left)}" height="{f(ground - top)}"/></clipPath>\n<g clip-path="url(#{cid})">\n'
    # Light beams through gaps (filled), from the top of the panel to the floor.
    for g0, g1 in gap_beams(theta, a):
        pts = []
        for c in (g0, g1):
            for y_cm in (y_top, y_gnd):
                tpar = (y_cm - c * ny) / uy
                pts.append(scr(c * nx + tpar * ux, y_cm))
        out += poly([pts[0], pts[1], pts[3], pts[2]], fill=LIGHT, stroke="none")
    # Individual rays: each stops at the first slat it meets, or reaches the floor.
    x_lo, x_hi = wx(right), wx(left)
    step = 10 / s  # one ray every 10 px along the floor
    xg = x_lo
    while xg <= x_hi:
        g = (xg, y_gnd)
        tpar = (y_top - y_gnd) / uy
        p0 = (g[0] + tpar * ux, y_top)  # where this ray enters the panel
        hit = _first_hit(p0, g, polys)
        end = g if hit is None else (p0[0] + hit * (g[0] - p0[0]), p0[1] + hit * (g[1] - p0[1]))
        out += line(*scr(*p0), *scr(*end), SUN, 1.1 if hit is None else 0.9)
        xg += step
    for i in range(-3, 8):
        out += slat(*scr(i * D, 0), theta, s)
    out += '</g>\n'
    # Floor strip: grey where the sun is blocked, yellow where it reaches the floor.
    runs, prev, x0 = [], None, left
    px = left
    while px <= right:
        g = (wx(px), y_gnd)
        p0 = (g[0] + (y_top - y_gnd) / uy * ux, y_top)
        lit = _first_hit(p0, g, polys) is None
        if prev is None:
            prev, x0 = lit, px
        elif lit != prev:
            runs.append((x0, px, prev))
            prev, x0 = lit, px
        px += 1
    runs.append((x0, right, prev))
    for r0, r1, lit in runs:
        out += f'<rect x="{f(r0)}" y="{f(oy + ground)}" width="{f(r1 - r0)}" height="7" fill="{SUN if lit else INK2}" opacity="{0.9 if lit else 0.55}"/>\n'
    out += line(left, oy + ground, right, oy + ground, INK2, 1)
    # Sun direction arrow, placed on the sun's side of the panel.
    sx0 = (left + right) / 2 - 70 * math.cos(ar)
    sy0 = oy - 45
    out += line(sx0 - 46 * math.cos(ar), sy0 - 46 * math.sin(ar), sx0, sy0, SUN, 2.2, marker="sunarr")
    out += text(left, oy - 112, label, 13, weight="bold")
    if sub:
        out += text(left, oy - 97, sub, 11, color=INK2)
    out += text(left, oy + ground + 24, verdict, 12, color=color, weight="bold")
    return out


def shade_condition():
    a = 60.0
    m_e, m_w = moe(a), mow(a)
    b = text(24, 34, "When do the slats give full shade? Shade-limit angles moe and mow", 18, weight="bold")
    b += text(24, 54, f"doc/pergola/design.md PG-4.2 · rectangular slats w {f(W)} × t {f(T)} cm on d {f(D)} cm pivots · example sun A_eff = {f(a)}°", 12, color=INK2)
    b += text(24, 72, VIEWNOTE, 11, color=INK2)
    s = 3.2
    panels = [
        (40, mow(a) - 0.0, f"θ = mow = {m_w:.1f}° (front face blocks)", "full shade: shadows just touch", BLUE),
        (430, 40.0, "θ = 40° (inside the gap zone)", "light gets through", "#b35c00"),
        (820, m_e, f"θ = moe = {m_e:.1f}° (back face blocks)", "full shade: shadows just touch", ORANGE),
    ]
    b += text(24, 96, f"1 · At the limits (A_eff = {f(a)}°): shadows just touch at mow and moe, light passes in between", 14, weight="bold")
    for ox, th, lab, ver, col in panels:
        b += shade_panel(ox + 40, 250, a, th, s, lab, ver, col)
    # Row 2: the targets in use (optimized cooling, DB 5°), sun blocked.
    b += text(24, 436, "2 · In use (optimized cooling): every ray stops on a slat, the floor is in full shade", 14, weight="bold")
    a1, a2, a3 = 57.0, 74.1, 125.0
    use = [
        (40, a1, moe(a1) + DB, f"Morning, A_eff {f(a1)}°: θ = moe + DB = {moe(a1) + DB:.1f}°",
         "sun from the east, back face blocks", "full shade", ORANGE),
        (430, a2, mow(a2) - 5, f"Midday, A_eff {f(a2)}°: θ = mow − 5 = {mow(a2) - 5:.1f}°",
         "sun still east, front face blocks, slats slant away from it", "full shade", BLUE),
        (820, a3, min(mow(a3) - 5, 90), f"Afternoon, A_eff {f(a3)}°: θ = mow − 5 = {min(mow(a3) - 5, 90):.1f}°",
         "sun from the west, front face blocks", "full shade", BLUE),
    ]
    for ox, aa, th, lab, sub, ver, col in use:
        b += shade_panel(ox + 40, 590, aa, th, s, lab, ver, col, sub)
    b += text(24, 752, "Slats drawn as their bounding rectangle w × t (the formulas use it; device SBP-30 profile: slat-geometry.svg). The row continues past the panel edges. Floor strip: grey = shade, yellow = sun.", 11, color=INK2)
    # Derivation.
    y = 790
    b += text(24, y, "Condition (seen from the sun, all slats are copies shifted by d):", 14, weight="bold")
    b += text(40, y + 24, "shadow of one slat   S(θ) = w·|sin(θ − A)| + t·|cos(θ − A)|", 13)
    b += text(40, y + 44, "pivot spacing seen from the sun   = d·sin A", 13)
    b += text(40, y + 64, "full shade  ⇔  S(θ) ≥ d·sin A      (necessary and sufficient; only neighbours matter)", 13, weight="bold")
    b += text(40, y + 88, "with  w·sin x + t·cos x = √(w² + t²)·sin(x + β)  the boundary is  |θ − A| = asin(D_RATIO·sin A) − β", 13)
    b += text(40, y + 112, "moe = A − β + asin(D_RATIO·sin A)", 13, color=INK, weight="bold")
    b += text(330, y + 112, "sensor.pergola_max_open_east_morning_cooling_angle: smallest back-face angle that shades", 12, color=INK2)
    b += text(40, y + 132, "mow = A + β − asin(D_RATIO·sin A)", 13, color=INK, weight="bold")
    b += text(330, y + 132, "sensor.pergola_max_open_west_cooling_angle: largest front-face angle that shades", 12, color=INK2)
    b += text(40, y + 152, "Thickness widens every shadow, so β narrows the light gap on both sides of θ = A (slats parallel to the rays).", 12, color=INK2)
    # Zone strip on the θ axis.
    ys, x0, x1 = 990, 80, 1100

    def X(th):
        return x0 + (x1 - x0) * th / 180
    b += text(24, ys - 26, f"Slat angle θ at A_eff = {f(a)}° (value axis, 0° → 180° left to right, not a view):", 14, weight="bold")
    b += f'<rect x="{f(X(0))}" y="{ys}" width="{f(X(m_w) - X(0))}" height="22" fill="{BLUE}" opacity="0.85"/>\n'
    b += f'<rect x="{f(X(m_w) + 2)}" y="{ys}" width="{f(X(m_e) - X(m_w) - 4)}" height="22" fill="{LIGHT}" stroke="{SUN}"/>\n'
    b += f'<rect x="{f(X(m_e))}" y="{ys}" width="{f(X(MT) - X(m_e))}" height="22" fill="{ORANGE}" opacity="0.85"/>\n'
    b += f'<rect x="{f(X(MT) + 2)}" y="{ys}" width="{f(X(180) - X(MT) - 2)}" height="22" fill="url(#hatch)" stroke="{GRID}"/>\n'
    b += text((X(0) + X(m_w)) / 2, ys + 15, "shade", 11, "middle", "#ffffff", "bold")
    b += text((X(m_w) + X(m_e)) / 2, ys + 15, "light gap (centred on θ = A)", 12, "middle", INK)
    b += text((X(m_e) + X(MT)) / 2, ys + 15, "shade", 11, "middle", "#ffffff", "bold")
    b += text((X(MT) + X(180)) / 2, ys + 15, "unreachable", 11, "middle", INK2)
    for th, lab in ((0, "0°"), (m_w, f"mow {m_w:.1f}°"), (a, f"A {f(a)}°"), (m_e, f"moe {m_e:.1f}°"), (MT, f"max_tilt {f(MT)}°"), (180, "180°")):
        b += line(X(th), ys + 22, X(th), ys + 30, INK2, 1) + text(X(th), ys + 44, lab, 11, "middle", INK2)
    return svg(1200, 1070, "Full-shade condition and the shade-limit angles moe and mow",
               "Row 1: a slat row under the same sun; at mow and at moe the slat shadows just touch, in between "
               "light passes. Row 2: the optimized cooling targets in the morning, at midday and in the afternoon, "
               "every ray stopped by a slat. Below: the shadow condition, the derived formulas and the zones on "
               "the slat-angle axis.", b)


# ── 4. Shade limits over the day (PG-4.2, PG-4.3) ────────────────────────────────────────
def chart():
    L, R_, Tp, Bt = 90, 760, 90, 560
    width, height = 1220, 640

    def X(a):
        return L + (R_ - L) * a / 180

    def Y(th):
        return Bt - (Bt - Tp) * th / 180
    b = text(24, 34, "Shade limits and cooling targets across the sun's path", 18, weight="bold")
    b += text(24, 54, f"doc/pergola/design.md PG-4.2, PG-4.3 · baseline w {f(W)}, d {f(D)}, t {f(T)} cm, max_tilt {f(MT)}°, DB {f(DB)}°", 12, color=INK2)
    # Grid and axes.
    for v in range(0, 181, 30):
        b += line(L, Y(v), R_, Y(v), GRID, 0.8) + text(L - 8, Y(v) + 4, f"{v}°", 11, "end", INK2)
        b += line(X(v), Bt, X(v), Bt + 5, INK2, 1) + text(X(v), Bt + 20, f"{v}°", 11, "middle", INK2)
    b += text((L + R_) / 2, Bt + 42, "A_eff (sensor.pergola_effective_sun_angle) — 0° east horizon (left) · 90° zenith · 180° west horizon (right)", 12, "middle")
    b += f'<text x="30" y="{f((Tp + Bt) / 2)}" font-size="12" text-anchor="middle" transform="rotate(-90 30 {f((Tp + Bt) / 2)})">slat angle θ</text>\n'
    # Unreachable band.
    b += f'<rect x="{L}" y="{f(Y(180))}" width="{R_ - L}" height="{f(Y(MT) - Y(180))}" fill="url(#hatch)"/>\n'
    b += text(L + 6, Y(172), "unreachable (θ &gt; max_tilt)", 11, "start", INK2)
    # Light-gap region between mow and moe.
    aa = [i * 0.5 for i in range(0, 361)]
    lo_ = {a: min(max(mow(a), 0), 180) for a in aa}
    top = [(X(a), Y(max(min(moe(a), 180), lo_[a]))) for a in aa]
    bot = [(X(a), Y(lo_[a])) for a in reversed(aa)]
    b += poly(top + bot, fill=LIGHT, stroke="none")
    b += text(X(100), Y(95), "light gap", 13, "middle", "#8a6500", "bold")
    b += text(X(100), Y(95) + 16, "(mow &lt; θ &lt; moe)", 11, "middle", "#8a6500")
    # Reference lines.
    b += line(L, Y(MT), R_, Y(MT), INK2, 1.2) + text(L + 4, Y(MT) - 5, f"max_tilt {f(MT)}°", 11, color=INK2)
    b += line(L, Y(MT - SAFETY), X(100), Y(MT - SAFETY), INK2, 1, dash="4 3")
    b += text(L + 4, Y(MT - SAFETY) + 14, f"max_tilt − SAFETY = {f(MT - SAFETY)}°", 11, color=INK2)
    b += line(X(A_FLIP), Bt, X(A_FLIP), Tp + 30, INK, 1, dash="5 3")
    b += text(X(A_FLIP) + 4, Tp + 26, f"flip a_flip = {A_FLIP}° (moe ≤ {f(MT - SAFETY)}° up to here)", 11)
    # Shade limits.
    b += poly([(X(a), Y(moe(a))) for a in aa if 0 <= moe(a) <= 180], stroke=ORANGE, w=2.2, closed=False)
    b += poly([(X(a), Y(mow(a))) for a in aa if mow(a) <= 180], stroke=BLUE, w=2.2, closed=False)
    b += text(X(28) , Y(moe(28)) - 10, "moe", 13, "end", ORANGE, "bold")
    b += text(X(150), Y(mow(150)) + 4, "  mow", 13, "start", BLUE, "bold")

    # Cooling targets.
    def std(a):
        if a < 90 and moe(a) <= MT - SAFETY:
            return min(a + 90, MT)
        return max(min(max(a - 90, LB), MT), LB)

    def opt(a):
        if a < 90 and moe(a) <= MT - DB:
            return min(max(90, moe(a) + DB), MT)
        if a <= 90:
            return max(mow(a) - 5, 0)
        return max(min(mow(a) - 5, 90), 0)

    def seg(fun):
        pts, out, prev = [], [], None
        for a in [i * 0.25 for i in range(1, 720)]:
            v = fun(a)
            if prev is not None and abs(v - prev) > 20:
                out.append(pts)
                pts = []
            pts.append((X(a), Y(v)))
            prev = v
        out.append(pts)
        return out
    for pts in seg(std):
        b += poly(pts, stroke=AQUA, w=2, closed=False, dash="7 4")
    for pts in seg(opt):
        b += poly(pts, stroke=INK, w=1.6, closed=False, dash="2 3")
    # LB marker.
    b += f'<circle cx="{f(X(A_FLIP))}" cy="{f(Y(mow(A_FLIP)))}" r="4" fill="{BLUE}" stroke="#ffffff" stroke-width="2"/>\n'
    b += f'<circle cx="{f(X(A_FLIP + 0.3))}" cy="{f(Y(LB))}" r="4" fill="{AQUA}" stroke="#ffffff" stroke-width="2"/>\n'
    b += text(X(A_FLIP) + 8, Y(LB) + 16, f"LB = floor(mow(a_flip) − {f(LB_BUF)}) = {LB}°", 11)
    # Legend / explanation panel.
    lx, ly = 790, 100
    items = [
        (ORANGE, None, "moe: smallest back-face angle with full shade"),
        (BLUE, None, "mow: largest front-face angle with full shade"),
        (AQUA, "7 4", "standard cooling target"),
        (INK, "2 3", "optimized cooling target"),
    ]
    for i, (c, ds, s_) in enumerate(items):
        b += line(lx, ly + i * 22, lx + 30, ly + i * 22, c, 2.2, dash=ds) + text(lx + 38, ly + i * 22 + 4, s_, 12)
    notes = [
        ("Standard (PG-4.3)", True),
        ("morning: min(A_eff + 90, max_tilt) while moe ≤ max_tilt − 5", False),
        ("after the flip: max(A_eff − 90, LB)", False),
        ("Optimized (PG-4.3)", True),
        ("morning: min(max(90, moe + DB), max_tilt) while moe ≤ max_tilt − DB", False),
        ("flip range: mow − 5;  afternoon: min(mow − 5, 90)", False),
        ("Sensors", True),
        ("moe  sensor.pergola_max_open_east_morning_cooling_angle", False),
        ("mow  sensor.pergola_max_open_west_cooling_angle", False),
        ("LB   sensor.pergola_cooling_lower_bound", False),
        ("target  sensor.pergola_slat_angle", False),
        ("Any θ outside the yellow band fully shades.", True),
    ]
    yy = ly + 110
    for s_, bold in notes:
        if bold:
            yy += 8
        b += text(lx, yy, s_, 12 if bold else 11, weight="bold" if bold else "normal", color=INK if bold else INK2)
        yy += 18
    b += line(L, Bt, R_, Bt, INK2, 1) + line(L, Tp, L, Bt, INK2, 1)
    return svg(width, height, "Shade limits moe and mow and the cooling targets versus A_eff",
               "Chart of the slat angle against the effective sun angle: the light-gap band between mow and moe, "
               "the max tilt and its 5 degree guard, the flip point, the lower bound and the standard and "
               "optimized cooling targets.", b)


OUT.mkdir(parents=True, exist_ok=True)
for name, fn in (("slat-geometry", geometry), ("effective-sun-angle", effective),
                 ("shade-condition", shade_condition), ("shade-limits-chart", chart)):
    (OUT / f"{name}.svg").write_text(fn(), encoding="utf-8", newline="\n")
print("a_flip", A_FLIP, "LB", LB)
