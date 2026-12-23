#!/usr/bin/env node
/**
 * worker/send-push.mjs
 *
 * ينفّذ طلبات الإرسال اللي اللوحة بتكتبها في admin_actions، ويبعت لكل توكن في devices
 * برسالة FCM من نوع notification (أندرويد بيعرضها والتطبيق مقفول).
 *
 * ليه worker ومش Cloud Function: الـservice account موجود، وnode موجود، وكل حاجة في مكان واحد.
 *
 * الأمان:
 *   - مش بيبعت لمجموعة (topic) خالص — كل توكن لوحده.
 *   - سقف افتراضي 5 توكنات لكل طلب. أكتر من كده لازم --limit صريح،
 *     والبث للكل محتاج ALLOW_BROADCAST=1 وإلا يرفض.
 *   - التوكن اللي FCM بيرد عليه UNREGISTERED/INVALID_ARGUMENT بيتشال من devices.
 *
 * التشغيل:
 *   node worker/send-push.mjs --dry-run        # تحقق فقط (validate_only) — مفيش تسليم
 *   node worker/send-push.mjs                  # ينفّذ الطلبات المعلّقة
 *   node worker/send-push.mjs --limit 1        # سقف التوكنات في الطلب ده
 */

import crypto from 'node:crypto';
import fs from 'node:fs';

const SA_PATH = process.env.SA_PATH || '/downloads/.secrets/sa.json';
const PROJECT = process.env.PROJECT || 'mushaf-muneer';
const FS_BASE = `https://firestore.googleapis.com/v1/projects/${PROJECT}/databases/(default)/documents`;
const FCM = `https://fcm.googleapis.com/v1/projects/${PROJECT}/messages:send`;
const DRY = process.argv.includes('--dry-run');
const LIMIT_ARG = (() => { const i = process.argv.indexOf('--limit'); return i > -1 ? parseInt(process.argv[i + 1], 10) : null; })();
const DEFAULT_LIMIT = 5;
const BROADCAST_OK = process.env.ALLOW_BROADCAST === '1';

function b64url(b) { return Buffer.from(b).toString('base64').replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, ''); }
let tok = null, exp = 0;
async function token() {
  if (tok && Date.now() < exp - 60000) return tok;
  const sa = JSON.parse(fs.readFileSync(SA_PATH, 'utf8'));
  const now = Math.floor(Date.now() / 1000);
  const head = b64url(JSON.stringify({ alg: 'RS256', typ: 'JWT' }));
  const body = b64url(JSON.stringify({
    iss: sa.client_email, scope: 'https://www.googleapis.com/auth/cloud-platform',
    aud: sa.token_uri, iat: now, exp: now + 3600,
  }));
  const sig = b64url(crypto.createSign('RSA-SHA256').update(`${head}.${body}`).sign(sa.private_key));
  const res = await fetch(sa.token_uri, {
    method: 'POST', headers: { 'content-type': 'application/x-www-form-urlencoded' },
    body: new URLSearchParams({ grant_type: 'urn:ietf:params:oauth:grant-type:jwt-bearer', assertion: `${head}.${body}.${sig}` }),
  });
  if (!res.ok) throw new Error(`token ${res.status}: ${await res.text()}`);
  const j = await res.json();
  tok = j.access_token; exp = Date.now() + (j.expires_in || 3600) * 1000;
  return tok;
}
async function api(url, method = 'GET', body = null) {
  const r = await fetch(url, {
    method, headers: { authorization: `Bearer ${await token()}`, 'content-type': 'application/json' },
    body: body ? JSON.stringify(body) : undefined,
  });
  const t = await r.text();
  return { status: r.status, body: t ? JSON.parse(t) : {} };
}
const str = (v) => (v && (v.stringValue ?? v.integerValue ?? v.booleanValue ?? v.timestampValue)) ?? null;

async function listAll(coll) {
  const out = []; let page = '';
  do {
    const r = await api(`${FS_BASE}/${coll}?pageSize=300${page ? `&pageToken=${encodeURIComponent(page)}` : ''}`);
    out.push(...(r.body.documents || []));
    page = r.body.nextPageToken || '';
  } while (page);
  return out;
}

async function deviceTokens() {
  const docs = await listAll('devices');
  const seen = new Set(); const out = [];
  for (const d of docs) {
    const f = d.fields || {};
    const t = str(f.token);
    if (!t || seen.has(t)) continue;
    seen.add(t);
    out.push({ doc: d.name, id: d.name.split('/').pop(), token: t, version: str(f.version) || '', device: str(f.device) || '' });
  }
  return out;
}

async function dropToken(docName) {
  if (DRY) return;
  await api(`https://firestore.googleapis.com/v1/${docName}?updateMask.fieldPaths=token`, 'PATCH', { fields: {} });
}

async function sendOne(t, title, body) {
  const r = await api(FCM, 'POST', {
    message: { token: t.token, notification: { title, body }, android: { priority: 'high' } },
    ...(DRY ? { validate_only: true } : {}),
  });
  if (r.status === 200) return { ok: true, name: r.body.name || '' };
  const code = (r.body?.error?.details || []).find((d) => d.errorCode)?.errorCode
    || r.body?.error?.status || `HTTP_${r.status}`;
  const dead = code === 'UNREGISTERED' || code === 'INVALID_ARGUMENT';
  return { ok: false, code, dead, status: r.status };
}

async function runRequest(reqDoc, tokens) {
  const f = reqDoc.fields || {};
  const id = reqDoc.name.split('/').pop();
  const title = str(f.title) || 'رسالة من قرآن كريم';
  const body = str(f.body) || '';
  const requested = Number(str(f.limit) || DEFAULT_LIMIT);
  const audience = str(f.audience) || 'tokens';
  let limit = LIMIT_ARG ?? requested;
  if (audience === 'all' && !BROADCAST_OK) {
    console.log(`  ⛔ الطلب ${id} عايز بث للكل — محتاج ALLOW_BROADCAST=1. اتخطّى.`);
    return null;
  }
  limit = Math.min(limit, tokens.length);
  const slice = tokens.slice(0, limit);
  const results = [];
  for (const t of slice) {
    const r = await sendOne(t, title, body);
    results.push({ id: t.id, version: t.version, device: t.device, ...r });
    if (r.dead) await dropToken(t.doc);
  }
  const okCount = results.filter((r) => r.ok).length;
  const failures = results.filter((r) => !r.ok).map((r) => ({ device: r.device, version: r.version, code: r.code }));
  const entry = {
    title, body, sentAt: new Date().toISOString(), sentBy: str(f.created_by) || 'worker',
    ok: okCount > 0, audience, tokens: slice.length, success: okCount, failed: results.length - okCount,
    dryRun: DRY, failures,
  };
  if (!DRY) {
    await api(`${FS_BASE}/notifications_log`, 'POST', { fields: {
      title: { stringValue: title }, body: { stringValue: body },
      sentAt: { stringValue: entry.sentAt }, sentBy: { stringValue: entry.sentBy },
      ok: { booleanValue: entry.ok }, audience: { stringValue: audience },
      tokens: { integerValue: String(slice.length) }, success: { integerValue: String(okCount) },
      failed: { integerValue: String(entry.failed) },
      failures: { stringValue: JSON.stringify(failures).slice(0, 4000) },
      requestId: { stringValue: id },
    } });
    await api(`https://firestore.googleapis.com/v1/${reqDoc.name}?updateMask.fieldPaths=status&updateMask.fieldPaths=result&updateMask.fieldPaths=finished_at`,
      'PATCH', { fields: {
        status: { stringValue: okCount > 0 ? 'done' : 'failed' },
        result: { stringValue: `tokens=${slice.length} ok=${okCount} failed=${entry.failed}` },
        finished_at: { integerValue: String(Date.now()) },
      } });
  }
  return entry;
}

const actions = await listAll('admin_actions');
const pending = actions.filter((d) => {
  const f = d.fields || {};
  return (str(f.kind) || '') === 'push' && (str(f.status) || 'pending') === 'pending';
});
const tokens = await deviceTokens();
console.log(JSON.stringify({ dryRun: DRY, tokens: tokens.length, pendingRequests: pending.length }, null, 2));
for (const req of pending) {
  const res = await runRequest(req, tokens);
  if (res) console.log(JSON.stringify(res, null, 2));
}
