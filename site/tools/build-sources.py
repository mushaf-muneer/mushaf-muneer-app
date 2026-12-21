#!/usr/bin/env python3
"""يولّد قسم الصوت في sources.html من data/sources-audio.json.

الاستخدام:  python3 tools/build-sources.py [--check]
  بلا --check : بيكتب القسم جوه sources.html بين العلامتين AUTO:audio:start / AUTO:audio:end
  --check     : بيتأكد إن الصفحة مطابقة للملف ومابيكتبش حاجة (كود خروج 1 لو مختلفة)

مفيش تعديل يدوي على قسم الصوت — عدّل الـJSON وبعدها شغّل الأمر.
"""
import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / 'data' / 'sources-audio.json'
PAGE = ROOT / 'sources.html'
START = '<!-- AUTO:audio:start -->'
END = '<!-- AUTO:audio:end -->'


def e(v):
    return html.escape(str(v), quote=True)


def license_tag(item):
    lic = item.get('license') or ''
    if item.get('license_file'):
        return '<a class="tag tag--lic" href="%s">%s</a>' % (e(item['license_file']), e(lic))
    if item.get('license_url'):
        return '<a class="tag tag--lic" href="%s" target="_blank" rel="noopener">%s</a>' % (e(item['license_url']), e(lic))
    return '<span class="tag tag--own">%s</span>' % e(lic)


def bundled_card(item):
    rows = []
    if item.get('author'):
        rows.append('<div><dt>صاحب العمل</dt><dd>%s</dd></div>' % e(item['author']))
    if item.get('source_url'):
        su = str(item['source_url']).strip()
        if re.match(r'^https?://', su):
            rows.append('<div><dt>المصدر</dt><dd><a href="%s" target="_blank" rel="noopener">%s</a></dd></div>'
                        % (e(su), e(item.get('source_label') or su)))
        else:
            # مش رابط: بنعرضه كنص عادي، عشان ميبقاش فيه href بيروح على 404
            rows.append('<div><dt>المصدر</dt><dd>%s</dd></div>' % e(item.get('source_label') or su))
    rows.append('<div><dt>الرخصة</dt><dd>%s%s</dd></div>' % (
        e(item['license']),
        ' — <a href="%s" target="_blank" rel="noopener">نص الرخصة</a>' % e(item['license_url']) if item.get('license_url') else ''))
    rows.append('<div><dt>الاستخدام</dt><dd>%s</dd></div>' % e(item.get('usage', '')))
    note = ''
    if item.get('internal_copies'):
        note = ('<p class="src-note">نسخ داخلية في البناء: '
                + ' · '.join('<code dir="ltr">%s</code>' % e(c) for c in item['internal_copies'])
                + '</p>')
    return ('<article class="src-item">'
            '<div class="src-item__head"><h3>%s</h3><div class="src-tags">%s'
            '<span class="tag tag--where">في التطبيق</span></div></div>'
            '<div class="src-meta">%s</div>%s</article>') % (
        e(item['title']), license_tag(item), ''.join(rows), note)


def stream_card(item):
    rows = ['<div><dt>المصدر</dt><dd><a href="%s" target="_blank" rel="noopener">%s</a></dd></div>'
            % (e(item['source_url']), e(item.get('source_label') or item['source_url']))]
    if item.get('rights'):
        rows.append('<div><dt>الحقوق</dt><dd>%s</dd></div>' % e(item['rights']))
    rows.append('<div><dt>الاستخدام</dt><dd>%s</dd></div>' % e(item.get('usage', '')))
    attr = ''
    if item.get('attribution'):
        attr = ('<div class="src-attr"><span class="src-attr__label">نص الإسناد المستخدم</span>'
                '<pre class="src-attr__text" dir="rtl">%s</pre></div>' % e(item['attribution']))
    return ('<article class="src-item">'
            '<div class="src-item__head"><h3>%s</h3><div class="src-tags">'
            '<span class="tag tag--lic">%s</span>'
            '<span class="tag tag--where">بث — مش ملف جوه التطبيق</span></div></div>'
            '<div class="src-meta">%s</div>%s</article>') % (
        e(item['title']), e(item['license']), ''.join(rows), attr)


def render(data):
    bundled = data['items']
    streams = data.get('not_bundled', [])
    cards = [bundled_card(i) for i in bundled]
    cards += [stream_card(i) for i in streams]
    count = len(bundled)
    # نسخة التطبيق: من version.json لما يكون فيه بناء منشور فعلًا (url + size)،
    # وإلا من describes في الـJSON — عشان الصفحة توصف بناء موجود مش بناء لسه بيتجهّز.
    vj = ROOT / 'version.json'
    d = None
    try:
        cand = json.loads(vj.read_text(encoding='utf-8'))
        if cand.get('url') and cand.get('size'):
            d = cand
    except Exception:
        d = None
    if not d:
        d = data.get('describes') or {}
    ver = d.get('version') or '—'
    code = d.get('version_code', d.get('versionCode'))
    date = d.get('date') or '—'
    copies = sum(len(i.get('internal_copies') or []) for i in bundled)
    ver_line = 'نسخة التطبيق المنشورة %s%s — القائمة دي بتوصف %d عمل صوتي مضمّن في %d ملف، ومحدَّثة بتاريخ %s.' % (
        e(ver), (' (versionCode %s)' % e(code)) if code else '', count, copies, e(date))
    head = (
        '      <div class="section-head">\n'
        '        <h2 class="h2">الصوت</h2>\n'
        '        <p class="lead">%d ملف صوت جوه التطبيق، وكل ملف مكتوب جنبه صاحبه ورخصته. '
        'الاستماع للتلاوات والبث مش ملفات عندنا — بيتسمعوا من مصدرهم مباشرة.</p>\n'
        '        <p class="src-note" dir="rtl">%s</p>\n'
        '      </div>\n' % (count, ver_line)
    )
    grid = '      <div class="src-grid">\n\n        ' + '\n\n        '.join(cards) + '\n\n      </div>\n'
    return head + grid


AUDIO_EXT = ('.mp3', '.ogg', '.wav', '.m4a', '.webm', '.aac', '.flac')


def verify_apk(data, apk_path):
    import zipfile
    with zipfile.ZipFile(apk_path) as z:
        names = sorted(n for n in z.namelist() if n.lower().endswith(AUDIO_EXT))
    expected = set()
    for it in data['items']:
        for c in (it.get('internal_copies') or []):
            expected.add(c.split(' — ')[0].strip())
    missing = [n for n in names if n not in expected]
    extra = sorted(p for p in expected if p not in names)
    print('APK: %s' % apk_path)
    print('ملفات صوت في الـAPK: %d' % len(names))
    print('المغطّى في الصفحة: %d' % len(expected))
    if missing or extra:
        print('❌ مش مطابق:')
        for n in missing:
            print('    في البناء ومش في الصفحة:', n)
        for n in extra:
            print('    في الصفحة ومش في البناء:', n)
        return 1
    print('✓ مطابق')
    return 0


def main():
    data = json.loads(DATA.read_text(encoding='utf-8'))
    if '--verify-apk' in sys.argv:
        apk = sys.argv[sys.argv.index('--verify-apk') + 1]
        sys.exit(verify_apk(data, apk))
    page = PAGE.read_text(encoding='utf-8')
    if START not in page or END not in page:
        sys.exit('العلامات AUTO:audio:start / AUTO:audio:end مش موجودة في sources.html')
    new_block = START + '\n' + render(data) + '      ' + END
    pattern = re.compile(re.escape(START) + r'.*?' + re.escape(END), re.S)
    updated = pattern.sub(lambda m: new_block, page, count=1)
    if '--check' in sys.argv:
        if updated != page:
            print('sources.html مش مطابقة لـdata/sources-audio.json')
            sys.exit(1)
        print('مطابقة ✓')
        return
    PAGE.write_text(updated, encoding='utf-8')
    print('اتولّد قسم الصوت: %d ملف مضمّن + %d مصدر بث' % (len(data['items']), len(data.get('not_bundled', []))))


if __name__ == '__main__':
    main()
