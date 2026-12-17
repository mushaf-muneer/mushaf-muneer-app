#!/usr/bin/env python3
"""يقارن شجرة النشر بالموقع الحي ويطبع كل ملف هيتغيّر — قبل ما النشر يحصل.

الاستخدام: deploy_diff.py <deploy_public_dir> [site_url]
الخروج دايماً 0 (تحذير مش بوابة) — البوابات في publish.sh.
"""
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.request

DEP = sys.argv[1] if len(sys.argv) > 1 else '/downloads/deploy/public'
SITE = (sys.argv[2] if len(sys.argv) > 2 else 'https://mushaf-muneer.web.app').rstrip('/')
TEXT_EXT = {'.html', '.js', '.css', '.json', '.webmanifest', '.svg', '.txt', '.xml'}
SKIP_PREFIX = ('app/b/',)  # الحزم الثابتة immutable — مالهاش داعي تتقارن كل نشر


def live_path(rel):
    if rel == 'index.html':
        return '/'
    if rel.endswith('.html'):          # cleanUrls: /x.html بيرجّع 301 لـ/x
        return '/' + rel[:-5]
    return '/' + rel


def fetch(rel):
    url = SITE + live_path(rel) + '?cb=1'
    req = urllib.request.Request(url, headers={'User-Agent': 'deploy-diff'})
    try:
        with urllib.request.urlopen(req, timeout=20) as f:
            return f.read()
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        return None
    except Exception:
        return None


STAMP = re.compile(rb'<!--\s*dashboard-stamp:.*?-->\n?')


def strip_stamp(rel, b):
    # سطر الختم بيتغيّر كل نشر، فمش «تغيير» يستاهل يظهر في التقرير
    return STAMP.sub(b'', b, count=1) if rel == 'dashboard.html' else b


def sha(b):
    return hashlib.sha256(b).hexdigest()


def human(n):
    return '%.1f KB' % (n / 1024.0) if n >= 1024 else '%d بايت' % n


def summary(rel, old, new):
    """سطر واحد يوصف التغيير."""
    ext = os.path.splitext(rel)[1].lower()
    if ext == '.json':
        try:
            a, b = json.loads(old.decode('utf-8')), json.loads(new.decode('utf-8'))
            bits = []
            if isinstance(a, dict) and isinstance(b, dict):
                for k in ('version', 'versionCode'):
                    if k in a or k in b:
                        bits.append('%s %s → %s' % (k, a.get(k, '—'), b.get(k, '—')))
                if 'defaults' in a or 'defaults' in b:
                    da, db = a.get('defaults') or {}, b.get('defaults') or {}
                    bits.append('مفاتيح %d → %d' % (len(da), len(db)))
            return ' · '.join(bits) if bits else '%s → %s' % (human(len(old)), human(len(new)))
        except Exception:
            pass
    if ext in TEXT_EXT:
        try:
            a = old.decode('utf-8').splitlines()
            b = new.decode('utf-8').splitlines()
            import difflib
            add = rem = 0
            for line in difflib.unified_diff(a, b, lineterm='', n=0):
                if line.startswith('+') and not line.startswith('+++'):
                    add += 1
                elif line.startswith('-') and not line.startswith('---'):
                    rem += 1
            if add or rem:
                return '+%d/−%d سطر' % (add, rem)
            return '%s → %s' % (human(len(old)), human(len(new)))
        except Exception:
            pass
    return '%s → %s' % (human(len(old)), human(len(new)))


def main():
    rows = []
    same = 0
    for root, _, files in os.walk(DEP):
        for f in sorted(files):
            p = os.path.join(root, f)
            rel = os.path.relpath(p, DEP).replace(os.sep, '/')
            if rel.startswith(SKIP_PREFIX):
                continue
            new = open(p, 'rb').read()
            old = fetch(rel)
            if old is None:
                rows.append(('جديد', rel, human(len(new))))
            elif sha(strip_stamp(rel, old)) != sha(strip_stamp(rel, new)):
                rows.append(('متغيّر', rel, summary(rel, old, new)))
            else:
                same += 1
    print('=== اللي هيتغيّر على الموقع في النشر ده (مقارنة بالحي) ===')
    if not rows:
        print('  مفيش أي ملف هيتغيّر — الشجرة مطابقة للموقع الحي (%d ملف).' % same)
        return
    w = max(len(r[1]) for r in rows)
    for kind, rel, s in sorted(rows, key=lambda r: (r[0] != 'متغيّر', r[1])):
        print('  %-8s %-*s  %s' % (kind, w, rel, s))
    print('  — %d ملف هيتغيّر، %d من غير تغيير.' % (len(rows), same))


if __name__ == '__main__':
    main()
