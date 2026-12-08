"""Mini-bibliotheque pour ecrire des schemas LTspice (.asc) lisibles.
Grille 16 px. Chaque composant est place par ses broches (positions exactes) ;
on enregistre aussi les noeuds logiques pour comparer avec la netlist LTspice (-netlist).
"""
import os, math

# (symbole, rotation) -> geometrie des broches (relatif a l'origine, deja tournees)
PINS = {
 'res':  [(16,16),(16,96)],
 'ind':  [(16,16),(16,96)],
 'cap':  [(16,0),(16,64)],
 'voltage': [(0,16),(0,96)],
 'current': [(0,0),(0,80)],
 'bv': [(0,16),(0,96)],
 'bi': [(0,0),(0,80)],
 'e': [(0,16),(0,96),(-48,32),(-48,80)],
 'g': [(0,96),(0,16),(-48,32),(-48,80)],
}
def rot(p, r):
    x, y = p
    if r == 'R0':   return (x, y)
    if r == 'R90':  return (-y, x)
    if r == 'R180': return (-x, -y)
    if r == 'R270': return (y, -x)
    raise ValueError(r)

class Sch:
    def __init__(self, title):
        self.title = title
        self.lines = []     # wires
        self.flags = []
        self.syms = []
        self.texts = []
        self.comps = {}     # name -> (sym, [(pinpos, node)])
        self.maxx = 0; self.maxy = 0; self.minx = 0; self.miny = 0
    def _bb(self, x, y):
        self.maxx = max(self.maxx, x); self.maxy = max(self.maxy, y)
        self.minx = min(self.minx, x); self.miny = min(self.miny, y)
    def wire(self, x1, y1, x2, y2):
        if (x1, y1) == (x2, y2): return
        self.lines.append((x1, y1, x2, y2)); self._bb(x1, y1); self._bb(x2, y2)
    def wires(self, *pts):
        for a, b in zip(pts, pts[1:]): self.wire(a[0], a[1], b[0], b[1])
    def flag(self, x, y, name):
        self.flags.append((x, y, name)); self._bb(x, y)
    def text(self, x, y, s, size=2, directive=False):
        self.texts.append((x, y, size, ('!' if directive else ';') + s)); self._bb(x, y)
    def comp(self, sym, name, value, ox, oy, r='R0', nodes=None, extra=None, win=None):
        """Place a symbol with origin (ox,oy). Returns absolute pin positions."""
        pins = [rot(p, r) for p in PINS[sym]]
        absp = [(ox + p[0], oy + p[1]) for p in pins]
        self.syms.append((sym, ox, oy, r, name, value, extra or [], win or []))
        for p in absp: self._bb(*p)
        if nodes: self.comps[name] = (sym, list(zip(absp, nodes)))
        return absp
    # ---- placement helpers (pins on the grid) ----
    def hser(self, sym, name, value, xl, y, nodes=None, **kw):
        """horizontal series element, left pin at (xl,y). returns (left, right) pins."""
        if sym == 'cap':
            p = self.comp(sym, name, value, xl, y + 16, 'R270', nodes, **kw)
        else:
            p = self.comp(sym, name, value, xl - 16, y + 16, 'R270', nodes, **kw)
        return p[0], p[1]
    def vsh(self, sym, name, value, x, ytop, nodes=None, **kw):
        """vertical element, top pin at (x,ytop). returns (top, bottom)."""
        if sym == 'cap':
            p = self.comp(sym, name, value, x - 16, ytop, 'R0', nodes, **kw)
        else:
            p = self.comp(sym, name, value, x - 16, ytop - 16, 'R0', nodes, **kw)
        return p[0], p[1]
    def vsrc(self, sym, name, value, x, ytop, nodes=None, **kw):
        if sym in ('voltage', 'bv'):
            p = self.comp(sym, name, value, x, ytop - 16, 'R0', nodes, **kw)
        else:  # current / bi
            p = self.comp(sym, name, value, x, ytop, 'R0', nodes, **kw)
        return p[0], p[1]
    def save(self, path):
        w = max(self.maxx - self.minx + 400, 1200); h = max(self.maxy - self.miny + 300, 800)
        out = ['Version 4', 'SHEET 1 %d %d' % (w, h)]
        for x1, y1, x2, y2 in self.lines: out.append('WIRE %d %d %d %d' % (x1, y1, x2, y2))
        for x, y, n in self.flags: out.append('FLAG %d %d %s' % (x, y, n))
        for sym, ox, oy, r, name, value, extra, win in self.syms:
            out.append('SYMBOL %s %d %d %s' % (sym, ox, oy, r))
            for wline in win: out.append(wline)
            out.append('SYMATTR InstName %s' % name)
            if value is not None: out.append('SYMATTR Value %s' % value)
            for e in extra: out.append('SYMATTR %s' % e)
        for x, y, size, s in self.texts: out.append('TEXT %d %d Left %d %s' % (x, y, size, s))
        with open(path, 'w', newline='\n') as f: f.write('\n'.join(out) + '\n')
