#!/usr/bin/env bash
# رجوع سريع لـ1.9.35 (كود 142) — سطر واحد: ./tools/rollback-1.9.35.sh
# بيعيد version.json وapp-beta وconfig/app لحالة 1.9.35 وينشر من جديد.
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
cd "$HERE"
APK35=/downloads/apk/mushaf-muneer-1.9.35.apk
[ -f "$APK35" ] || { echo "مفيش APK 1.9.35 على الجهاز: $APK35" >&2; exit 1; }
[ -f /tmp/version-1.9.35.json ] || { echo "مفيش نسخة version.json القديمة في /tmp/version-1.9.35.json" >&2; exit 1; }
echo "→ رجوع version.json لـ1.9.35"
cp /tmp/version-1.9.35.json version.json
echo "→ مزامنة app-beta مع APK 1.9.35"
python3 tools/sync-app-beta.py --apk "$APK35" >/dev/null
echo "→ نشر"
ALLOW_DASHBOARD_OVERWRITE=1 ./publish.sh
echo "✓ تم الرجوع. version.json = 1.9.35 / 142"
