#!/usr/bin/env python3
"""Workflow 1: find SA companies, collect emails, add them to the send queue. Sends NOTHING."""
import os, sys, time, random, sqlite3, urllib.parse
import auto_outreach_github as core

LIMIT = int(os.environ.get('SCRAPE_LIMIT', '50'))
DB = core.SENT_DB
QUERIES = [
    'gym equipment supplier', 'fitness equipment manufacturer', 'exercise bike supplier',
    'commercial gym equipment', 'bicycle shop', 'cycling equipment supplier',
    'supercapacitor supplier', 'battery supplier', 'energy storage company',
    'solar energy company', 'renewable energy developer', 'off-grid power company',
    'defibrillator supplier', 'medical device supplier', 'hospital equipment supplier',
    'mechatronics engineering company', 'embedded systems developer',
    'electronics component supplier', 'prototype manufacturer',
    'mechanical engineering workshop', 'maker space', 'innovation hub', 'startup incubator',
]
EXCLUDED = [
    'facebook.', 'twitter.', 'linkedin.', 'instagram.', 'youtube.', 'google.', 'wikipedia.',
    'yellowpages', 'bizcommunity', 'showme.co.za', 'pnet.co.za', 'careerjet', 'adzuna',
    'careers24', 'jobmail', 'bestjobs', 'glassdoor', 'jobvine', 'myjobmag', 'jobspace',
    'careerjunction', 'gumtree', 'junkmail', 'olx.', 'cylex', 'tuugo', 'hotfrog', 'sayellow',
    'brabys', 'infobel', 'southafricaonline', 'findit.co.za', 'sabusiness', 'localbusiness',
    'property24', 'privateproperty', 'autotrader', 'cars.co.za', 'takealot', 'makro.co.za',
    'news24', 'iol.co.za', 'timeslive', 'dailymaverick', 'mybroadband',
    'firmania', 'snupit', 'businesslist', 'zaubee', 'yep.co.za', 'ananzi', 'saprofile',
    'bizdirectory', 'directory', 'listings', 'kompass', 'africabizinfo', 'connectingthedots',
]
CITIES = ['', ' Johannesburg', ' Cape Town', ' Durban', ' Pretoria', ' Gqeberha', ' Bloemfontein', ' Polokwane', ' Nelspruit', ' East London']
BAD_ENDINGS = ('.png', '.jpg', '.jpeg', '.gif', '.webp', '.svg', '.css', '.js')
BAD_WORDS = ('example', 'sentry', 'wixpress', 'domain.com', 'yourname', 'email.com', 'name@')

def db():
    return sqlite3.connect(DB)

def init_queue():
    core.init_db()
    c = db()
    c.execute("CREATE TABLE IF NOT EXISTS queue (email TEXT PRIMARY KEY, company TEXT, website TEXT, found TEXT, status TEXT DEFAULT 'pending', sent_date TEXT)")
    c.commit(); c.close()

def in_queue(email):
    c = db(); r = c.execute('SELECT 1 FROM queue WHERE email=?', (email,)).fetchone(); c.close()
    return r is not None

def add_to_queue(email, company, website):
    c = db()
    c.execute("INSERT OR IGNORE INTO queue (email, company, website, found, status) VALUES (?, ?, ?, datetime('now'), 'pending')", (email, company, website))
    c.commit(); c.close()

def _search_once(query):
    from ddgs import DDGS
    for backend in ('auto', 'yahoo'):
        try:
            res = DDGS().text(query + ' site:co.za', region='za-en', max_results=30, backend=backend) or []
            links = [r.get('href', '') for r in res if r.get('href')]
            if links:
                return links
        except Exception as e:
            print(f'      {backend} failed: {str(e)[:50]}')
    return []

def search(query):
    for attempt in range(2):
        links = _search_once(query)
        if links:
            return links
        if attempt == 0:
            print('      retrying in 10s...')
            time.sleep(10)
    return []

def ok_domain(d):
    if not (d.endswith('.za') or d.endswith('.africa')):
        return False
    if any(d.endswith(x) for x in ('.ac.za', '.edu.za', '.school.za', '.gov.za')):
        return False
    return not any(ex in d for ex in EXCLUDED)

def find_companies():
    random.shuffle(QUERIES)
    found, seen = [], set()
    for q in [x + random.choice(CITIES) for x in QUERIES]:
        print(f'🔎 {q}')
        links = search(q)
        new = 0
        for url in links:
            d = urllib.parse.urlparse(url).netloc.lower().replace('www.', '')
            if not d or d in seen or not ok_domain(d) or core.already_scraped_domain(d):
                continue
            seen.add(d); new += 1
            found.append((d.split('.')[0].capitalize(), 'https://' + d))
            if len(found) >= LIMIT:
                break
        print(f'      {len(links)} results, {new} new SA companies')
        if len(found) >= LIMIT:
            break
        time.sleep(random.uniform(4, 8))
    return found

def clean(addr):
    a = addr.strip().strip('.').lower()
    if '@' not in a or a.endswith(BAD_ENDINGS) or any(w in a for w in BAD_WORDS):
        return None
    return a

def main():
    init_queue()
    print(f'🚀 SCRAPE run: looking for up to {LIMIT} new companies (no emails are sent)')
    companies = find_companies()
    print(f'✅ {len(companies)} new companies to check\n')
    if not companies:
        print('❌ No new companies found. Search may be blocked today.')
        sys.exit(1)
    added = 0
    for i, (name, site) in enumerate(companies, 1):
        print(f'📌 [{i}/{len(companies)}] {name} ({site})')
        try:
            raw = core.scrape_emails(site, max_pages=10)
            addrs = {clean(a) for a in raw.split(',')} if raw else set()
            addrs.discard(None)
            good = [a for a in addrs if core.has_mx(a.split('@')[1]) and core.mailbox_exists(a)]
            fresh = [a for a in good if not core.is_sent_or_bounced(a) and not in_queue(a)]
            for a in fresh:
                add_to_queue(a, name, site)
            added += len(fresh)
            print(f'   found {len(addrs)}, valid {len(good)}, queued {len(fresh)}')
        except Exception as e:
            print(f'   💥 {str(e)[:80]}')
        core.mark_domain_scraped(site.split('/')[2])
    c = db(); pending = c.execute("SELECT COUNT(*) FROM queue WHERE status='pending'").fetchone()[0]; c.close()
    print(f'\n🎉 Queued {added} new emails. Waiting in queue: {pending}')

if __name__ == '__main__':
    main()
