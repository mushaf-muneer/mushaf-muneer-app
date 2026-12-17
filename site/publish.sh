#!/usr/bin/env bash
# نشر الموقع على Firebase Hosting — شغّله من السيرفر اللي فيه firebase-tools.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
DEPLOY="${DEPLOY_DIR:-/downloads/deploy}"
mkdir -p "$DEPLOY/public"
cp -r "$HERE"/*.html "$HERE"/assets "$HERE"/sw.js "$HERE"/manifest.webmanifest "$HERE"/version.json "$DEPLOY/public/"
# OTA bundle path: /app/** must survive every deploy (bundle.json, versions.json, b/*/mushaf)
if [ -d "$HERE/app" ]; then cp -r "$HERE"/app "$DEPLOY/public/"; fi
cp "$HERE/firebase.json" "$HERE/firestore.rules" "$DEPLOY/"
cd "$DEPLOY"
"${FIREBASE_BIN:-/downloads/fbtools/node_modules/.bin/firebase}" deploy --only hosting --project mushaf-muneer --non-interactive
echo "OK — تحقق من / و/install و/privacy و/sources و/stats و/dashboard إنهم 200"
