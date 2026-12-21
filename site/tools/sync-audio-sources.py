#!/usr/bin/env python3
"""يبني قسم الصوت في data/sources-audio.json من سجل التراخيص اللي جوه الـAPK نفسه.

الاستخدام:  python3 tools/sync-audio-sources.py <apk-path> [--write]
  بلا --write : بيطبع ملخص الفرق بس (مفيش كتابة)
  --write     : بيحدّث items في data/sources-audio.json من assets/licences.json

المصدر الوحيد للحقيقة هو assets/licences.json جوه الحزمة: كل ملف صوت مضمّن
عنده lic/author/src/edited. الصفحة بتتولّد من ده بعدين بـ build-sources.py.
"""
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / 'data' / 'sources-audio.json'

LIC_FILE = {
    'CC BY 3.0': 'assets/licenses/cc-by-3.0.txt',
    'CC BY 4.0': 'assets/licenses/cc-by-4.0.txt',
    'CC BY-SA 4.0': 'assets/licenses/cc-by-sa-4.0.txt',
    'CC0 1.0': 'assets/licenses/cc0-1.0.txt',
}


def title_from(credit_ar, path):
    if credit_ar:
        return credit_ar.split(' — ')[0].strip()
    return path.split('/')[-1].replace('.mp3', '')


AUDIO_EXT = ('.mp3', '.ogg', '.wav', '.m4a')

# نغمات مولّدة جوه المشروع، مش نسخة من ملف في assets/audio (البصمة مختلفة).
# المفتاح: ملف assets/audio، والقيمة: قائمة (مسار داخل الحزمة، وصف).
GENERATED_COPIES = {
    'assets/audio/dhikr-soft.mp3': [
        ('res/raw/salawat_chime.ogg', 'نغمة تنبيه مولّدة'),
        ('res/raw/salawat_soft.ogg', 'نغمة هادئة مولّدة'),
    ],
}


def _hashes(z):
    import hashlib
    out = {}
    for n in z.namelist():
        if n.lower().endswith(AUDIO_EXT):
            out[n] = hashlib.sha256(z.read(n)).hexdigest()
    return out


def build(apk):
    with zipfile.ZipFile(apk) as z:
        lic = json.loads(z.read('assets/licences.json').decode('utf-8'))
        hashes = _hashes(z)
    items = []
    for path, m in sorted(lic.items()):
        if not path.startswith('assets/audio/'):
            continue
        is_original = m.get('lic') == 'app-generated'
        usage = 'ملف صوت مضمّن في التطبيق.'
        if m.get('edited'):
            usage += ' النسخة اللي في التطبيق: ' + m['edited'] + '.'
        if m.get('lic') in ('CC BY-SA 4.0',):
            usage += ' النسخة المعدّلة عمل مشتق، وبتتوزّع بنفس الرخصة.'
        item = {
            'id': path.split('/')[-1].replace('.mp3', ''),
            'title': title_from(m.get('credit_ar', ''), path),
            'license': m.get('lic', ''),
            'author': m.get('author', ''),
            'source_url': m.get('src', ''),
            'source_label': 'Wikimedia Commons' if 'commons.wikimedia' in (m.get('src') or '') else (m.get('src') or ''),
            'usage': usage,
            'internal_copies': [path],
        }
        if is_original:
            item['source_url'] = ''
            item['source_label'] = ''
            item['license'] = 'عمل أصلي — توليد داخل المشروع'
        else:
            if m.get('licUrl'):
                item['license_url'] = m['licUrl']
            if m.get('lic') in LIC_FILE:
                item['license_file'] = LIC_FILE[m['lic']]
        if path.endswith('dhikr-soft.mp3'):
            item['internal_copies'].append('res/raw/salawat_chime.ogg — نغمة تنبيه مولّدة')
            item['internal_copies'].append('res/raw/salawat_soft.ogg — نغمة هادئة مولّدة')
        items.append(item)
    # أي ملف صوت تاني جوه الحزمة بنفس بصمة ملف في assets/audio هو نسخة منه،
    # وبيتسجّل كنسخة داخلية لنفس البند. الإثبات بالبصمة مش بالاسم.
    covered = set()
    for it in items:
        for c in it['internal_copies']:
            covered.add(c.split(' — ')[0].strip())
    by_hash = {}
    for p in (it['internal_copies'][0].split(' — ')[0].strip() for it in items):
        if p in hashes:
            by_hash.setdefault(hashes[p], []).append(p)
    item_of = {it['internal_copies'][0].split(' — ')[0].strip(): it for it in items}
    for path in sorted(hashes):
        if path in covered:
            continue
        twins = [p for p in by_hash.get(hashes[path], []) if p != path]
        if twins:
            item_of[twins[0]]['internal_copies'].append('%s — نفس الملف' % path)
            covered.add(path)
    # أي ملف صوت لسه مش مغطّى (زي نغمات res/raw المعاد ترميزها) بياخد بند لوحده
    # من سجل التراخيص نفسه — الصفحة لازم تغطي كل ملف في الحزمة.
    for path in sorted(hashes):
        if path in covered:
            continue
        m = lic.get(path) or {}
        usage = 'ملف صوت مضمّن في التطبيق.'
        if m.get('edited'):
            usage += ' ' + m['edited'] + '.'
        item = {
            'id': path.replace('/', '-').rsplit('.', 1)[0],
            'title': title_from(m.get('credit_ar', ''), path),
            'license': m.get('lic', '') or 'غير محدّد',
            'author': m.get('author', ''),
            'source_url': '',
            'source_label': '',
            'usage': usage,
            'internal_copies': [path],
        }
        if m.get('lic') == 'app-generated':
            item['license'] = 'عمل أصلي — توليد داخل المشروع'
        elif m.get('licUrl'):
            item['license_url'] = m['licUrl']
        items.append(item)
        covered.add(path)
    return items


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    if not args:
        print(__doc__)
        return 2
    apk = args[0]
    write = '--write' in sys.argv
    items = build(apk)
    data = json.loads(DATA.read_text(encoding='utf-8'))
    old = {i['id']: i for i in data.get('items', [])}
    new = {i['id']: i for i in items}
    added = [k for k in new if k not in old]
    removed = [k for k in old if k not in new]
    changed = [k for k in new if k in old and json.dumps(new[k], sort_keys=True) != json.dumps(old[k], sort_keys=True)]
    print('الملفات المضمّنة في الحزمة: %d' % len(items))
    print('جديد: %s' % (', '.join(added) or '—'))
    print('هيتشال: %s' % (', '.join(removed) or '—'))
    print('هيتعدّل: %s' % (', '.join(changed) or '—'))
    if write:
        data['items'] = items
        DATA.write_text(json.dumps(data, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
        print('اتكتب data/sources-audio.json — بعدها شغّل: python3 tools/build-sources.py')
    else:
        print('(تشغيل تجريبي — مفيش كتابة. ضيف --write للتحديث)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
