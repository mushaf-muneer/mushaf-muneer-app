#!/usr/bin/env python3
"""يبني جرد المحتوى المضمّن في البناء من ملف APK.

الاستخدام: python3 tools/build-content-inventory.py <ملف.apk>
بيكتب data/content-inventory.json — اللوحة بتقراه وتعرض منه «إيه اللي جوه كل قسم».
"""
import gzip, hashlib, io, json, sys, zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'data' / 'content-inventory.json'

SOURCES = [
    ('hadith', 'bukhari', 'صحيح البخاري', 'assets/hadith/bukhari.txt.gz'),
    ('hadith', 'muslim', 'صحيح مسلم', 'assets/hadith/muslim.txt.gz'),
    ('hadith', 'nawawi40', 'الأربعون النووية', 'assets/hadith/nawawi40.txt.gz'),
    ('stories', 'stories', 'قصص الأنبياء', 'assets/stories/index.txt.gz'),
    ('seerah', 'seerah', 'السيرة النبوية', 'assets/seerah/index.txt.gz'),
]


def count_lines(z, name):
    data = z.read(name)
    text = gzip.decompress(data).decode('utf-8', 'replace')
    return sum(1 for line in text.splitlines() if line.strip())


def main():
    if len(sys.argv) < 2:
        sys.exit('usage: build-content-inventory.py <apk>')
    apk = Path(sys.argv[1])
    raw = apk.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names = set(z.namelist())
        items = []
        for section, key, label, path in SOURCES:
            if path not in names:
                continue
            items.append({'section': section, 'key': key, 'label': label,
                          'path': path, 'count': count_lines(z, path)})
    doc = {
        'apk': apk.name,
        'apk_sha256': sha,
        'apk_bytes': len(raw),
        'built_at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'note': 'المحتوى ده مضمّن جوه الـAPK — التطبيق مابيقراش محتوى من السيرفر في 1.3.5.',
        'sections': items,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding='utf-8')
    print('اتكتب %s — %d أقسام' % (OUT, len(items)))
    for i in items:
        print('  %-10s %-22s %6d' % (i['section'], i['label'], i['count']))


if __name__ == '__main__':
    main()
