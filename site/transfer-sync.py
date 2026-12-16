#!/usr/bin/env python3
"""Refresh the Firebase Hosting transfer snapshot in Firestore (metrics/hosting).

Reads Firebase Hosting monthly_sent from Cloud Monitoring, computes the last-24h
delta, and writes it so the admin dashboard can show it.

Credentials (first one that works wins):
  1. FIREBASE_ACCESS_TOKEN   - a ready OAuth access token (expires in ~1h)
  2. FIREBASE_REFRESH_TOKEN  - a Google refresh token; minted into an access token
  3. the firebase-tools login file (default ~/.config/configstore/firebase-tools.json,
     override with FIREBASE_TOOLS_CONFIG); its access token is reused while valid and
     refreshed with its stored refresh_token when expired.

Usage:  python3 transfer-sync.py [--print-only]
Exit code 0 on success, 1 on error (message on stderr).
"""
import json, os, sys, time, datetime, urllib.request, urllib.error, urllib.parse

PROJECT = os.environ.get('FIREBASE_PROJECT', 'mushaf-muneer')
LIMIT = 360_000_000  # 360 MB/day on Spark
TOKEN_URL = 'https://oauth2.googleapis.com/token'
# public firebase-tools OAuth client (same values the firebase CLI ships with)
CLIENT_ID = os.environ.get(
    'FIREBASE_CLIENT_ID',
    '563584335869-fgrhgmd47bqnekij5i8b5pr03ho849e6.apps.googleusercontent.com')
CLIENT_SECRET = os.environ.get('FIREBASE_CLIENT_SECRET', 'j9iVZfS8kkCEFUPaAeJV0sAi')
CONFIG_PATH = os.environ.get(
    'FIREBASE_TOOLS_CONFIG',
    os.path.expanduser('~/.config/configstore/firebase-tools.json'))


def _post_token(data):
    body = urllib.parse.urlencode(data).encode()
    r = urllib.request.Request(TOKEN_URL, data=body,
                               headers={'content-type': 'application/x-www-form-urlencoded'})
    return json.loads(urllib.request.urlopen(r, timeout=30).read().decode())['access_token']


def _mint(refresh_token):
    return _post_token({'grant_type': 'refresh_token', 'refresh_token': refresh_token,
                        'client_id': CLIENT_ID, 'client_secret': CLIENT_SECRET})


def get_token():
    tok = os.environ.get('FIREBASE_ACCESS_TOKEN')
    if tok:
        return tok
    rt = os.environ.get('FIREBASE_REFRESH_TOKEN')
    if rt:
        return _mint(rt)
    if not os.path.exists(CONFIG_PATH):
        raise RuntimeError('no credential: set FIREBASE_REFRESH_TOKEN or FIREBASE_ACCESS_TOKEN, '
                           'or run `firebase login` (looked for %s)' % CONFIG_PATH)
    cfg = json.load(open(CONFIG_PATH))
    t = cfg.get('tokens') or {}
    access, refresh = t.get('access_token'), t.get('refresh_token')
    expires_at = t.get('expires_at') or 0
    if access and expires_at and (expires_at - 120) > time.time() * 1000:
        return access
    if refresh:
        return _mint(refresh)
    if access:
        return access
    raise RuntimeError('firebase-tools config has no usable token: %s' % CONFIG_PATH)


def monthly_series(at):
    now = datetime.datetime.utcnow()
    start = (now - datetime.timedelta(hours=30)).strftime('%Y-%m-%dT%H:%M:%SZ')
    end = now.strftime('%Y-%m-%dT%H:%M:%SZ')
    url = ('https://monitoring.googleapis.com/v3/projects/%s/timeSeries?filter=' % PROJECT
           + urllib.parse.quote('metric.type="firebasehosting.googleapis.com/network/monthly_sent"')
           + '&interval.startTime=' + start + '&interval.endTime=' + end
           + '&aggregation.alignmentPeriod=3600s&aggregation.perSeriesAligner=ALIGN_MAX')
    r = urllib.request.Request(url, headers={'authorization': 'Bearer ' + at})
    d = json.loads(urllib.request.urlopen(r, timeout=30).read().decode())
    series = d.get('timeSeries') or []
    if not series:
        raise RuntimeError('Cloud Monitoring returned no monthly_sent series')
    pts = [(p['interval']['endTime'], int(list(p['value'].values())[0]))
           for p in series[0]['points']]
    pts.sort()
    return pts, now


def write_doc(at, day, month, when_ms):
    base = 'https://firestore.googleapis.com/v1/projects/%s/databases/(default)/documents' % PROJECT
    fields = {
        'day_bytes': {'integerValue': str(day)},
        'month_bytes': {'integerValue': str(month)},
        'limit_day_bytes': {'integerValue': str(LIMIT)},
        'updated_at': {'integerValue': str(when_ms)},
        'source': {'stringValue': 'cloud monitoring: firebasehosting.googleapis.com/network/monthly_sent'},
    }
    mask = '&'.join('updateMask.fieldPaths=' + k for k in fields)
    r = urllib.request.Request(base + '/metrics/hosting?' + mask,
                               headers={'authorization': 'Bearer ' + at,
                                        'content-type': 'application/json'},
                               method='PATCH', data=json.dumps({'fields': fields}).encode())
    urllib.request.urlopen(r, timeout=30).read()


def main():
    print_only = '--print-only' in sys.argv
    at = get_token()
    pts, now = monthly_series(at)
    cur = pts[-1][1]
    cut = (now - datetime.timedelta(hours=24)).strftime('%Y-%m-%dT%H:%M:%SZ')
    older = [v for t, v in pts if t <= cut]
    base = older[-1] if older else pts[0][1]
    day = cur - base
    pct = round(day / LIMIT * 100, 1)
    when_ms = int(now.timestamp() * 1000)
    if not print_only:
        write_doc(at, day, cur, when_ms)
    print(json.dumps({'day_bytes': day, 'month_bytes': cur, 'pct_of_daily_limit': pct,
                      'updated_at': when_ms, 'sample_at': pts[-1][0],
                      'written': not print_only}))


if __name__ == '__main__':
    try:
        main()
    except Exception as e:
        print('ERROR: %s' % e, file=sys.stderr)
        sys.exit(1)
