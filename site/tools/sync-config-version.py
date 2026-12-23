#!/usr/bin/env python3
"""يخلي `config/app` يتبع `version.json` — مصدر واحد للنسخة.

ليه: التطبيق بيقرا النسخة من مكانين:
  - version.json            → شاشة التحديث
  - config/app.latest_version_code → شارة «فيه تحديث» على الرئيسية
لو الاتنين اختلفوا، المستخدم بيشوف شارة بتقول فيه تحديث وشاشة بتقول إنت على الأحدث.

الاستخدام:
  python3 tools/sync-config-version.py            # يزامن ويتحقق (بيفشل لو مازال مختلف)
  python3 tools/sync-config-version.py --check    # يتحقق بس من غير كتابة
"""
import argparse, json, sys
from pathlib import Path

sys.path.insert(0, '/downloads/tools')
import fs

ROOT = Path(__file__).resolve().parent.parent
DOC = 'config/app'


def read_cfg():
    st, body = fs.api(fs.FS + '/' + DOC)
    if st != 200:
        print('قراءة %s رجعت %s' % (DOC, st), file=sys.stderr)
        return None
    f = body.get('fields') or {}
    code = f.get('latest_version_code')
    url = f.get('update_url')
    code = int(list(code.values())[0]) if code else None
    url = list(url.values())[0] if url else None
    return code, url


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--check', action='store_true')
    a = ap.parse_args()

    v = json.loads((ROOT / 'version.json').read_text(encoding='utf-8'))
    # لو فيه APK منشور: الرقم هو رقم النسخة الجديدة. لو لسه بيتجهّز: آخر نسخة منشورة فعلًا.
    if v.get('url'):
        want_code = int(v['versionCode'])
        want_url = v['url']
    else:
        want_code = int(v.get('published_version_code') or 0)
        want_url = None
    if not want_code:
        print('version.json مفيهوش published_version_code ولا url — مش عارف أزامن على أنهي رقم.', file=sys.stderr)
        return 2

    cur = read_cfg()
    if cur is None:
        return 2
    cur_code, cur_url = cur
    print('version.json: code=%s url=%s' % (want_code, want_url))
    print('config/app  : code=%s url=%s' % (cur_code, cur_url))

    if cur_code == want_code and (cur_url or None) == want_url:
        print('مطابق ✓')
        return 0
    if a.check:
        print('مش مطابق ✗', file=sys.stderr)
        return 1

    fields = {'latest_version_code': {'integerValue': str(want_code)}}
    fields['update_url'] = {'nullValue': None} if want_url is None else {'stringValue': want_url}
    # نصوص التحديث: لازم تتبع نفس النسخة، وإلا شاشة «لازم تحدّث» بتقول نص إصدار قديم.
    notes = str(v.get('notes') or '').strip()
    if notes:
        fields['update_notes'] = {'stringValue': notes}
    import datetime
    fields['updated_at'] = {'stringValue': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.') + '%03dZ' % (datetime.datetime.now(datetime.timezone.utc).microsecond // 1000)}
    mask = '&'.join('updateMask.fieldPaths=' + k for k in fields)
    st, _ = fs.api(fs.FS + '/' + DOC + '?' + mask, method='PATCH', body={'fields': fields})
    print('PATCH %s → %s' % (DOC, st))
    if st != 200:
        return 2

    cur = read_cfg()
    cur_code, cur_url = cur
    print('بعد المزامنة: code=%s url=%s' % (cur_code, cur_url))
    if cur_code != want_code or (cur_url or None) != want_url:
        print('لسه مش مطابق بعد الكتابة ✗', file=sys.stderr)
        return 1
    print('مطابق بعد المزامنة ✓')
    return 0


if __name__ == '__main__':
    sys.exit(main())
