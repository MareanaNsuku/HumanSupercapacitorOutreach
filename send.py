#!/usr/bin/env python3
"""Workflow 2: send the pending emails in the queue (up to MAX_EMAILS)."""
import os, sys, time, random, sqlite3
import auto_outreach_github as core

DB = core.SENT_DB
MAX = int(os.environ.get('MAX_EMAILS', '100') or '100')
DRY = os.environ.get('DRY_RUN', 'false').lower() in ('1', 'true', 'yes')

def db():
    return sqlite3.connect(DB)

def set_status(email, status):
    c = db()
    c.execute("UPDATE queue SET status=?, sent_date=datetime('now') WHERE email=?", (status, email))
    c.commit(); c.close()

def undo_bounce(email):
    c = db(); c.execute('DELETE FROM sent WHERE email=? AND bounced=1', (email,)); c.commit(); c.close()

def main():
    core.init_db()
    c = db()
    c.execute("CREATE TABLE IF NOT EXISTS queue (email TEXT PRIMARY KEY, company TEXT, website TEXT, found TEXT, status TEXT DEFAULT 'pending', sent_date TEXT)")
    rows = c.execute("SELECT email, company FROM queue WHERE status='pending' ORDER BY found LIMIT ?", (MAX,)).fetchall()
    total = c.execute("SELECT COUNT(*) FROM queue WHERE status='pending'").fetchone()[0]
    c.close()
    print(f'📬 SEND run: {total} waiting, this session handles {len(rows)}' + (' (DRY RUN: nothing will be sent)' if DRY else ''))
    if DRY:
        for e, n in rows:
            print(f'   would send: {e}  ({n})')
        return
    sent, fails = 0, []
    for i, (email, company) in enumerate(rows, 1):
        if core.is_sent_or_bounced(email):
            set_status(email, 'skipped'); continue
        ok, status = core.send_email(email, company)
        if ok:
            core.mark_sent(email); set_status(email, 'sent'); sent += 1; fails = []
            print(f'   ✅ [{i}/{len(rows)}] {email}')
        else:
            print(f'   ❌ [{i}/{len(rows)}] {email}: {status[:80]}')
            fails.append(email)
            if 'bounce' in status:
                core.mark_bounced(email); set_status(email, 'bounced')
            if len(fails) >= 5:
                for e in fails:
                    set_status(e, 'pending'); undo_bounce(e)
                print('🛑 5 failures in a row: probably the Gmail daily limit or a login problem. Stopped. Those 5 stay in the queue.')
                print(f'\nSent {sent} emails this session.')
                sys.exit(1)
        time.sleep(random.uniform(3, 7))
    print(f'\n🎉 Sent {sent} emails this session.')

if __name__ == '__main__':
    main()
