#!/usr/bin/env python3
"""يقرا رقم الإصدار الحقيقي من جوّه أي APK — من الـAndroidManifest، مش من اسم الملف.

ليه: الباني مرّة سمّى ملف `1.9.96-vc203` واللي جوّاه كان `1.9.89 / 196`. الاسم مش دليل،
و`version.json` مش دليل على اللي في الملف. الأمر ده بيرجّع اللي جوّه الملف فعلًا،
وبيرفض (exit 1) لو مش مطابق للقيم اللي متوقّعة.

الاستخدام:
  python3 tools/apk-version.py app.apk                     # يطبع القيم
  python3 tools/apk-version.py app.apk --json              # JSON
  python3 tools/apk-version.py app.apk --expect-code 204 --expect-name 1.9.97
  python3 tools/apk-version.py app.apk --expect-sha256 <hex>

مفيش أي مكتبة خارجية: قراءة zip + تحليل AndroidManifest.xml الثنائي + hashlib.
"""
import argparse, hashlib, json, os, struct, subprocess, sys, zipfile

VERSION_CODE_ATTR = 'versionCode'
VERSION_NAME_ATTR = 'versionName'


def _pool_strings(data, off):
    """String pool بتاع الـbinary XML."""
    typ, hsize, size = struct.unpack_from('<HHI', data, off)
    count, style_count, flags, strings_start, styles_start = struct.unpack_from('<IIIII', data, off + 8)
    utf8 = bool(flags & 0x100)
    offsets = struct.unpack_from('<%dI' % count, data, off + 28)
    base = off + strings_start
    out = []
    for o in offsets:
        p = base + o
        if utf8:
            # طول UTF-16 (بايت أو اتنين) بعدين طول UTF-8 (بايت أو اتنين)
            n = data[p]; p += 1
            if n & 0x80:
                p += 1
            ln = data[p]; p += 1
            if ln & 0x80:
                ln = ((ln & 0x7f) << 8) | data[p]; p += 1
            out.append(data[p:p + ln].decode('utf-8', 'replace'))
        else:
            ln = struct.unpack_from('<H', data, p)[0]; p += 2
            if ln & 0x8000:
                ln2 = struct.unpack_from('<H', data, p)[0]; p += 2
                ln = ((ln & 0x7fff) << 16) | ln2
            out.append(data[p:p + ln * 2].decode('utf-16-le', 'replace'))
    return out


def read_manifest_info(apk_path):
    z = zipfile.ZipFile(apk_path)
    data = z.read('AndroidManifest.xml')
    strings = []
    off = 8
    info = {}
    while off < len(data):
        typ, hsize, size = struct.unpack_from('<HHI', data, off)
        if size == 0:
            break
        if typ == 0x0001:            # RES_STRING_POOL_TYPE
            strings = _pool_strings(data, off)
        elif typ == 0x0102:          # RES_XML_START_ELEMENT_TYPE
            ns, name = struct.unpack_from('<iI', data, off + 16)
            attr_start, attr_size, attr_count = struct.unpack_from('<HHH', data, off + 24)
            elem = strings[name] if name < len(strings) else ''
            if elem == 'manifest':
                for a in range(attr_count):
                    ao = off + 16 + attr_start + a * attr_size
                    a_ns, a_name, a_raw, a_vsize, a_res0, a_type, a_data = struct.unpack_from('<iIIHBBI', data, ao)
                    aname = strings[a_name] if a_name < len(strings) else ''
                    if aname == VERSION_CODE_ATTR:
                        info['versionCode'] = a_data
                    elif aname == VERSION_NAME_ATTR:
                        info['versionName'] = strings[a_data] if a_type == 0x03 else a_data
                    elif aname == 'package':
                        info['package'] = strings[a_data] if a_type == 0x03 else a_data
        off += size
    if 'versionCode' not in info:
        raise RuntimeError('مش لاقي versionCode في الـmanifest')
    return info


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def cert_sha256(apk_path):
    """بصمة الشهادة (SHA-256) من META-INF/*.RSA|DSA|EC — بتحتاج openssl، ولو مش موجودة بترجع None."""
    try:
        z = zipfile.ZipFile(apk_path)
    except Exception:
        return None
    names = [n for n in z.namelist()
             if n.startswith('META-INF/') and n.upper().endswith(('.RSA', '.DSA', '.EC'))]
    if not names:
        return None
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        blob = z.read(names[0])
        p7 = os.path.join(td, 'c.p7')
        pem = os.path.join(td, 'c.pem')
        open(p7, 'wb').write(blob)
        try:
            subprocess.run(['openssl', 'pkcs7', '-inform', 'DER', '-in', p7, '-print_certs', '-out', pem],
                           check=True, capture_output=True)
            out = subprocess.run(['openssl', 'x509', '-in', pem, '-noout', '-fingerprint', '-sha256'],
                                 check=True, capture_output=True, text=True).stdout
        except Exception:
            return None
    for line in out.splitlines():
        if 'Fingerprint=' in line:
            return line.split('Fingerprint=', 1)[1].strip()
    return None


def main():
    ap = argparse.ArgumentParser(description='رقم الإصدار الحقيقي من جوّه الـAPK')
    ap.add_argument('apk')
    ap.add_argument('--json', action='store_true')
    ap.add_argument('--expect-code', type=int)
    ap.add_argument('--expect-name')
    ap.add_argument('--expect-package')
    ap.add_argument('--expect-sha256')
    a = ap.parse_args()

    if not os.path.isfile(a.apk):
        print('مفيش ملف: %s' % a.apk, file=sys.stderr)
        return 2
    try:
        info = read_manifest_info(a.apk)
    except Exception as e:
        print('مقدرتش أقرا الـmanifest في %s: %s' % (a.apk, e), file=sys.stderr)
        return 2

    info['file'] = os.path.basename(a.apk)
    info['size'] = os.path.getsize(a.apk)
    info['sha256'] = sha256_of(a.apk)
    info['certSha256'] = cert_sha256(a.apk)

    if a.json:
        print(json.dumps(info, ensure_ascii=False, indent=1))
    else:
        print('الملف:        %s' % info['file'])
        print('package:      %s' % info.get('package', '—'))
        print('versionName:  %s' % info.get('versionName', '—'))
        print('versionCode:  %s' % info.get('versionCode', '—'))
        print('المقاس:       %d بايت' % info['size'])
        print('sha256:       %s' % info['sha256'])
        print('الشهادة:      %s' % (info['certSha256'] or '—'))

    bad = []
    if a.expect_code is not None and int(info['versionCode']) != a.expect_code:
        bad.append('versionCode: جوّه الملف %s · المتوقّع %s' % (info['versionCode'], a.expect_code))
    if a.expect_name is not None and str(info.get('versionName')) != str(a.expect_name):
        bad.append('versionName: جوّه الملف %s · المتوقّع %s' % (info.get('versionName'), a.expect_name))
    if a.expect_package is not None and str(info.get('package')) != str(a.expect_package):
        bad.append('package: جوّه الملف %s · المتوقّع %s' % (info.get('package'), a.expect_package))
    if a.expect_sha256 is not None and info['sha256'].lower() != a.expect_sha256.lower():
        bad.append('sha256: في الملف %s · المتوقّع %s' % (info['sha256'], a.expect_sha256))
    if bad:
        sys.stdout.flush()
        print('', file=sys.stderr)
        for b in bad:
            print('  ✗ %s' % b, file=sys.stderr)
        print('الملف ده مش النسخة اللي مطلوبة — متبعتوش ولا تنشره.', file=sys.stderr)
        return 1
    if a.expect_code is not None or a.expect_name is not None or a.expect_sha256 is not None:
        print('\n✓ مطابق للمتوقّع.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
