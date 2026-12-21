#!/usr/bin/env python3
"""Count Biblio's daily visitors from Caddy's access log and publish visitors.json.

Runs on the VPS every 15 minutes from cron. Python standard library only.

A visitor is one browser (hashed IP + browser name) that loads at least one
page on a given day. Each day's visitors are added up into a running total.
Caddy hashes the IP before writing the log, and this script keeps only a
short hash of that for the last few days, so no IP addresses are stored.
Old log lines are rolled away by Caddy.
"""
import datetime as dt, glob, hashlib, json, os, re, sys

LOG = os.environ.get('BIBLIO_LOG', '/var/log/caddy/biblio-access.log')
STATE = os.environ.get('BIBLIO_STATE', '/var/lib/biblio-visitors/state.json')
OUT = os.environ.get('BIBLIO_OUT', '/var/www/biblio/visitors.json')
KEEP_DAYS = 3  # days kept open for late or rolled log lines, then frozen as a number
BOT = re.compile(r'bot|crawl|spider|slurp|preview|fetch|scan|monitor|curl|wget|python|go-http|java/|'
                 r'httpclient|okhttp|headless|lighthouse|facebookexternalhit|embedly|whatsapp|'
                 r'telegram|discord|feed|rss', re.I)


def is_page(uri):
    path = uri.split('?', 1)[0].split('#', 1)[0]
    return path.endswith('/') or path.endswith('.html')


def visits(lines):
    """Yield (day, visitor key) for each human page load in the log lines."""
    for line in lines:
        try:
            e = json.loads(line)
            r = e['request']
            if r.get('method') != 'GET' or e.get('status') not in (200, 304) or not is_page(r.get('uri', '')):
                continue
            ua = ' '.join(r.get('headers', {}).get('User-Agent', []))
            if not ua or BOT.search(ua):
                continue
            who = r.get('client_ip') or r.get('remote_ip') or ''
            day = dt.datetime.fromtimestamp(float(e['ts'])).date().isoformat()
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
        yield day, hashlib.sha256(f'{who}|{ua}'.encode()).hexdigest()[:16]


def update(state, lines, today):
    counts, recent = state.setdefault('counts', {}), state.setdefault('recent', {})
    cutoff = (today - dt.timedelta(days=KEEP_DAYS)).isoformat()
    for day, key in visits(lines):
        if day in counts or day < cutoff:
            continue  # already frozen, or too old to add safely
        recent.setdefault(day, [])
        if key not in recent[day]:
            recent[day].append(key)
    for day in [d for d in recent if d < cutoff]:
        counts[day] = len(recent.pop(day))
    total = sum(counts.values()) + sum(len(v) for v in recent.values())
    days = sorted([*counts, *recent])
    return {'total': total, 'today': len(recent.get(today.isoformat(), [])),
            'since': days[0] if days else today.isoformat(),
            'updated': dt.datetime.now().astimezone().isoformat(timespec='minutes')}


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(data, f, separators=(',', ':'))
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)


def main():
    try:
        with open(STATE) as f:
            state = json.load(f)
    except FileNotFoundError:
        state = {}
    def lines():
        for name in sorted(glob.glob(LOG + '*')):
            if name.endswith('.gz'):
                continue
            with open(name, errors='replace') as f:
                yield from f
    public = update(state, lines(), dt.date.today())
    write(STATE, state)
    write(OUT, public)
    print(json.dumps(public))


if __name__ == '__main__':
    sys.exit(main())
