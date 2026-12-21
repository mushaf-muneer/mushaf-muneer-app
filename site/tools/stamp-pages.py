#!/usr/bin/env python3
"""يختم الصفحات المنشورة بأرقام النسخة وتاريخ البناء — وقت النشر، مش بالجافاسكريبت.

ليه: صفحة الخصوصية بيراجعها Google Play وأي حد بيعمل View Source. لازم الأرقام
تكون مكتوبة في الـHTML نفسه، والصفحة تفضل صح لو الجافاسكريبت واقف.

التوكنات اللي بتتبدّل: {{VERSION}} · {{VERSION_CODE}} · {{RELEASE_DATE}} · {{BUILD_DATE}}

الاستخدام:  python3 tools/stamp-pages.py <deploy-dir> [--build-json PATH]
"""
import argparse, datetime, json, sys
from pathlib import Path

AR_MONTHS = ['يناير', 'فبراير', 'مارس', 'أبريل', 'مايو', 'يونيو',
             'يوليو', 'أغسطس', 'سبتمبر', 'أكتوبر', 'نوفمبر', 'ديسمبر']
ROOT = Path(__file__).resolve().parent.parent


def ar_date(d):
    return '%d %s %d' % (d.day, AR_MONTHS[d.month - 1], d.year)


def parse_iso(s):
    if not s:
        return None
    s = str(s).strip()
    for fmt in ('%Y-%m-%dT%H:%M:%SZ', '%Y-%m-%dT%H:%M:%S', '%Y-%m-%d'):
        try:
            return datetime.datetime.strptime(s[:len(fmt) + 2].strip(), fmt)
        except Exception:
            continue
    try:
        return datetime.datetime.fromisoformat(s.replace('Z', '+00:00'))
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('deploy')
    ap.add_argument('--build-json', default=None)
    a = ap.parse_args()

    out = Path(a.deploy)
    v = json.loads((ROOT / 'version.json').read_text(encoding='utf-8'))
    rel = parse_iso(v.get('date')) or datetime.datetime.utcnow()
    bj = Path(a.build_json) if a.build_json else (out / 'build.json')
    built = rel
    if bj.is_file():
        try:
            b = json.loads(bj.read_text(encoding='utf-8'))
            built = parse_iso(b.get('built_at')) or rel
        except Exception:
            pass

    EN_MONTHS = ['January','February','March','April','May','June','July','August','September','October','November','December']
    def en_date(d):
        return '%d %s %d' % (d.day, EN_MONTHS[d.month - 1], d.year)

    subs = {
        '{{VERSION}}': str(v.get('version') or ''),
        '{{VERSION_CODE}}': str(v.get('versionCode') if v.get('versionCode') is not None else ''),
        '{{RELEASE_DATE}}': ar_date(rel),
        '{{BUILD_DATE}}': ar_date(built),
        '{{RELEASE_DATE_EN}}': en_date(rel),
        '{{BUILD_DATE_EN}}': en_date(built),
    }
    changed, leftovers = [], []
    for page in sorted(out.glob('*.html')):
        s = page.read_text(encoding='utf-8')
        if '{{' not in s:
            continue
        for k, val in subs.items():
            s = s.replace(k, val)
        page.write_text(s, encoding='utf-8')
        changed.append(page.name)
        if '{{' in s:
            leftovers.append(page.name)

    print('ختم الصفحات: %s · %s' % (
        ', '.join(changed) if changed else 'مفيش توكنات',
        ' · '.join('%s=%s' % (k.strip('{}'), val) for k, val in subs.items())))
    if leftovers:
        print('توكنات فاضلة بعد الختم: %s' % ', '.join(leftovers), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
