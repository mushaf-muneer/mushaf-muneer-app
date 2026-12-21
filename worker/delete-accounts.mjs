#!/usr/bin/env node
/**
 * worker/delete-accounts.mjs
 *
 * يعالج طلبات حذف الحساب اللي الأدمن وافق عليها (status = "approved").
 * الموافقة من اللوحة بتمسح مستندات فايرستور؛ العامل ده بيكمّل الجزء اللي
 * المتصفح ما يقدرش يعمله: مسح حساب Firebase Auth نفسه، ومسح توكنات FCM
 * من مستندات devices.
 *
 * الحالات:
 *   approved     → العامل بيشتغل عليها
 *   done         → ات مسح كل حاجة
 *   needs_manual → فشلت ٣ محاولات، محتاجة تدخل بشري
 *
 * التشغيل: node worker/delete-accounts.mjs [--dry-run]
 * التوكن: service account من SA_PATH (افتراضي /downloads/.secrets/sa.json)
 */

import crypto from 'node:crypto';
import fs from 'node:fs';

const SA_PATH = process.env.SA_PATH || '/downloads/.secrets/sa.json';
const PROJECT = process.env.PROJECT || 'mushaf-muneer';
const FS_BASE = `https://firestore.googleapis.com/v1/projects/${PROJECT}/databases/(default)/documents`;
const MAX_ATTEMPTS = 3;
const UID_COLLECTIONS = ['users', 'progress', 'favourites', 'khatma', 'leaderboard', 'leaderboard_public'];
const DRY = process.argv.includes('--dry-run');

/* ---------- auth ---------- */

function b64url(buf) {
  return Buffer.from(buf).toString('base64').replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}

let cachedToken = null;
let cachedExp = 0;

async function token() {
  if (cachedToken && Date.now() < cachedExp - 60000) return cachedToken;
  const sa = JSON.parse(fs.readFileSync(SA_PATH, 'utf8'));
  const now = Math.floor(Date.now() / 1000);
  const header = b64url(JSON.stringify({ alg: 'RS256', typ: 'JWT' }));
  const claim = b64url(JSON.stringify({
    iss: sa.client_email,
    scope: 'https://www.googleapis.com/auth/cloud-platform https://www.googleapis.com/auth/firebase',
    aud: 'https://oauth2.googleapis.com/token',
    iat: now,
    exp: now + 3600,
  }));
  const signer = crypto.createSign('RSA-SHA256');
  signer.update(`${header}.${claim}`);
  const jwt = `${header}.${claim}.${b64url(signer.sign(sa.private_key))}`;
  const res = await fetch('https://oauth2.googleapis.com/token', {
    method: 'POST',
    headers: { 'content-type': 'application/x-www-form-urlencoded' },
    body: new URLSearchParams({ grant_type: 'urn:ietf:params:oauth:grant-type:jwt-bearer', assertion: jwt }),
  });
  const body = await res.json();
  if (!res.ok) throw new Error(`token ${res.status}: ${JSON.stringify(body)}`);
  cachedToken = body.access_token;
  cachedExp = Date.now() + body.expires_in * 1000;
  return cachedToken;
}

/* ---------- firestore REST ---------- */

async function api(url, method = 'GET', body = null) {
  const headers = { authorization: `Bearer ${await token()}` };
  if (body !== null) headers['content-type'] = 'application/json';
  const res = await fetch(url, { method, headers, body: body === null ? undefined : JSON.stringify(body) });
  const text = await res.text();
  let parsed = null;
  try { parsed = text ? JSON.parse(text) : {}; } catch { parsed = { raw: text }; }
  return { status: res.status, body: parsed };
}

function val(field) {
  if (!field) return undefined;
  const k = Object.keys(field)[0];
  const v = field[k];
  if (k === 'integerValue') return Number(v);
  if (k === 'doubleValue') return Number(v);
  if (k === 'booleanValue') return Boolean(v);
  if (k === 'timestampValue') return v;
  return v;
}

function toFields(obj) {
  const out = {};
  for (const [k, v] of Object.entries(obj)) {
    if (typeof v === 'string') out[k] = { stringValue: v };
    else if (typeof v === 'number') out[k] = Number.isInteger(v) ? { integerValue: String(v) } : { doubleValue: v };
    else if (typeof v === 'boolean') out[k] = { booleanValue: v };
  }
  return out;
}

async function query(collectionId, filters, limit = 100) {
  const structuredQuery = {
    from: [{ collectionId }],
    limit,
  };
  const fieldFilters = filters.map(([fieldPath, value]) => ({
    fieldFilter: { field: { fieldPath }, op: 'EQUAL', value: { stringValue: value } },
  }));
  if (fieldFilters.length === 1) structuredQuery.where = fieldFilters[0];
  if (fieldFilters.length > 1) structuredQuery.where = { compositeFilter: { op: 'AND', filters: fieldFilters } };
  const r = await api(`${FS_BASE}:runQuery`, 'POST', { structuredQuery });
  if (r.status !== 200) throw new Error(`query ${collectionId} ${r.status}: ${JSON.stringify(r.body).slice(0, 300)}`);
  return (Array.isArray(r.body) ? r.body : [])
    .filter((row) => row.document)
    .map((row) => ({ id: row.document.name.split('/').pop(), fields: row.document.fields || {} }));
}

async function del(path) {
  const r = await api(`${FS_BASE}/${path}`, 'DELETE');
  if (r.status === 200 || r.status === 404) return r.status === 200 ? 'اتمسح' : 'مش موجود';
  throw new Error(`delete ${path} ${r.status}: ${JSON.stringify(r.body).slice(0, 200)}`);
}

async function patch(path, obj, mask) {
  const qs = mask.map((m) => `updateMask.fieldPaths=${encodeURIComponent(m)}`).join('&');
  const r = await api(`${FS_BASE}/${path}?${qs}`, 'PATCH', { fields: toFields(obj) });
  if (r.status !== 200) throw new Error(`patch ${path} ${r.status}: ${JSON.stringify(r.body).slice(0, 200)}`);
  return r.body;
}

async function add(collectionId, obj) {
  const r = await api(`${FS_BASE}/${collectionId}`, 'POST', { fields: toFields(obj) });
  if (r.status !== 200) throw new Error(`add ${collectionId} ${r.status}: ${JSON.stringify(r.body).slice(0, 200)}`);
  return r.body.name.split('/').pop();
}

/* ---------- auth admin ---------- */

async function deleteAuthUser(uid) {
  const r = await api(
    `https://identitytoolkit.googleapis.com/v1/projects/${PROJECT}/accounts:delete`,
    'POST',
    { localId: uid },
  );
  if (r.status === 200) return 'حساب الدخول اتمسح';
  const msg = JSON.stringify(r.body);
  if (msg.includes('USER_NOT_FOUND') || msg.includes('EMAIL_NOT_FOUND')) return 'حساب الدخول مش موجود';
  throw new Error(`auth delete ${r.status}: ${msg.slice(0, 200)}`);
}

/* ---------- one request ---------- */

async function processRequest(doc) {
  const uid = String(val(doc.fields.uid) || '').trim();
  const attempts = Number(val(doc.fields.attempts) || 0);
  const email = String(val(doc.fields.email) || val(doc.fields.text) || '');
  const steps = [];

  if (!uid) {
    if (!DRY) {
      await patch(`suggestions/${doc.id}`, {
        status: 'needs_manual',
        result: 'الطلب مفيهوش uid — محتاج معالجة يدوية من Firebase Console.',
        handled_by: 'worker',
        handled_at: Date.now(),
      }, ['status', 'result', 'handled_by', 'handled_at']);
    }
    return { id: doc.id, email, ok: false, steps: ['uid ناقص'] };
  }

  try {
    for (const coll of UID_COLLECTIONS) {
      steps.push(`${coll}: ${DRY ? 'هيتنفّذ' : await del(`${coll}/${uid}`)}`);
    }

    const devices = await query('devices', [['uid', uid]]);
    let cleared = 0;
    for (const d of devices) {
      if (DRY) { cleared += 1; continue; }
      await patch(`devices/${d.id}`, { token: '', uid: '' }, ['token', 'uid']);
      cleared += 1;
    }
    steps.push(`devices: ${cleared} جهاز اتشال منه التوكن وربط الحساب`);

    steps.push(DRY ? 'auth: هيتنفّذ' : await deleteAuthUser(uid));

    if (!DRY) {
      await patch(`suggestions/${doc.id}`, {
        status: 'done',
        result: steps.join(' · '),
        handled_by: 'worker',
        handled_at: Date.now(),
        attempts: attempts + 1,
      }, ['status', 'result', 'handled_by', 'handled_at', 'attempts']);
      await add('audit_log', {
        action: 'deletion.worker',
        target: uid,
        meta: steps.join(' · '),
        actor: 'worker',
        uid: '',
        at: Date.now(),
      });
    }
    return { id: doc.id, email, ok: true, steps };
  } catch (err) {
    const next = attempts + 1;
    const final = next >= MAX_ATTEMPTS;
    if (!DRY) {
      await patch(`suggestions/${doc.id}`, {
        status: final ? 'needs_manual' : 'approved',
        result: `محاولة ${next} فشلت: ${err.message}`,
        handled_by: 'worker',
        handled_at: Date.now(),
        attempts: next,
      }, ['status', 'result', 'handled_by', 'handled_at', 'attempts']);
      await add('audit_log', {
        action: final ? 'deletion.worker.failed' : 'deletion.worker.retry',
        target: uid,
        meta: err.message.slice(0, 400),
        actor: 'worker',
        uid: '',
        at: Date.now(),
      });
    }
    return { id: doc.id, email, ok: false, steps: [...steps, `فشل: ${err.message}`], final };
  }
}

/* ---------- main ---------- */

async function main() {
  const approved = await query('suggestions', [['status', 'approved']]);
  const out = { found: approved.length, dry_run: DRY, results: [] };
  for (const doc of approved) {
    out.results.push(await processRequest(doc));
  }
  console.log(JSON.stringify(out, null, 2));
  if (out.results.some((r) => !r.ok)) process.exitCode = 1;
}

main().catch((e) => {
  console.error('worker failed:', e.message);
  process.exitCode = 2;
});
