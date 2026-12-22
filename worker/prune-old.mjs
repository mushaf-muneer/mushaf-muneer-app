#!/usr/bin/env node
/**
 * worker/prune-old.mjs
 *
 * تنظيف مجدول للمجموعتين اللي بتكبر بلا حد:
 *   site_events → 400 يوم (التاريخ في اسم المستند: YYYY-MM-DD__kind__value)
 *   audit_log   → 365 يوم (حقل ts لو موجود، وإلا at بالمللي ثانية)
 *
 * السبب: Firestore TTL بيتعلّق بحقل timestamp بس. site_events مفيهاش حقل تاريخ
 * خالص، وaudit_log القديم حقل at بتاعه رقم مش timestamp — فـTTL كان هيبقى علامة
 * صح كدابة. المستندات الجديدة من اللوحة بقى فيها ts (timestamp)، فلما تتجمع
 * كفاية نقدر نستبدل المسح بسياسة TTL حقيقية.
 *
 * التشغيل: node worker/prune-old.mjs [--dry-run]
 */

import crypto from 'node:crypto';
import fs from 'node:fs';

const SA_PATH = process.env.SA_PATH || '/downloads/.secrets/sa.json';
const PROJECT = process.env.PROJECT || 'mushaf-muneer';
const FS_BASE = `https://firestore.googleapis.com/v1/projects/${PROJECT}/databases/(default)/documents`;
const SITE_EVENTS_DAYS = 400;
const AUDIT_LOG_DAYS = 365;
const DRY = process.argv.includes('--dry-run');

function b64url(buf) {
  return Buffer.from(buf).toString('base64').replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}
let cachedToken = null, cachedExp = 0;
async function token() {
  if (cachedToken && Date.now() < cachedExp - 60000) return cachedToken;
  const sa = JSON.parse(fs.readFileSync(SA_PATH, 'utf8'));
  const now = Math.floor(Date.now() / 1000);
  const head = b64url(JSON.stringify({ alg: 'RS256', typ: 'JWT' }));
  const body = b64url(JSON.stringify({
    iss: sa.client_email, scope: 'https://www.googleapis.com/auth/datastore',
    aud: sa.token_uri, iat: now, exp: now + 3600,
  }));
  const sig = b64url(crypto.createSign('RSA-SHA256').update(`${head}.${body}`).sign(sa.private_key));
  const res = await fetch(sa.token_uri, {
    method: 'POST', headers: { 'content-type': 'application/x-www-form-urlencoded' },
    body: new URLSearchParams({ grant_type: 'urn:ietf:params:oauth:grant-type:jwt-bearer', assertion: `${head}.${body}.${sig}` }),
  });
  if (!res.ok) throw new Error(`token ${res.status}: ${await res.text()}`);
  const j = await res.json();
  cachedToken = j.access_token; cachedExp = Date.now() + (j.expires_in || 3600) * 1000;
  return cachedToken;
}
async function api(url, method = 'GET') {
  const r = await fetch(url, { method, headers: { authorization: `Bearer ${await token()}` } });
  const t = await r.text();
  if (!r.ok) throw new Error(`${method} ${url} → ${r.status}: ${t.slice(0, 200)}`);
  return t ? JSON.parse(t) : {};
}
async function listAll(coll) {
  const out = []; let page = '';
  do {
    const j = await api(`${FS_BASE}/${coll}?pageSize=300${page ? `&pageToken=${encodeURIComponent(page)}` : ''}`);
    out.push(...(j.documents || []));
    page = j.nextPageToken || '';
  } while (page);
  return out;
}
const ms = (d) => Date.now() - d * 86400000;

async function pruneSiteEvents() {
  const cutoff = new Date(ms(SITE_EVENTS_DAYS)).toISOString().slice(0, 10);
  const docs = await listAll('site_events');
  const old = docs.filter((d) => {
    const id = d.name.split('/').pop();
    const day = (id.match(/^\d{4}-\d{2}-\d{2}/) || [])[0];
    return day && day < cutoff;
  });
  for (const d of old) {
    if (!DRY) await api(`https://firestore.googleapis.com/v1/${d.name}`, 'DELETE');
  }
  return { scanned: docs.length, deleted: old.length, cutoff };
}

async function pruneAuditLog() {
  const cutoffMs = ms(AUDIT_LOG_DAYS);
  const docs = await listAll('audit_log');
  const old = [];
  for (const d of docs) {
    const f = d.fields || {};
    let when = null;
    if (f.ts) when = Date.parse(f.ts.timestampValue || '');
    else if (f.at) when = Number(f.at.integerValue || 0);
    if (when && when < cutoffMs) old.push(d);
  }
  for (const d of old) {
    if (!DRY) await api(`https://firestore.googleapis.com/v1/${d.name}`, 'DELETE');
  }
  return { scanned: docs.length, deleted: old.length, cutoff: new Date(cutoffMs).toISOString() };
}

const site = await pruneSiteEvents();
const audit = await pruneAuditLog();
console.log(JSON.stringify({ dryRun: DRY, site_events: site, audit_log: audit }, null, 2));
