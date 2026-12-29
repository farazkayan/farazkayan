"""Builds the animated banners in assets/ from the portfolio's own dots, photo and typeface.

    pip install fonttools brotli uharfbuzz pillow
    python scripts/build_banners.py <path to the portfolio repo>

Text is drawn as outlines and nothing is loaded from elsewhere, so the banners
look the same everywhere. scripts/activity.mjs draws the contribution chart.
"""
import io, json, math, struct, sys
from pathlib import Path

import uharfbuzz as hb
from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw

SITE = Path(sys.argv[1])
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'assets'

SKY, SNOW, INK, PINE, TULIP = '#9cc3f5', '#f3f6fa', '#101827', '#12332b', '#f4a9bf'


# ---------------------------------------------------------------- type

def load_font(name):
    font = TTFont(SITE / 'public/fonts' / f'{name}.woff2')
    font.flavor = None
    buf = io.BytesIO()
    font.save(buf)
    return hb.Face(buf.getvalue())


GROTESK = load_font('familjen-grotesk-latin')
SERIF = load_font('instrument-serif-latin')


def shape(s, size, weight=690, track=0.0, face=GROTESK):
    """Glyph outlines as [(path, x, advance)], in px, baseline at 0."""
    font = hb.Font(face)
    if face is GROTESK:
        font.set_variations({'wght': min(700, weight)})
    buf = hb.Buffer()
    buf.add_str(s)
    buf.guess_segment_properties()
    hb.shape(font, buf, {'kern': True, 'liga': True})
    k = size / face.upem
    x, out = 0.0, []
    for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
        cmds = []
        n = lambda v: f'{v * k:.1f}'.rstrip('0').rstrip('.')
        p = lambda px, py: f'{n(px)} {n(-py)}'
        funcs = hb.DrawFuncs()
        funcs.set_move_to_func(lambda a, b, d: d.append(f'M{p(a, b)}'))
        funcs.set_line_to_func(lambda a, b, d: d.append(f'L{p(a, b)}'))
        funcs.set_quadratic_to_func(lambda a, b, a2, b2, d: d.append(f'Q{p(a, b)} {p(a2, b2)}'))
        funcs.set_cubic_to_func(lambda a, b, a2, b2, a3, b3, d: d.append(f'C{p(a, b)} {p(a2, b2)} {p(a3, b3)}'))
        funcs.set_close_path_func(lambda d: d.append('Z'))
        font.draw_glyph(info.codepoint, funcs, cmds)
        adv = pos.x_advance * k + track * size
        out.append((''.join(cmds), x + pos.x_offset * k, adv))
        x += adv
    return out


def width(s, size, **kw):
    g = shape(s, size, **kw)
    return g[-1][1] + g[-1][2] if g else 0


def text(s, x, y, size, fill=None, anchor='start', cls=None, **kw):
    w = width(s, size, **kw)
    x -= {'start': 0, 'middle': w / 2, 'end': w}[anchor]
    body = ''.join(f'<path transform="translate({gx:.1f})" d="{d}"/>' for d, gx, _ in shape(s, size, **kw) if d)
    a = (f' fill="{fill}"' if fill else '') + (f' class="{cls}"' if cls else '')
    return f'<g{a} transform="translate({x:.1f} {y:.1f})">{body}</g>'


def wrap(s, size, limit, **kw):
    """Even lines: as few as fit the limit, then as narrow as that allows."""
    def fill(room):
        lines, line = [], ''
        for word in s.replace('—', '—\0').replace(' ', ' \0').split('\0'):
            if line and width((line + word).rstrip(), size, **kw) > room:
                lines.append(line.rstrip())
                line = word
            else:
                line += word
        return lines + [line.rstrip()]
    best = fill(limit)
    room = limit
    while room > limit * .5 and len(fill(room - 12)) == len(best):
        room -= 12
        best = fill(room)
    return best


def paragraph(s, x, y, size, limit, leading=1.25, **kw):
    fill = kw.pop('fill', None)
    return ''.join(text(l, x, y + i * size * leading, size, fill=fill, **kw)
                   for i, l in enumerate(wrap(s, size, limit, **kw)))


def pill(s, cx, cy, size, bg, fg, cls='tip'):
    """The site's button: an ellipse that tips."""
    w = width(s, size, weight=560) + size * 3.2
    return (f'<g transform="translate({cx:.1f} {cy:.1f})"><ellipse class="{cls}" rx="{w / 2:.1f}" ry="{size * 1.6:.1f}" fill="{bg}"/>'
            f'{text(s, 0, size * 0.35, size, fill=fg, anchor="middle", weight=560)}</g>')


# ---------------------------------------------------------------- dots

def dots(points):
    """Dots as zero-length strokes with round caps, in tenths of a px. Tiny, and stroke-width sets their size."""
    return ''.join(f'M{round(x * 10)} {round(y * 10)}h1' for x, y in points)


def svg(name, w, h, body, css='', label='', bg=SNOW, r=28):
    still = '@media (prefers-reduced-motion:reduce){*{animation:none!important}.go{display:none}.still{display:inline!important}}'
    doc = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{label}">'
           f'<style>.dot{{fill:none;stroke-linecap:round}}.still{{display:none}}{css}{still}</style>'
           f'<clipPath id="r"><rect width="{w}" height="{h}" rx="{r}"/></clipPath>'
           f'<g clip-path="url(#r)"><rect width="{w}" height="{h}" fill="{bg}"/>{body}</g></svg>')
    (OUT / name).write_text(doc, encoding='utf-8', newline='\n')
    print(f'{name:18} {len(doc) // 1024:4} KB')


def load_portrait():
    raw = (SITE / 'public/halftone-morph.bin').read_bytes()
    v = struct.unpack(f'<{len(raw) // 2}h', raw)
    # x, y, radius in each picture. Scales from src/utils/portraitMorph.ts.
    return [tuple(q / s for q, s in zip(v[i:i + 6], (16, 16, 1000, 16, 16, 1000))) for i in range(0, len(v) - 8, 9)]


def load_logos():
    raw = (SITE / 'public/logo-dots.bin').read_bytes()
    v = struct.unpack(f'<{len(raw) // 2}h', raw)
    n = v[0]
    out = []
    for s in range(3):
        rows = [v[1 + (s * n + i) * 4:5 + (s * n + i) * 4] for i in range(n)]
        out.append([(x / 1e4, y / 1e4, r / 1e5, c) for x, y, r, c in rows if r > 0])
    return out


# ---------------------------------------------------------------- opening

def marquee(items, y, size, fill, seconds, cls, reverse=False, gap=0.42, **kw):
    x, body = 0.0, ''
    for it in items:
        body += text(it, x, 0, size, **kw)
        x += width(it, size, **kw) + size * gap
        body += f'<circle cx="{x + size * .15:.1f}" cy="{-size * .29:.1f}" r="{size * .15:.1f}"/>'
        x += size * (.3 + gap)
    reps = math.ceil(1200 / x) + 1
    css = (f'@keyframes {cls}{{to{{transform:translateX({-x:.1f}px)}}}}'
           f'.{cls}{{animation:{cls} {seconds}s linear infinite{" reverse" if reverse else ""}}}')
    row = f'<g id="{cls}-r">{body}</g>' + ''.join(f'<use href="#{cls}-r" x="{x * i:.1f}"/>' for i in range(1, reps))
    return f'<g transform="translate(0 {y})" fill="{fill}"><g class="{cls}">{row}</g></g>', css


def hero():
    W, H, STAGE, T = 1200, 640, 540, 14
    k = STAGE / 960
    ax, bx = -6, 860 - 336 * k
    groups = {}
    for d in load_portrait():
        ra, rb = d[2] * k * 2, d[5] * k * 2
        if max(ra, rb) < .5:
            continue
        a, b = (ax + d[0] * k, d[1] * k), (bx + d[3] * k, d[4] * k)
        groups.setdefault((round(ra * 2) / 2, round(rb * 2) / 2), []).append((a, b))
    go = still = ''
    ease = 'fill="freeze" calcMode="spline" keyTimes="0;1" keySplines=".6 0 .2 1"'
    for i, ((qa, qb), pts) in enumerate(sorted(groups.items())):
        a, b = dots(p[0] for p in pts), dots(p[1] for p in pts)
        wa, wb = max(qa, .1) * 10, max(qb, .1) * 10
        lag = (i * 7 % 11) / 11 * .7
        # Out at 5.2s, back at 11.6s, every 14s. Each trip only names where it is going.
        there = f'id="g{i}" begin="{5.2 + lag:.2f}s;h{i}.end+{T - 6.4 - 1.8:.1f}s" dur="1.8s" {ease}'
        back = f'id="h{i}" begin="g{i}.end+4.6s" dur="1.8s" {ease}'
        size = lambda times, to: f'<animate attributeName="stroke-width" begin="{times}" dur="1.8s" to="{to:.0f}" {ease}/>'
        go += (f'<path stroke-width="{wa:.0f}" d="{a}"><animate attributeName="d" to="{b}" {there}/><animate attributeName="d" to="{a}" {back}/>'
               + size(f'g{i}.begin', wb) + size(f'h{i}.begin', wa) + '</path>')
        still += f'<path stroke-width="{wa:.0f}" d="{a}"/>'
    x = 372
    one = (text('Faraz Kayan', x, 208, 136, track=-.035) + text('Haque', x, 330, 136, track=-.035)
           + text('Student & builder', x + 4, 388, 28, weight=560)
           + f'<circle cx="{x + 4 + width("Student & builder", 28, weight=560) + 18:.1f}" cy="379" r="5"/>'
           + text('Dhaka, Bangladesh', x + 4 + width('Student & builder', 28, weight=560) + 36, 388, 28, weight=560)
           + paragraph('I see something that doesn’t exist, and I decide to build it.', x + 4, 436, 34, 640, weight=440, track=-.01))
    two = (text('still curious.', 64, 268, 112, track=-.035)
           + paragraph('Building software, technical experiments, and small independent ventures—learning by making real things work.',
                       68, 326, 30, 540, 1.32, weight=440))
    mq, css = marquee(['Software', 'Systems', 'Independent Ventures'], 612, 64, INK, 22, 'mq', track=-.03)
    css += (f'@keyframes one{{0%,37%{{opacity:1;transform:none}}43%,89%{{opacity:0;transform:translateX(40px)}}96%,100%{{opacity:1;transform:none}}}}'
            f'@keyframes two{{0%,46%{{opacity:0;transform:translateX(-40px)}}53%,81%{{opacity:1;transform:none}}87%,100%{{opacity:0;transform:none}}}}'
            f'.one{{animation:one {T}s infinite}}.two{{opacity:0;animation:two {T}s infinite}}')
    svg('hero.svg', W, H,
        f'<g class="dot" stroke="{INK}" transform="scale(.1)"><g class="go">{go}</g><g class="still">{still}</g></g>'
        f'<g fill="{INK}"><g class="one">{one}</g><g class="two">{two}</g></g>{mq}',
        css, 'Faraz Kayan Haque. Student and builder, Dhaka, Bangladesh.', SKY)


# ---------------------------------------------------------------- projects

def shimmer(points, size, cx, cy, colours, seconds=5):
    """A swell that rolls across a logo from corner to corner."""
    bands = {}
    for x, y, r, c in points:
        band = round((x * .8 + y * .6 + .7) * 16)
        bands.setdefault((band, c, round(r * size * 2 * 2)), []).append((cx + x * size, cy + y * size))
    return ''.join(f'<path stroke="{colours[c]}" style="--w:{w * 5}px;--d:{band / 24 * seconds * .5 - seconds:.2f}s" d="{dots(p)}"/>'
                   for (band, c, w), p in sorted(bands.items()))


SHIMMER = ('@keyframes swell{0%,38%,100%{stroke-width:var(--w)}18%{stroke-width:calc(var(--w)*.42)}}'
           '.swell path{stroke-width:var(--w);animation:swell 5s var(--d) ease-in-out infinite}')


def project(name, title, quote, bg, fg, art, css, flip=False):
    W, H = 1200, 360
    x = 560 if flip else 64
    lines = wrap(f'“{quote}”', 33, 560, weight=560, track=-.012)
    top = H / 2 - (96 * .7 + 26 + len(lines) * 41) / 2 + 96 * .7
    body = text(title, x - 4, top, 104, fill=fg, track=-.04)
    body += ''.join(text(l, x, top + 58 + i * 41, 33, fill=fg, weight=560, track=-.012) for i, l in enumerate(lines))
    svg(name, W, H, f'<g class="dot" transform="scale(.1)">{art}</g>{body}', css, title, bg)


def projects():
    mesh, avero, nexus = load_logos()
    # SoundMesh's five bars play
    size, cx, cy = 400, 930, 180
    bars = {}
    for x, y, r, _ in mesh:
        bars.setdefault(round((x + .4) / .2), {}).setdefault(round(r * size * 4), []).append((x * size, y * size))
    art = ''
    for b, groups in sorted(bars.items()):
        art += f'<g transform="translate({cx * 10} {cy * 10})"><g class="bar b{b}">' + ''.join(
            f'<path stroke="#222" stroke-width="{w * 5}" d="{dots(p)}"/>' for w, p in groups.items()) + '</g></g>'
    css = ('@keyframes play{0%,100%{transform:scaleY(1)}20%{transform:scaleY(.62)}45%{transform:scaleY(.94)}70%{transform:scaleY(.5)}}'
           '.bar{animation:play 2.6s ease-in-out infinite}'
           + ''.join(f'.b{i}{{animation-delay:{-i * .47:.2f}s;animation-duration:{2.3 + (i * 7 % 5) * .17:.2f}s}}' for i in range(5)))
    project('soundmesh.svg', 'SoundMesh', 'We wanted to watch a movie. We had 5 phones, but not a single speaker. So we made our own.',
            '#f4f3ee', '#222222', art, css)
    project('avero.svg', 'Avero', 'I had made a lot of memories with my best friend and wished I could relive them.',
            '#161616', '#f1e9d8', f'<g class="swell">{shimmer(avero, 300, 270, 180, ["#c9a35f"])}</g>', SHIMMER, flip=True)
    project('nexus.svg', 'Nexus', 'This doesn’t exist. I need it. It would make my life faster. So I’ll build it.',
            '#6839bd', '#ffffff', f'<g class="swell">{shimmer(nexus, 300, 940, 180, ["#2b1a4d", "#b394fd", "#5ef5e8", "#8fb0ff"])}</g>', SHIMMER)


# ---------------------------------------------------------------- ventures

def halftone_photo(path, box, cols, colours):
    """A photo as coloured dots: bigger where it is darker."""
    w, h = box
    im = Image.open(path).convert('RGB')
    step = w / cols
    rows = round(h / (step * .866))
    small = im.resize((cols, rows), Image.LANCZOS)
    flat = small.quantize(colours, kmeans=3).convert('RGB')
    groups = {}
    for j in range(rows):
        for i in range(cols):
            c = flat.getpixel((i, j))
            lum = sum(v * m for v, m in zip(small.getpixel((i, j)), (.3, .59, .11))) / 255
            r = round((1.2 - .3 * lum) * 6) / 6
            groups.setdefault((c, r), []).append(((i + (.75 if j % 2 else .25)) * step, (j + .5) * step * .866))
    return ''.join(f'<path stroke="#{c[0]:02x}{c[1]:02x}{c[2]:02x}" stroke-width="{r * step * 10:.0f}" d="{dots(p)}"/>'
                   for (c, r), p in groups.items())


def ventures():
    W, H = 592, 420
    pw, ph = 168, 224
    photo = halftone_photo(SITE / 'public/ventures/sawah-frame.webp', (pw, ph), 64, 28)
    fx, fy = 142, H / 2
    frame = (f'<g transform="translate({fx} {fy})"><g class="hang">'
             f'<rect x="{-pw / 2 - 30}" y="{-ph / 2 - 16}" width="{pw + 60}" height="{ph + 64}" fill="#000" opacity=".22" rx="6"/>'
             f'<rect class="wood" x="{-pw / 2 - 30}" y="{-ph / 2 - 30}" width="{pw + 60}" height="{ph + 60}" fill="#1c1b18"/>'
             f'<rect x="{-pw / 2 - 18}" y="{-ph / 2 - 18}" width="{pw + 36}" height="{ph + 36}" fill="#fbf8ec"/>'
             f'<g class="dot" transform="translate({-pw / 2} {-ph / 2}) scale(.1)">{photo}</g></g></g>')
    x = 302
    body = (frame + text('SAWAH', x, 186, 96, fill='#f5f0dc', face=SERIF)
            + text('Your photos.', x + 2, 234, 40, fill='#f5f0dc', face=SERIF)
            + text('Given a place.', x + 2, 276, 40, fill='#f5f0dc', face=SERIF))
    svg('sawah.svg', W, H, body,
        '@keyframes wood{0%,42%{fill:#1c1b18}50%,92%{fill:#f5f0dc}100%{fill:#1c1b18}}.wood{animation:wood 9s infinite}'
        '@keyframes hang{0%,100%{transform:rotate(-1.6deg)}50%{transform:rotate(1.6deg)}}.hang{transform-origin:0 -190px;animation:hang 6s ease-in-out infinite}',
        'SAWAH. Your photos. Given a place.', '#2e3328')
    x = 44
    body = (text('Volvello', x - 2, 154, 100, fill='#1b1917', track=-.04)
            + text('Digital Products', x, 226, 62, fill='#2f5bea', track=-.035)
            + pill('Explore Digital Products', x + 192, 318, 26, '#2f5bea', '#ffffff'))
    svg('volvello.svg', W, H, body,
        '@keyframes tip{0%,55%,100%{transform:none}70%{transform:rotate(-5deg) scale(1.05)}85%{transform:rotate(3deg)}}.tip{animation:tip 5s ease-in-out infinite}',
        'Volvello Digital Products', '#faf5e8')


# ---------------------------------------------------------------- feedback loop

STEPS = [('Break', 'Try something until it inevitably breaks.'),
         ('Investigate', 'Check the docs and work out what went wrong.'),
         ('Fix', 'Actually fix it.'),
         ('Learn', 'Figure out why it broke in the first place.'),
         ('Improve', 'Try not to do that again.')]
FALL = [(-4, 17, -13), (8, -15, 17), (15, 24, -24), (26, -6, 11), (40, 28, 34)]


def loop():
    W, H, T, FG = 1200, 420, 16, '#e4f1ea'
    one = T / len(STEPS)
    pc = lambda s: f'{s / T * 100:.2f}%'
    css = (f'@keyframes on{{0%{{opacity:0}}{pc(.12)}{{opacity:1}}{pc(one - .12)}{{opacity:1}}{pc(one)},100%{{opacity:0}}}}'
           f'@keyframes tab{{0%{{fill:{FG};opacity:.55}}{pc(.2)}{{fill:{TULIP};opacity:1}}{pc(one - .1)}{{fill:{TULIP};opacity:1}}{pc(one + .1)},100%{{fill:{FG};opacity:.55}}}}'
           f'.step{{opacity:0;animation:on {T}s infinite}}.tab{{animation:tab {T}s infinite;opacity:.55}}.l path{{transform-box:fill-box;transform-origin:50% 80%}}')
    css += (f'@keyframes scan{{0%,{pc(.3)},{pc(1.1)},{pc(1.5)},{pc(2.3)},100%{{transform:none;fill:{FG}}}{pc(.65)},{pc(1.85)}{{transform:translateY(-14px) scale(1.08);fill:{TULIP}}}}}'
            f'@keyframes rise{{0%,{pc(.15)}{{transform:translateY(190px)}}{pc(.85)},100%{{transform:none}}}}'
            f'@keyframes grow{{0%,{pc(.2)}{{transform:scale(.45)}}{pc(1.1)},100%{{transform:scale(1)}}}}')
    body = text('How I build & learn', 64, 82, 40, fill=FG, track=-.02) + text('the feedback loop', 1136, 82, 28, fill=FG, anchor='end', weight=440)
    xs = 64
    for i, (word, line) in enumerate(STEPS):
        delay = i * one - T
        size = 176 if word != 'Investigate' else 164
        letters = ''
        for k, (d, gx, _) in enumerate(shape(word, size, track=-.03)):
            wait = delay + k * .07
            if word in ('Break', 'Fix'):
                tx, ty, ro = FALL[k]
                broken, whole = f'transform:translate({tx}px,{ty}px) rotate({ro}deg)', 'transform:none'
                a, b = (whole, broken) if word == 'Break' else (broken, whole)
                key = f'{word[0]}{k}'
                css += f'@keyframes {key}{{0%,{pc(.55)}{{{a}}}{pc(.95)},100%{{{b}}}}}.{key}{{animation:{key} {T}s {wait:.2f}s infinite cubic-bezier(.3,1.5,.5,1)}}'
                letters += f'<g transform="translate({gx:.1f})"><path class="{key}" d="{d}"/></g>'
            else:
                kind = {'Investigate': 'scan', 'Learn': 'rise', 'Improve': 'grow'}[word]
                step = k * (.09 if kind != 'grow' else .07)
                grow = f' scale({.52 + k * .08:.2f})' if kind == 'grow' else ''
                if kind == 'grow':
                    gx = sum(a * (.52 + j * .08) for j, (_, _, a) in enumerate(shape(word, size, track=-.03)[:k]))
                origin = 'transform-origin:0 100%;' if kind == 'grow' else ''
                letters += (f'<g transform="translate({gx:.1f}){grow}"><path style="{origin}animation:{kind} {T}s {delay + step:.2f}s infinite '
                            f'{"ease-in-out" if kind == "scan" else "cubic-bezier(.2,.8,.2,1)"}" d="{d}"/></g>')
        clip = ' clip-path="url(#c)"' if word == 'Learn' else ''
        first = ' style="animation-delay:%.2fs"' % delay
        body += (f'<g class="step s{i}"{first}><g{clip}><g class="l" fill="{FG}" transform="translate(58 240)">{letters}</g></g>'
                 f'{text(line, 66, 326, 36, fill=FG, weight=440)}</g>')
        w = width(word, 27, weight=600)
        body += f'<g class="tab" style="animation-delay:{delay:.2f}s" fill="{FG}">{text(word, xs, 388, 27, weight=600)}</g>'
        xs += w + 44
    css += '@media (prefers-reduced-motion:reduce){.s0{opacity:1}.tab{opacity:1}}'
    svg('loop.svg', W, H, f'<clipPath id="c"><rect y="96" width="{W}" height="168"/></clipPath>{body}', css,
        'How I build and learn: ' + ', '.join(s[0] for s in STEPS), PINE)


# ---------------------------------------------------------------- tools, cat, name

TOOLS = ['Python', 'TypeScript', 'SQL', 'React', 'Vite', 'Tailwind CSS', 'React Router', 'Leaflet', 'React Leaflet', 'HTML',
         'Supabase', 'PostgreSQL', 'Supabase Edge Functions', 'Deno', 'Cloudflare Pages', 'Cloudflare Workers', 'Backblaze B2',
         'Wrangler', 'Flutter', 'Dart', 'Kotlin', 'Android Studio', 'Android Native Development', 'Swift', 'Networking / TCP',
         'Audio Engineering', 'Synchronization', 'Android Debugging / ADB', 'Testing / Contract Testing', 'Git', 'GitHub',
         'Playwright', 'ESLint', 'Kilo Code', 'Claude', 'Gemini', 'NVIDIA NIM', 'LM Studio']


def tools():
    third = math.ceil(len(TOOLS) / 3)
    body, css = '', ''
    for i, (fill, secs) in enumerate([(SNOW, 58), (SKY, 66), (TULIP, 62)]):
        row, c = marquee(TOOLS[i * third:(i + 1) * third], 92 + i * 76, 54, fill, secs, f'r{i}', reverse=i == 1, track=-.03)
        body, css = body + row, css + c
    svg('tools.svg', 1200, 290, body, css, 'Tools I use: ' + ', '.join(TOOLS), INK)


def cat():
    css = ('@keyframes look{0%,14%,100%{transform:none}20%,38%{transform:translate(4.5px,-1px)}46%,62%{transform:translate(-4px,1.5px)}70%,86%{transform:translate(1px,-3.5px)}}'
           '@keyframes blink{0%,46%,49%,92%,95%,100%{transform:none}47.5%,93.5%{transform:scaleY(.08)}}'
           '@keyframes ear{0%,76%,84%,100%{transform:none}80%{transform:rotate(-7deg)}}'
           '.look{animation:look 8s ease-in-out infinite}.eye{transform-box:fill-box;transform-origin:center;animation:blink 6s infinite}'
           '.ear{transform-origin:40px 42px;animation:ear 5s infinite}')
    eye = lambda x: f'<g class="eye"><circle cx="{x}" cy="63" r="7.5" fill="#fff"/><circle class="look" cx="{x}" cy="63" r="3.6" fill="{INK}"/></g>'
    face = (f'<path class="ear" d="M32 54 28 24l23 15" fill="{INK}"/><path d="M88 54l4-30-23 15" fill="{INK}"/>'
            f'<ellipse cx="60" cy="66" rx="34" ry="29" fill="{INK}"/>{eye(46)}{eye(74)}<path d="M57 75h6l-3 3.4z" fill="#ffba23"/>'
            f'<g stroke="{INK}" stroke-width="2" stroke-linecap="round"><path d="M24 68 10 65M24 74 11 76M96 68l14-3M96 74l13 2"/></g>')
    svg('cat.svg', 1200, 300,
        f'<circle cx="190" cy="150" r="122" fill="#ffba23"/><g transform="translate(80 36) scale(1.84)">{face}</g>'
        + text('Cats', 372, 158, 132, fill=INK, track=-.045)
        + text('I love cats. That’s basically the whole explanation.', 378, 216, 35, fill=INK, weight=440), css,
        'Cats. I love cats. That’s basically the whole explanation.', TULIP)


def name():
    W, H, gap = 1200, 387, 9
    glyphs = shape('faraz', 100, weight=700, track=-.01)
    size = 100 * 1130 / (glyphs[-1][1] + glyphs[-1][2])
    # The word as a mask, then one dot per cell, sized by how much of the cell it covers.
    from fontTools.svgLib.path import parse_path
    from fontTools.pens.recordingPen import DecomposingRecordingPen
    from fontTools.pens.basePen import BasePen
    SS = 3
    mask = Image.new('L', (W * SS, H * SS), 0)

    class Flat(BasePen):
        def __init__(self):
            super().__init__(None)
            self.rings = []
        def _moveTo(self, p): self.rings.append([p])
        def _lineTo(self, p): self.rings[-1].append(p)
        def _curveToOne(self, a, b, c):
            s = self.rings[-1][-1]
            for i in range(1, 13):
                t = i / 12; u = 1 - t
                self.rings[-1].append(tuple(u**3 * s[k] + 3 * u * u * t * a[k] + 3 * u * t * t * b[k] + t**3 * c[k] for k in (0, 1)))
        def _closePath(self): pass

    from PIL import ImageChops
    base = 360
    for d, gx, _ in shape('faraz', size, weight=700, track=-.01):
        pen = Flat()
        parse_path(d, pen)
        for ring in pen.rings:
            layer = Image.new('L', mask.size, 0)
            ImageDraw.Draw(layer).polygon([((35 + gx + x) * SS, (base + y) * SS) for x, y in ring], fill=255)
            mask = ImageChops.difference(mask, layer)
    cells = mask.resize((W // gap, H // gap), Image.BOX)
    bands = {}
    for j in range(cells.height):
        for i in range(cells.width):
            c = cells.getpixel((i, j)) / 255
            if c > .06:
                bands.setdefault((i // 3, round(math.sqrt(c) * gap * 1.02 * 2)), []).append(((i + .5) * gap, (j + .5) * gap))
    art = ''.join(f'<path style="--w:{w * 5}px;animation-delay:{b * .07 - 6:.2f}s" d="{dots(p)}"/>' for (b, w), p in sorted(bands.items()))
    css = (f'@keyframes wave{{0%,30%,100%{{transform:none;stroke:{SKY};stroke-width:var(--w)}}8%{{transform:translateY(-130px);stroke:{TULIP};stroke-width:calc(var(--w)*.7)}}18%{{transform:translateY(40px);stroke:{SKY}}}}}'
           '.wave path{stroke-width:var(--w);animation:wave 6s ease-in-out infinite}')
    svg('name.svg', W, H, f'<g class="dot wave" stroke="{SKY}" transform="scale(.1)">{art}</g>', css, 'faraz', INK)


def glyph_sheet():
    """Outlines for scripts/activity.mjs, which runs on GitHub without a font."""
    sheet = {'digits': [], 'months': {}, 'unit': {}}
    for n in '0123456789':
        d, _, a = shape(n, 58, track=-.02)[0]
        sheet['digits'].append([d, round(a, 1)])
    joined = lambda s, size, w: [[d, round(x, 1)] for d, x, _ in shape(s, size, weight=w, track=-.015 if size > 30 else 0) if d]
    sheet['unit'] = joined('contributions in the last year', 58, 690)
    for m in 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split():
        sheet['months'][m] = joined(m, 22, 500)
    (ROOT / 'scripts/glyphs.json').write_text(json.dumps(sheet, separators=(',', ':')), encoding='utf-8', newline='\n')


if __name__ == '__main__':
    OUT.mkdir(exist_ok=True)
    for make in (hero, projects, ventures, loop, tools, cat, name, glyph_sheet):
        make()
