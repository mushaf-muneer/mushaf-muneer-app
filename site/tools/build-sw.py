#!/usr/bin/env python3
"""يولّد PRECACHE في sw.js من نفس أرقام ?v= اللي في الصفحات.

ليه: الصفحات بتحمّل /assets/site.js?v=N، ولو الـprecache فيه رقم قديم،
أول زيارة أوفلاين بتاخد نسخة قديمة من الكود من الكاش.

الاستخدام:
  python3 tools/build-sw.py          # يكتب (وبيزوّد رقم الـCACHE لو اتغيّر حاجة)
  python3 tools/build-sw.py --check  # يتحقق بس
"""
import argparse, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SW = ROOT / 'sw.js'
PAGES = ['index.html', 'install.html', 'privacy.html', 'sources.html', 'delete-data.html', 'delete-account.html']


def wanted():
    """أعلى رقم ?v= لكل أصل من الصفحات المنشورة"""
    vers = {}
    for name in PAGES:
        p = ROOT / name
        if not p.is_file():
            continue
        s = p.read_text(encoding='utf-8', errors='replace')
        for m in re.finditer(r'(?:/)?assets/([a-z0-9._-]+)\?v=(\d+)', s):
            f, v = m.group(1), int(m.group(2))
            vers[f] = max(vers.get(f, 0), v)
    return vers


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--check', action='store_true')
    a = ap.parse_args()

    sw = SW.read_text(encoding='utf-8')
    m = re.search(r"var PRECACHE = \[(.*?)\];", sw, re.S)
    if not m:
        print('مفيش PRECACHE في sw.js', file=sys.stderr); return 2
    entries = re.findall(r"'([^']+)'", m.group(1))
    vers = wanted()

    fixed, changed = [], []
    for e in entries:
        mm = re.match(r'^(/assets/([a-z0-9._-]+))\?v=(\d+)$', e)
        if mm and mm.group(2) in vers:
            new = '%s?v=%d' % (mm.group(1), vers[mm.group(2)])
            if new != e:
                changed.append((e, new))
            fixed.append(new)
        else:
            fixed.append(e)

    if not changed:
        print('PRECACHE مطابق للصفحات ✓')
        return 0
    if a.check:
        for old, new in changed:
            print('  مش مطابق: %s → %s' % (old, new), file=sys.stderr)
        return 1

    body = m.group(1)
    for old, new in changed:
        body = body.replace("'%s'" % old, "'%s'" % new)
    sw = sw[:m.start(1)] + body + sw[m.end(1):]
    cm = re.search(r"var CACHE = 'mushaf-site-v(\d+)';", sw)
    if cm:
        sw = sw.replace(cm.group(0), "var CACHE = 'mushaf-site-v%d';" % (int(cm.group(1)) + 1))
        print('CACHE → mushaf-site-v%d' % (int(cm.group(1)) + 1))
    SW.write_text(sw, encoding='utf-8')
    for old, new in changed:
        print('  %s → %s' % (old, new))
    return 0


if __name__ == '__main__':
    sys.exit(main())
