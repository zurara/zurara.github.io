"""Hand-drawn line sketches for the home conveyor, one per card.

Every shape is built from a few primitives (line, curve, ellipse, rounded
rect, hatch) that wobble like a hand: points are nudged by a seeded jitter,
open strokes overshoot their ends a little, closed loops overrun where they
close, and each stroke gets a second, fainter pass slightly off the first,
the way a pencil goes over a line twice.

Box: 380 x 400. The card sits at (70,40)-(310,360) inside it, so whatever is
drawn in the margins shows beside the card and the rest sits behind its
frosted glass.

Usage: python3 tools/sketch-gen.py [preview_dir]
"""
import math, random, sys, json, os

W, H = 200, 200
# preview only: where the card sits when the drawing hangs off its lower-right
# corner (the page flips it to the upper-right when there is more room above)
CARD = (-170, -240, 71, 80)


class Pen:
    def __init__(self, seed):
        self.r = random.Random(seed)
        self.paths = []  # (d, cls) — for the SVG previews
        self.strokes = []  # (points, cls) — what the site's pencil draws

    # ---- helpers -------------------------------------------------------
    def j(self, a):
        return (self.r.random() * 2 - 1) * a

    @staticmethod
    def smooth(pts, closed=False):
        """Catmull-Rom through pts -> cubic bezier path."""
        if len(pts) < 2:
            return ''
        P = pts[:]
        if closed:
            P = [pts[-1]] + pts + [pts[0], pts[1]]
        else:
            P = [pts[0]] + pts + [pts[-1]]
        d = f'M{P[1][0]:.1f} {P[1][1]:.1f}'
        for i in range(1, len(P) - 2):
            p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
            c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6)
            c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
            d += f'C{c1[0]:.1f} {c1[1]:.1f} {c2[0]:.1f} {c2[1]:.1f} {p2[0]:.1f} {p2[1]:.1f}'
        return d

    @staticmethod
    def sample(P, closed=False, step=4):
        """Walk the Catmull-Rom curve through P, one point every ~step px."""
        if closed:
            Q = [P[-1]] + P + [P[0], P[1]]
        else:
            Q = [P[0]] + P + [P[-1]]
        out = [Q[1]]
        for i in range(1, len(Q) - 2):
            p0, p1, p2, p3 = Q[i - 1], Q[i], Q[i + 1], Q[i + 2]
            L = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
            m = max(1, int(L / step))
            for k in range(1, m + 1):
                t = k / m
                t2, t3 = t * t, t * t * t
                x = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2 + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
                y = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2 + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
                out.append((x, y))
        return out

    def emit(self, pts, cls='l', ghost=True, jit=1.2, closed=False):
        P = [(x + self.j(jit), y + self.j(jit)) for x, y in pts]
        self.paths.append((self.smooth(P, closed), cls))
        self.strokes.append((self.sample(P, closed), cls))
        if ghost and cls != 'd':
            G = [(x + self.j(jit * 1.6) + 0.7, y + self.j(jit * 1.6) + 0.5) for x, y in pts]
            # the second pass is lazier: it starts a touch late and ends early
            k = max(1, len(G) // 10)
            G = G[k:-k] if len(G) > 6 and not closed else G
            self.paths.append((self.smooth(G, closed), 'g'))
            self.strokes.append((self.sample(G, closed), 'g'))

    # ---- primitives ----------------------------------------------------
    def line(self, a, b, cls='l', n=None, bow=0.0, over=0.04, **kw):
        ax, ay = a
        bx, by = b
        L = math.hypot(bx - ax, by - ay)
        n = n or max(3, int(L / 18))
        dx, dy = (bx - ax), (by - ay)
        nx, ny = -dy / (L or 1), dx / (L or 1)
        pts = []
        for i in range(n + 1):
            t = -over + (1 + 2 * over) * i / n
            b_ = math.sin(math.pi * min(max(t, 0), 1)) * bow
            pts.append((ax + dx * t + nx * b_, ay + dy * t + ny * b_))
        self.emit(pts, cls, **kw)

    def curve(self, pts, cls='l', **kw):
        # densify so the jitter reads as a hand, not as kinks
        out = []
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            L = math.hypot(x1 - x0, y1 - y0)
            m = max(1, int(L / 16))
            for i in range(m):
                t = i / m
                out.append((x0 + (x1 - x0) * t, y0 + (y1 - y0) * t))
        out.append(pts[-1])
        # resmooth: run through catmull of the coarse points instead
        self.emit(self._spline(pts, len(out)), cls, **kw)

    def _spline(self, pts, n):
        P = [pts[0]] + pts + [pts[-1]]
        segs = len(pts) - 1
        res = []
        for s in range(segs):
            p0, p1, p2, p3 = P[s], P[s + 1], P[s + 2], P[s + 3]
            m = max(2, n // segs)
            for i in range(m):
                t = i / m
                t2, t3 = t * t, t * t * t
                x = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2 + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
                y = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2 + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
                res.append((x, y))
        res.append(pts[-1])
        return res

    def ellipse(self, cx, cy, rx, ry, rot=0, cls='l', a0=None, a1=None, over=None, **kw):
        """Full loop (overrunning where it closes) or an arc a0..a1 (radians)."""
        if a0 is None:
            a0 = self.r.uniform(-2.4, -1.2)
            over = self.r.uniform(0.25, 0.55) if over is None else over
            a1 = a0 + math.pi * 2 + over
            tight = self.r.uniform(0.03, 0.06)
        else:
            tight = 0
        n = max(10, int((a1 - a0) * max(rx, ry) / 7))
        cr, sr = math.cos(rot), math.sin(rot)
        ph = self.r.uniform(0, 6.28)
        wob = self.r.uniform(0.02, 0.04)
        pts = []
        for i in range(n + 1):
            p = i / n
            a = a0 + (a1 - a0) * p
            k = 1 + wob * math.sin(3 * a + ph) - tight * p
            x, y = math.cos(a) * rx * k, math.sin(a) * ry * k
            pts.append((cx + x * cr - y * sr, cy + x * sr + y * cr))
        self.emit(pts, cls, jit=0.6, **kw)

    def circle(self, cx, cy, r, **kw):
        self.ellipse(cx, cy, r, r, **kw)

    def rrect(self, x, y, w, h, r, rot=0, cls='l', **kw):
        """Rounded rect, rotated about its centre, drawn as one loop."""
        cx, cy = x + w / 2, y + h / 2
        pts = []
        corners = [(x + w - r, y + r, -math.pi / 2), (x + w - r, y + h - r, 0),
                   (x + r, y + h - r, math.pi / 2), (x + r, y + r, math.pi)]
        for (ccx, ccy, a) in corners:
            for i in range(5):
                t = a + (math.pi / 2) * i / 4
                pts.append((ccx + math.cos(t) * r, ccy + math.sin(t) * r))
            # mid-edge point so long sides wobble too
        dense = []
        for p, q in zip(pts, pts[1:] + pts[:1]):
            dense.append(p)
            L = math.hypot(q[0] - p[0], q[1] - p[1])
            for i in range(1, int(L / 22) + 1):
                t = i / (int(L / 22) + 1)
                dense.append((p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t))
        # overrun: repeat the first few points so the loop crosses where it closes
        dense = dense + dense[:4]
        cr, sr = math.cos(rot), math.sin(rot)
        dense = [(cx + (px - cx) * cr - (py - cy) * sr, cy + (px - cx) * sr + (py - cy) * cr) for px, py in dense]
        self.emit(dense, cls, jit=0.9, **kw)

    def hatch(self, x, y, w, h, angle=-0.9, gap=6, cls='f'):
        """Loose shading strokes inside a box — short, parallel, unequal."""
        ca, sa = math.cos(angle), math.sin(angle)
        diag = math.hypot(w, h)
        k = -diag
        while k < diag:
            ox, oy = x + w / 2 + -sa * k, y + h / 2 + ca * k
            # clip the infinite line to the box
            ts = []
            for t in [i / 40 * 2 * diag - diag for i in range(41)]:
                px, py = ox + ca * t, oy + sa * t
                if x <= px <= x + w and y <= py <= y + h:
                    ts.append(t)
            if len(ts) >= 2:
                t0, t1 = min(ts) + self.r.uniform(0, 3), max(ts) - self.r.uniform(0, 5)
                if t1 - t0 > 4:
                    self.line((ox + ca * t0, oy + sa * t0), (ox + ca * t1, oy + sa * t1), cls=cls, n=2, over=0, ghost=False, jit=0.5)
            k += gap + self.r.uniform(-1.5, 1.5)

    def dot(self, x, y, r=1.6):
        self.circle(x, y, r, ghost=False)

    def leaf(self, x, y, L, ang, w=0.38, cls='l'):
        """Almond leaf from (x,y) pointing at ang, with a midrib."""
        ca, sa = math.cos(ang), math.sin(ang)
        tip = (x + ca * L, y + sa * L)
        nx, ny = -sa, ca
        side = lambda s: [(x + ca * L * t + nx * s * L * w * math.sin(math.pi * t), y + sa * L * t + ny * s * L * w * math.sin(math.pi * t)) for t in [i / 8 for i in range(9)]]
        a = side(1)
        b = side(-1)[::-1]
        self.emit(a + b[1:], cls, jit=0.5)
        self.line((x, y), (x + ca * L * 0.8, y + sa * L * 0.8), cls='g', n=3, ghost=False, over=0)

    def arrowhead(self, x, y, ang, s=7):
        for da in (2.6, -2.6):
            self.line((x, y), (x + math.cos(ang + da) * s, y + math.sin(ang + da) * s), n=2, over=0.05, ghost=False)

    def svg(self, preview=False):
        body = ''.join(f'<path class="{c}" d="{d}"/>' for d, c in self.paths)
        card = ''
        if preview:
            x0, y0, x1, y1 = CARD
            card = f'<rect x="{x0}" y="{y0}" width="{x1-x0}" height="{y1-y0}" fill="rgba(255,255,255,0.72)" stroke="#0a0a0a" stroke-width="1"/>'
        style = ('<style>path{fill:none;stroke:#0a0a0a;stroke-linecap:round;stroke-linejoin:round}'
                 '.l{stroke-width:1.3}.g{stroke-width:0.8;opacity:.4}.f{stroke-width:0.7;opacity:.45}'
                 '.d{stroke-width:1.2;stroke-dasharray:5 6}.c{stroke-width:.7;opacity:.3}</style>')
        if preview:
            return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-180 -250 {W+200} {H+270}" width="{(W+200)*1.2:.0f}" height="{(H+270)*1.2:.0f}"><rect x="-180" y="-250" width="{W+200}" height="{H+270}" fill="#fff"/>{style}<g opacity=".75">{body}</g>{card}</svg>'
        return body


# ---------------------------------------------------------------- sketches
# Style: an industrial-design idea sheet (see the Tapping Ease "Idea Sketch").
#  - straight strokes are pulled one at a time and run past the corners;
#    many get a second pass that doesn't quite sit on the first
#  - circles and ellipses go round more than once, the second turn drifting
#  - forms are built as cylinders, capsules, boxes in light perspective
#  - shading is a patch of parallel diagonal hatching on one side only
#  - a faint construction line where a designer would put one
# Each drawing fills a 200x200 box; the page hangs it off the card's right
# corner on whichever side (above / below) has more room.

TAU = math.pi * 2
HATCH = -1.05  # one hatch direction for every drawing, like one hand


def E(cx, cy, rx, ry, a0, a1, n=None):
    n = n or max(5, int(abs(a1 - a0) * max(rx, ry) / 22))
    return [(cx + math.cos(a0 + (a1 - a0) * i / n) * rx, cy + math.sin(a0 + (a1 - a0) * i / n) * ry) for i in range(n + 1)]


class Sk(Pen):
    def seg(self, a, b, twice=0.6, over=None):
        """A pulled straight stroke, running past both ends; often gone over."""
        over = self.r.uniform(0.06, 0.14) if over is None else over
        self.line(a, b, over=over, bow=self.j(1.2), ghost=False, jit=0.4)
        if self.r.random() < twice:
            o = (self.j(1.6), self.j(1.6))
            self.line((a[0] + o[0], a[1] + o[1]), (b[0] + o[0], b[1] + o[1]), cls='g', over=self.r.uniform(-0.05, 0.1), ghost=False, jit=0.4)

    def oval(self, cx, cy, rx, ry, turns=None, rot=0):
        """Gone round more than once, the second turn drifting off the first."""
        turns = turns or self.r.uniform(1.25, 1.9)
        a0 = self.r.uniform(0, TAU)
        n = int(turns * 18)
        drift = (self.j(2.5), self.j(2.5))
        cr, sr = math.cos(rot), math.sin(rot)
        pts = []
        for i in range(n + 1):
            t = i / n
            a = a0 + turns * TAU * t
            k = 1 - 0.07 * t + 0.03 * math.sin(3 * a)
            x, y = math.cos(a) * rx * k + drift[0] * t, math.sin(a) * ry * k + drift[1] * t
            pts.append((cx + x * cr - y * sr, cy + x * sr + y * cr))
        self.emit(pts, 'l', ghost=False, jit=0.3)

    def arc(self, cx, cy, rx, ry, a0, a1):
        over = self.r.uniform(0.15, 0.3)
        self.emit(E(cx, cy, rx, ry, a0 - over, a1 + over, n=max(6, int((a1 - a0) * max(rx, ry) / 9))), 'l', ghost=self.r.random() < 0.5, jit=0.4)

    def hatchpoly(self, poly, gap=4.2, ang=HATCH):
        """Parallel diagonal strokes clipped to a polygon — shading on one side."""
        ca, sa = math.cos(ang), math.sin(ang)
        xs = [p[0] for p in poly]; ys = [p[1] for p in poly]
        cx, cy = sum(xs) / len(xs), sum(ys) / len(ys)
        R = max(max(xs) - min(xs), max(ys) - min(ys))
        k = -R
        while k < R:
            ox, oy = cx - sa * k, cy + ca * k
            # intersect line with polygon edges
            ts = []
            for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
                dx, dy = x2 - x1, y2 - y1
                den = ca * dy - sa * dx
                if abs(den) < 1e-9:
                    continue
                t = ((x1 - ox) * dy - (y1 - oy) * dx) / den
                u = ((x1 - ox) * sa - (y1 - oy) * ca) / den
                if 0 <= u <= 1:
                    ts.append(t)
            if len(ts) >= 2:
                t0, t1 = min(ts) - self.r.uniform(0, 2), max(ts) + self.r.uniform(-3, 2)
                if t1 - t0 > 3:
                    self.line((ox + ca * t0, oy + sa * t0), (ox + ca * t1, oy + sa * t1), cls='f', n=2, over=0, ghost=False, jit=0.3)
            k += gap + self.r.uniform(-0.8, 0.8)

    def construct(self, a, b):
        self.line(a, b, cls='c', over=0.05, ghost=False, jit=0.3)

    def cylinder(self, cx, y0, y1, rx, ry, shade=True):
        self.oval(cx, y0, rx, ry)
        self.seg((cx - rx, y0), (cx - rx * 0.97, y1))
        self.seg((cx + rx, y0), (cx + rx * 0.97, y1))
        self.arc(cx, y1, rx * 0.97, ry, 0, math.pi)
        if shade:
            self.hatchpoly([(cx + rx * 0.45, y0 + ry * 0.9), (cx + rx * 0.96, y0 + 2), (cx + rx * 0.94, y1), (cx + rx * 0.45, y1 + ry * 0.9)])


def circular():
    p = Sk('circular-disassembly')
    p.construct((122, 6), (122, 196))
    # lid, lifted off, with its knob
    p.oval(122, 28, 42, 9)
    p.seg((112, 26), (114, 14), twice=0.2)
    p.seg((132, 26), (130, 14), twice=0.2)
    p.arc(122, 14, 9, 3, math.pi, TAU)
    # the jug — a cylinder with the handle pulled off its side
    p.cylinder(122, 52, 132, 42, 10)
    p.seg((164, 62), (186, 66))
    p.seg((186, 66), (184, 118))
    p.seg((184, 118), (164, 124))
    # base, dropped below
    p.cylinder(122, 160, 176, 42, 9, shade=False)
    p.hatchpoly([(104, 178), (160, 176), (158, 186), (106, 186)])
    return p


def creatone():
    p = Sk('creatone')
    # the radio from the sketchbook: a soft trapezoid body, wider at the foot
    p.seg((44, 98), (150, 98))
    p.arc(46, 112, 14, 14, math.pi * 1.05, math.pi * 1.5)
    p.arc(148, 112, 14, 14, math.pi * 1.5, math.pi * 1.95)
    p.seg((32, 112), (22, 160))
    p.seg((162, 112), (172, 160))
    p.arc(36, 160, 14, 12, math.pi * 0.5, math.pi)
    p.arc(158, 160, 14, 12, 0, math.pi * 0.5)
    p.seg((34, 172), (160, 172))
    p.seg((16, 88), (178, 88), twice=0.1)  # construction line along the top
    # the speaker window on its face
    p.seg((62, 112), (128, 112))
    p.seg((62, 136), (128, 136))
    p.arc(62, 124, 12, 12, math.pi * 0.5, math.pi * 1.5)
    p.arc(128, 124, 12, 12, -math.pi * 0.5, math.pi * 0.5)
    p.hatchpoly([(96, 126), (114, 118), (120, 132), (100, 134)], gap=3)
    p.hatchpoly([(150, 112), (162, 112), (170, 160), (156, 166)])
    # magic ear: a ball on a short stalk
    p.seg((56, 98), (60, 70), twice=0.3)
    p.seg((70, 98), (66, 70), twice=0.3)
    p.oval(63, 54, 15, 15)
    # a frog token and a note, off to the side
    p.oval(170, 50, 13, 10)
    p.oval(162, 38, 5, 5, turns=1.2)
    p.oval(178, 38, 5, 5, turns=1.2)
    p.arc(170, 50, 6, 4, 0.3, math.pi - 0.3)
    p.oval(126, 32, 5, 4, turns=1.3)
    p.seg((131, 32), (132, 12), twice=0)
    p.seg((132, 12), (142, 18), twice=0)
    return p


def tapping():
    p = Sk('tapping-ease')
    # the massager: a tall rounded body with its round head on top
    p.construct((86, 6), (88, 196))
    p.oval(86, 44, 30, 30)
    p.oval(86, 44, 11, 11, turns=1.4)
    p.seg((62, 92), (58, 186))
    p.seg((112, 92), (118, 186))
    p.arc(87, 92, 25, 10, math.pi, TAU)
    p.arc(88, 186, 30, 8, 0, math.pi)
    p.oval(88, 128, 8, 8, turns=1.3)
    p.hatchpoly([(100, 96), (112, 94), (117, 182), (102, 188)])
    # a woodpecker standing beside it
    p.oval(162, 112, 16, 16)
    p.seg((174, 106), (198, 100), twice=0.2)
    p.seg((176, 116), (198, 102), twice=0.2)
    p.oval(166, 108, 1.6, 1.6, turns=1.1)
    p.arc(158, 150, 20, 32, -1.9, 1.4)
    p.arc(158, 150, 20, 32, 1.4, 4.4)
    p.hatchpoly([(150, 128), (166, 126), (172, 170), (152, 176)], gap=3.6)
    p.seg((154, 182), (152, 196), twice=0.1)
    p.seg((164, 182), (166, 196), twice=0.1)
    return p


def root():
    p = Sk('root')
    # a phone held at a slant, a pin and the route on its screen
    rot = -0.18
    cr, sr = math.cos(rot), math.sin(rot)
    def R(x, y):
        return (70 + x * cr - y * sr, 100 + x * sr + y * cr)
    w, h = 44, 84
    p.seg(R(-w + 8, -h), R(w - 8, -h))
    p.seg(R(w, -h + 8), R(w, h - 8))
    p.seg(R(w - 8, h), R(-w + 8, h))
    p.seg(R(-w, h - 8), R(-w, -h + 8))
    p.seg(R(-w + 7, -h + 14), R(w - 7, -h + 14), twice=0.2)
    p.seg(R(-w + 7, h - 16), R(w - 7, h - 16), twice=0.2)
    p.hatchpoly([R(w - 10, -h + 16), R(w - 4, -h + 16), R(w - 4, h - 18), R(w - 10, h - 18)], gap=3.5)
    # pin
    px, py = R(-6, -30)
    p.oval(px, py, 10, 10)
    p.seg((px - 9, py + 5), (px, py + 26), twice=0.4)
    p.seg((px + 9, py + 5), (px, py + 26), twice=0.4)
    # route, out of the screen and off to a sprout
    p.emit([(px, py + 28), (px + 10, py + 50), (px - 6, py + 70), (px + 30, py + 90), (150, 150), (168, 176)], 'd', ghost=False, jit=1)
    p.seg((150, 186), (192, 186))
    p.seg((170, 186), (168, 148))
    p.emit(E(155, 140, 15, 7, 0, TAU, n=9), 'l', ghost=True, jit=0.6)
    p.emit(E(182, 128, 15, 7, 0, TAU, n=9), 'l', ghost=True, jit=0.6)
    return p


def networking():
    p = Sk('networking-park')
    # two people meeting, each on their own dashed patch of floor
    p.emit(E(66, 176, 46, 14, 0, TAU, n=16), 'd', ghost=False, jit=0.8)
    p.emit(E(140, 186, 46, 14, 0, TAU, n=16), 'd', ghost=False, jit=0.8)
    # left: round head, a soft body, one hand up
    p.oval(62, 50, 17, 17)
    p.oval(56, 46, 1.4, 1.4, turns=1.1)
    p.oval(68, 46, 1.4, 1.4, turns=1.1)
    p.arc(62, 52, 8, 6, 0.4, math.pi - 0.4)
    p.seg((44, 84), (40, 140))
    p.arc(62, 84, 20, 12, math.pi, TAU)
    p.seg((82, 84), (84, 140))
    p.seg((48, 140), (50, 176), twice=0.3)
    p.seg((76, 140), (78, 176), twice=0.3)
    p.seg((82, 92), (100, 74))
    p.oval(102, 68, 6, 9, turns=1.2)
    # right: turned towards them, hands together
    p.oval(140, 66, 15, 15)
    p.oval(132, 64, 1.4, 1.4, turns=1.1)
    p.seg((126, 98), (124, 150))
    p.arc(142, 98, 17, 10, math.pi, TAU)
    p.seg((158, 98), (160, 150))
    p.seg((130, 150), (130, 186), twice=0.3)
    p.seg((154, 150), (154, 186), twice=0.3)
    p.seg((126, 106), (110, 122))
    p.hatchpoly([(146, 100), (157, 102), (159, 148), (148, 148)], gap=3.6)
    return p


def minimap():
    p = Sk('minimap')
    nodes = [(70, 104, 30, 15), (150, 42, 30, 14), (160, 112, 26, 12), (146, 176, 28, 13), (40, 172, 22, 11)]
    for (x, y, rx, ry) in nodes:
        p.oval(x, y, rx, ry)
    for (x, y, _, _) in nodes[1:]:
        p.seg((70 + (x - 70) * 0.28, 104 + (y - 104) * 0.28), (70 + (x - 70) * 0.78, 104 + (y - 104) * 0.78), twice=0.4)
    # the selected one, shaded
    p.hatchpoly(E(150, 42, 26, 10, 0, TAU, n=12), gap=3.4)
    for (x, y) in [(70, 104), (160, 112)]:
        p.seg((x - 16, y + 1), (x + 14, y), twice=0)
    return p


SKETCHES = {
    'circular-disassembly': circular,
    'creatone': creatone,
    'tapping-ease': tapping,
    'root': root,
    'networking-park': networking,
    'minimap': minimap,
}

if __name__ == '__main__':
    # python3 tools/sketch-gen.py            -> rewrites src/lib/sketches.ts
    # python3 tools/sketch-gen.py <dir>      -> also writes <slug>.svg previews
    #                                          (white card drawn in) to <dir>
    here = os.path.dirname(os.path.abspath(__file__))
    target = os.environ.get('SKETCH_TS') or os.path.join(here, '..', 'src', 'lib', 'sketches.ts')
    preview = sys.argv[1] if len(sys.argv) > 1 else None
    if preview:
        os.makedirs(preview, exist_ok=True)
    data = {}
    for k, f in SKETCHES.items():
        p = f()
        if preview:
            open(os.path.join(preview, f'{k}.svg'), 'w').write(p.svg(preview=True))
        data[k] = [{'c': c, 'p': [round(v, 1) for xy in pts for v in xy]} for pts, c in p.strokes]
    ts = ('// GENERATED by tools/sketch-gen.py — edit the generator, not this file.\n'
          '// One loose pencil drawing per home card, in a 200x200 box. The page\n'
          '// hangs it off the card\'s right corner on the roomier side (above or\n'
          '// below), partly behind the card\'s frosted glass. Keys are project ids\n'
          '// (plus "minimap" for the tool card). Each stroke is a flat list of\n'
          '// x,y points (~4px apart) that the home page draws with its own\n'
          '// graphite pencil. c: l = line, g = second pass, f = hatching,\n'
          '// d = dashed, c = construction line.\n'
          f'export const SKETCH_BOX = {{ w: {W}, h: {H} }};\n'
          'export type SketchStroke = { c: "l" | "g" | "f" | "d"; p: number[] };\n'
          'export const SKETCHES: Record<string, SketchStroke[]> = ' + json.dumps(data, separators=(',', ':')) + ';\n')
    open(target, 'w').write(ts)
    print('wrote', os.path.normpath(target), {k: sum(len(st['p']) // 2 for st in v) for k, v in data.items()}, os.path.getsize(target), 'bytes')
