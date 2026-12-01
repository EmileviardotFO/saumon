"""Sonde : relit les messages recus par le sujet ntfy (secret NTFY_TOPIC) depuis 12 h, sans afficher le sujet."""
import json, os, urllib.request
t = os.environ.get('NTFY_TOPIC', '').strip()
print('topic present', bool(t), 'longueur', len(t))
with urllib.request.urlopen(f'https://ntfy.sh/{t}/json?poll=1&since=12h', timeout=30) as r:
    for line in r.read().decode().splitlines():
        m = json.loads(line)
        print(m.get('time'), m.get('event'), '|', m.get('title'), '| prio', m.get('priority'), '| tags', m.get('tags'), '| click', bool(m.get('click')), '| actions', len(m.get('actions') or []), '| len', len(m.get('message') or ''), '| attachment', bool(m.get('attachment')))
