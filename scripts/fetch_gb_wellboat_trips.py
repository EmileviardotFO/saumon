#!/usr/bin/env python3
"""
Voyages des wellboats ferme -> usine en Ecosse, mis a jour chaque semaine (Global Fishing Watch, jeu « presence »).

Lit   les fermes avec du poisson et les usines d'abattage (scripts/sondes/probe_gfw_presence_sites.py : sites_gb),
      plus les usines tenues a la main (data/scotland_facilities_manual.json).
Ecrit data/scotland_wellboat_trips.json : un voyage = un wellboat reste au moins une heure a une ferme puis au moins
      une heure a une usine, moins de 30 heures plus tard. Cle unique (bateau, heure) : relancer ne duplique rien.
      L'historique 2023-2026 vient de la sonde scripts/sondes/probe_gfw_site_history.py (zones gb et gbplants).
Une fois par semaine au plus (le lundi, ou si la derniere collecte a plus de 6 jours) ; 28 jours relus a chaque fois.
Cle GFW : GGLOBALFISHING_KEY ou GFW_TOKEN.

    GFW_TOKEN=... python3 scripts/fetch_gb_wellboat_trips.py [--force]
"""
import datetime as dt
import json
import os
import re
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'sondes'))
OUT = os.path.join(ROOT, 'data', 'scotland_wellboat_trips.json')
WB = re.compile(r'^(RONJA|INTER |MIGDALE|AQUA |NJORD PIONER|BAKKANES|NORHOLM|MARSALI|OCEAN FJORD|FRUITFUL HARVEST|SETTLER)')
DAYS = 28


def load():
    try:
        return json.load(open(OUT, encoding='utf-8'))
    except Exception:  # noqa: BLE001
        return {'meta': {}, 'trips': []}


def main():
    db = load()
    last = db['meta'].get('fetched')
    today = dt.date.today()
    if '--force' not in sys.argv and last and (today - dt.date.fromisoformat(last)).days < 6 and today.weekday() != 0:
        print('Collecte recente (', last, ') : rien a faire.'); return
    import probe_gfw_presence_sites as P
    import probe_gfw_site_history as H
    if not P.tok:
        print('ATTENTION pas de cle GFW : rien collecte.'); return
    S, _ = P.sites_gb()
    S += [x for x in H.sites_gbplants() if 'Marybank' not in x[2]]
    b = today - dt.timedelta(days=4); a = b - dt.timedelta(days=DAYS)
    nm = dict(db.get('names', {})); nm.update(P.names())
    raw, seen = [], {'farm': set(), 'plant': set()}
    t0 = time.time()
    for s in S:
        if time.time() - t0 > 50 * 60:
            print('ATTENTION temps ecoule : collecte partielle.'); break
        rows, err = H.report(s[5], s[6], a, b, 'HOURLY', s[8] if len(s) > 8 else P.D)
        if rows is None:
            print('ATTENTION', s[2], err[:120]); continue
        k = 'farm' if s[1] == 'farm' else 'plant'
        for m, d, h in rows:
            raw.append((str(m), d[:13], k, s[2], s[3])); seen[k].add(str(m))
    for m in sorted((seen['farm'] & seen['plant']) - set(nm))[:60]:     # noms inconnus : recherche GFW, gardee en cache
        n = P.lookup(m)
        nm[m] = (n[0] if isinstance(n, tuple) else n or '').upper().strip()
    db['names'] = {m: n for m, n in nm.items() if n and WB.match(n)}
    ev = {}
    for m, d, k, n, co in raw:
        boat = nm.get(m, '')
        if boat and WB.match(boat):
            ev.setdefault(boat, []).append((d, k, n, co))
    new = []
    for boat, L in ev.items():
        L.sort(); stays = []
        for d, k, n, co in L:
            t = dt.datetime.strptime(d, '%Y-%m-%d %H')
            if stays and stays[-1][2] == n and (t - stays[-1][1]).total_seconds() <= 3 * 3600:
                stays[-1][1] = t
            else:
                stays.append([t, t, n, k, co])
        for x, y in zip(stays, stays[1:]):
            if x[3] == 'farm' and y[3] == 'plant' and (y[0] - x[1]).total_seconds() <= 30 * 3600 and x[1] > x[0] and y[1] > y[0]:
                new.append({'t': x[1].strftime('%Y-%m-%d %H'), 'farm': x[2], 'co': x[4], 'plant_co': y[4], 'boat': boat})
    have = {(t['boat'], t['t']) for t in db['trips']}
    add = [t for t in new if (t['boat'], t['t']) not in have]
    db['trips'] = sorted(db['trips'] + add, key=lambda t: t['t'])
    db['meta'].update({'fetched': today.isoformat(), 'to': b.isoformat(), 'source': 'Global Fishing Watch, public-global-presence (AIS)',
                       'note': 'A trip = a wellboat at least an hour at a farm, then at least an hour at a harvest plant within 30 hours.'})
    json.dump(db, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    print(f'scotland_wellboat_trips.json : {len(add)} voyages ajoutes, {len(db["trips"])} au total, jusqu au {b}')


if __name__ == '__main__':
    main()
