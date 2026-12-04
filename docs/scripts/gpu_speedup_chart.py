# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

"""
Make the landing page's GPU chart, docs/source/_static/gpu_speedup.html: how much faster three
large Bloch runs are on an NVIDIA GPU than on the same computer's CPU, as an inline SVG that the
landing page includes with `.. raw:: html`, plus a table of the numbers. Its colours come from
custom.css (.pe-gpu-chart), so it follows the light and dark themes; each bar's tooltip gives its
times.

The numbers are test/run_gpu.py -t's, end to end, each run in a new process (December 2026): a
laptop with a GeForce GTX 1650 and 12 CPU threads, and a desktop with a GeForce RTX 5070 Ti and
24. To change them, edit RUNS and rerun it from anywhere:

    python docs/scripts/gpu_speedup_chart.py
"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.normpath(os.path.join(HERE, '..', 'source', '_static', 'gpu_speedup.html'))

RUNS = [  # name, strong beams, laptop speed-up, laptop CPU s, laptop GPU s, desktop speed-up
    ('Paracetamol I', '545', 9.2, 22.05, 2.40, 4.6),
    ('SiAlONa', '687', 10.8, 24.14, 2.24, 5.8),
    ('Paracetamol II', '1,306', 10.6, 93.06, 8.79, 8.7),
]
LAPTOP = 'Laptop: GTX 1650 vs 12 CPU threads'
DESKTOP = 'Desktop: RTX 5070 Ti vs 24 CPU threads'

W = 440                       # drawn at about its own width, in half the landing page
X0, X1, XMAX = 142, 400, 12.0
Y0, PITCH, BAR, GAP = 62, 50, 14, 2
H = Y0 + len(RUNS) * PITCH + 18


def x(v):
    return X0 + (X1 - X0) * v / XMAX


def bar(y, v, cls, tip):
    '''a bar from the 0x baseline, its data end rounded 4 px'''
    e, r = x(v), 4
    d = (f'M{X0} {y}H{e - r:.1f}Q{e:.1f} {y} {e:.1f} {y + r}V{y + BAR - r}'
         f'Q{e:.1f} {y + BAR} {e - r:.1f} {y + BAR}H{X0}Z')
    return (f'<path class="{cls}" d="{d}"><title>{tip}</title></path>'
            f'<text class="pe-v" x="{e + 6:.1f}" y="{y + 11}">{v:.1f}&#215;</text>')


out = [f'<figure class="pe-gpu-chart"><svg viewBox="0 0 {W} {H}" role="img" '
       'aria-labelledby="pe-gpu-t pe-gpu-d" font-size="14">',
       '<title id="pe-gpu-t">Large Bloch runs are 5 to 11 times faster on an NVIDIA GPU</title>',
       '<desc id="pe-gpu-d">Speed-up of three Bloch runs on the GPU over the same computer\'s CPU, '
       'end to end: on a laptop with a GeForce GTX 1650, 9.2, 10.8 and 10.6 times; on a desktop '
       'with a GeForce RTX 5070 Ti, 4.6, 5.8 and 8.7 times.</desc>']
# legend
out.append(f'<rect class="pe-s1" x="{X0}" y="4" width="12" height="12" rx="3"/>'
           f'<text class="pe-t" x="{X0 + 18}" y="14">{LAPTOP}</text>')
out.append(f'<rect class="pe-s2" x="{X0}" y="22" width="12" height="12" rx="3"/>'
           f'<text class="pe-t" x="{X0 + 18}" y="32">{DESKTOP}</text>')
# grid, ticks, the CPU line
bottom = Y0 + len(RUNS) * PITCH - 14
for t in range(2, 13, 2):
    out.append(f'<line class="pe-g" x1="{x(t):.1f}" x2="{x(t):.1f}" y1="{Y0 - 6}" y2="{bottom}"/>'
               f'<text class="pe-m" x="{x(t):.1f}" y="{bottom + 16}" text-anchor="middle">{t}&#215;</text>')
out.append(f'<line class="pe-g" x1="{X0}" x2="{X0}" y1="{Y0 - 6}" y2="{bottom}"/>')
out.append(f'<line class="pe-cpu" x1="{x(1):.1f}" x2="{x(1):.1f}" y1="{Y0 - 6}" y2="{bottom}"/>')
out.append(f'<text class="pe-m" x="{x(1):.1f}" y="{Y0 - 10}" text-anchor="middle">CPU</text>')
# rows
for i, (name, beams, lap, lcpu, lgpu, desk) in enumerate(RUNS):
    y = Y0 + i * PITCH
    out.append(f'<text class="pe-t" x="{X0 - 10}" y="{y + 12}" text-anchor="end" font-weight="600">{name}</text>'
               f'<text class="pe-m" x="{X0 - 10}" y="{y + 28}" text-anchor="end">{beams} strong beams</text>')
    out.append(bar(y, lap, 'pe-s1', f'{name} on the laptop: {lcpu:.1f} s on 12 CPU threads, '
                                    f'{lgpu:.1f} s on the GTX 1650 ({lap:.1f}x faster)'))
    out.append(bar(y + BAR + GAP, desk, 'pe-s2', f'{name} on the desktop: {desk:.1f}x faster on the '
                                                 f'RTX 5070 Ti than on 24 CPU threads'))
out.append('</svg>')
out.append('<figcaption>Each run end to end, in a new process, against the same computer\'s CPU '
           '(December 2026). Runs with fewer than 400 strong beams stay on the CPU.</figcaption>')
# table view
rows = ''.join(f'<tr><td>{n}</td><td>{b}</td><td>{lc:.1f} s</td><td>{lg:.1f} s</td><td>{l:.1f}&#215;</td>'
               f'<td>{d:.1f}&#215;</td></tr>' for n, b, l, lc, lg, d in RUNS)
out.append('<details><summary>Show the numbers</summary><table class="table"><thead><tr><th>Run</th>'
           '<th>Strong beams</th><th>Laptop CPU</th><th>Laptop GPU</th><th>Laptop speed-up</th>'
           f'<th>Desktop speed-up</th></tr></thead><tbody>{rows}</tbody></table></details></figure>')

with open(OUT, 'w', encoding='utf-8', newline='\n') as f:
    f.write('\n'.join(out) + '\n')
print('wrote', OUT)
