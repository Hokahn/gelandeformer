"""Step-by-step PDF guide written next to the models (A4, preview image, key values, material, steps)."""
import textwrap
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.image import imread
from i18n import tr, num, weight

A4 = (8.27, 11.69)  # inches
LEFT, RIGHT, LINE = 0.08, 0.92, 0.0165  # page fractions; LINE = height of one 10 pt text line


class _Doc:
    def __init__(self, pdf, title):
        self.pdf, self.title, self.fig, self.y, self.page = pdf, title, None, 0, 0
        self._new()

    def _new(self):
        if self.fig:
            self.pdf.savefig(self.fig); plt.close(self.fig)
        self.page += 1
        self.fig = plt.figure(figsize=A4)
        self.fig.text(LEFT, 0.03, self.title, size=8, color='#888')
        self.fig.text(RIGHT, 0.03, str(self.page), size=8, color='#888', ha='right')
        self.y = 0.95

    def need(self, h):
        if self.y - h < 0.06:
            self._new()

    def heading(self, text, size=13):
        self.need(LINE * 3)
        self.y -= LINE * 0.6
        self.fig.text(LEFT, self.y, text, size=size, weight='bold', va='top')
        self.y -= LINE * (size / 10 + 0.6)

    def para(self, text, indent=0.0, width=95, **kw):
        lines = textwrap.wrap(text, width - int(indent * 100)) or ['']
        self.need(LINE * len(lines))
        self.fig.text(LEFT + indent, self.y, '\n'.join(lines), size=10, va='top', linespacing=1.35, **kw)
        self.y -= LINE * len(lines) * 1.0 + LINE * 0.4

    def table(self, rows):
        for k, v in rows:
            lines = textwrap.wrap(str(v), 62) or ['']
            self.need(LINE * len(lines))
            self.fig.text(LEFT, self.y, k, size=10, weight='bold', va='top')
            self.fig.text(LEFT + 0.30, self.y, '\n'.join(lines), size=10, va='top', linespacing=1.35)
            self.y -= LINE * len(lines) + LINE * 0.25

    def steps(self, items):
        for i, s in enumerate(items, 1):
            lines = textwrap.wrap(s, 88)
            self.need(LINE * len(lines))
            self.fig.text(LEFT, self.y, f'{i}.', size=10, weight='bold', va='top')
            self.fig.text(LEFT + 0.035, self.y, '\n'.join(lines), size=10, va='top', linespacing=1.35)
            self.y -= LINE * len(lines) + LINE * 0.45

    def image(self, path, h=0.34):
        self.need(h + 0.01)
        img = imread(path)
        ax = self.fig.add_axes([LEFT, self.y - h, RIGHT - LEFT, h])
        ax.imshow(img); ax.set_axis_off()
        self.y -= h + 0.015

    def close(self):
        self.pdf.savefig(self.fig); plt.close(self.fig)


def write(path, title, intro, preview, facts, material=None, steps=(), tips=(), parts=()):
    """facts/parts: (label, value) rows; material: dict from candle.material(); steps/tips: sentences."""
    with PdfPages(path) as pdf:
        d = _Doc(pdf, title)
        d.fig.text(LEFT, d.y, title, size=20, weight='bold', va='top'); d.y -= 0.045
        d.para(intro, color='#444')
        if preview:
            d.image(preview, h=0.45)
        if facts:
            d.heading(tr('Masse und Werte'))
            d.table(facts)
        d._new()  # page 1: picture and values; the instructions start on page 2
        if parts:
            d.heading(tr('Teile und Material'))
            d.table(parts)
        if material:
            d.need(LINE * 9)  # keep the material block on one page
            d.heading({'Silikon': tr('Benötigtes Silikon'), 'Wachs': tr('Benötigtes Wachs')}.get(material['Art'], tr('Benötigter Beton / Zement')))
            w = weight
            rows = [(tr('Volumen'), f"{material['cm3']} cm³ ≈ {w(material['g'])}"),
                    (tr('Mit 10 % Reserve'), f"{material['Reserve_cm3']} cm³ ≈ {w(material['Reserve_g'])}")]
            if 'Ohne_cm3' in material:
                rows.append((tr('Ohne Spareinsatz'), f"{material['Ohne_cm3']} cm³ ≈ {w(material['Ohne_g'])}"))
            if material['Art'] == 'Silikon':
                rows.append((tr('Bei Mischverhältnis 1:1'), tr('je {h} Komponente A und B', h=w(material['Reserve_g'] / 2))))
            rows.append((tr('Gerechnet mit'), tr('{d} g/cm³ (Dichte); andere Mischungen weichen etwas ab', d=num(material['Dichte']))))
            d.table(rows)
        if steps:
            d.heading(tr('Schritt für Schritt'))
            d.steps(steps)
        if tips:
            d.heading(tr('Tipps und Sicherheit'))
            for s in tips:
                d.para('• ' + s, indent=0.01)
        d.close()
