#!/usr/bin/env python3
"""
data/scotland_stocking.json : mises a l'eau de smolts en Ecosse, ferme par ferme, en croisant trois sources.

  1. Releves de poux hebdomadaires (data/scotland_cycles.json) : la date, 2 a 3 semaines apres (debut de cycle,
     « Site recently stocked »). Pas de volume.
  2. Declarations mensuelles a la SEPA (farming/donnees_gb/se_monthly_reports.csv) : la biomasse du site, en tonnes,
     chaque mois. Le premier mois avec du poisson apres une periode vide donne le tonnage mis a l'eau (biomasse
     maximale des deux premiers mois : les mises a l'eau s'etalent souvent sur plusieurs semaines). Publiees par lots,
     9 a 12 mois de retard.
  3. Wellboats (data/scotland_wellboats.json, AIS) : escales classees « smolts » sur le site autour de la date.

Les sites SEPA sont rattaches aux sites des releves de poux par les coordonnees (moins de 1,5 km).
Quand la SEPA n'a pas encore publie le mois, le tonnage est estime : capacite autorisee du site x tonnes de smolts
par tonne de capacite, ratio median du fermier sur ses mises a l'eau de 2021 a la derniere annee publiee.

    python3 scripts/build_scotland_stocking.py
"""
import collections
import csv
import datetime as dt
import json
import math
import os
import statistics as st

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GB = os.path.join(ROOT, 'farming', 'donnees_gb')
OUT = os.path.join(ROOT, 'data', 'scotland_stocking.json')


def fl(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def mkey(d):
    """'01-Dec-2025' -> 202512"""
    return int(dt.datetime.strptime(d, '%d-%b-%Y').strftime('%Y%m'))


def madd(k, n):
    y, m = divmod(k // 100 * 12 + k % 100 - 1 + n, 12)
    return y * 100 + m + 1


def main():
    C = json.load(open(os.path.join(ROOT, 'data', 'scotland_cycles.json')))
    last_week = C['meta']['last_week']
    # coordonnees des sites des releves de poux
    xy = {}
    for f in ('ms_sea_lice_archive.csv', 'ms_sea_lice_current.csv'):
        p = os.path.join(GB, f)
        if os.path.exists(p):
            for r in csv.DictReader(open(p, encoding='utf-8-sig')):
                e, n = fl(r['Easting']), fl(r['Northing'])
                if e and n:
                    xy[r['Site No']] = (e, n)
    # SEPA : biomasse mensuelle par site
    sepa = collections.defaultdict(dict)
    sxy, sname = {}, {}
    for r in csv.DictReader(open(os.path.join(GB, 'se_monthly_reports.csv'), encoding='utf-8-sig')):
        if not (r.get('Water Type') or '').lower().startswith('sea'):
            continue
        try:
            k = mkey(r['Year'])
        except ValueError:
            continue
        b = fl(r['Actual Biomass on Site (tonnes)'])
        if b is None:
            continue
        s = r['SEPA Site']
        sepa[s][k] = max(b, sepa[s].get(k, 0))
        e, n = fl(r['Easting']), fl(r['Northing'])
        if e and n:
            sxy[s] = (e, n)
        sname[s] = r['Site Name']
    sepa_last = max(k for v in sepa.values() for k in v)
    # mois SEPA « complet » : au moins 80 % du nombre habituel de declarations
    cnt = collections.Counter(k for v in sepa.values() for k in v)
    ks = sorted(cnt)
    usual = st.median(cnt[k] for k in ks[-24:-6])
    sepa_full = max(k for k in ks if cnt[k] >= 0.8 * usual)
    # rattachement site poux -> sites SEPA (un site poux peut couvrir plusieurs permis SEPA voisins)
    link = collections.defaultdict(list)
    for no, (e, n) in xy.items():
        for s, (e2, n2) in sxy.items():
            if math.hypot(e - e2, n - n2) < 1500:
                link[no].append(s)
    # mises a l'eau d'apres la SEPA : premier mois avec poisson apres >= 2 mois vides
    def sepa_stock(sids, around):
        """tonnage mis a l'eau sur les sites SEPA rattaches, pour une date de cycle (mois) ; None si non publie."""
        best = None
        for s in sids:
            ser = sepa[s]
            for k in sorted(ser):
                if abs((k // 100 * 12 + k % 100) - (around // 100 * 12 + around % 100)) > 2:
                    continue
                prev = [ser.get(madd(k, -i)) for i in (1, 2)]
                if ser[k] > 0 and all(p is not None and p < 0.15 * ser[k] for p in prev):
                    t = max(ser[k], ser.get(madd(k, 1), 0) if madd(k, 1) <= sepa_last else 0)
                    best = (best or [k, 0]); best[0] = min(best[0], k); best[1] += t
                    break
        return best
    # wellboats « smolts »
    W = json.load(open(os.path.join(ROOT, 'data', 'scotland_wellboats.json')))
    wb = collections.defaultdict(list)
    for v in W.get('visits') or []:
        if v.get('kind') == 'wellboat':
            wb[v['site']].append(v)
    ais_first = (W.get('meta') or {}).get('first', '')[:10]
    # evenements
    sites = C['sites']
    ev = []
    for site, a, b, left, open_, wd, months in C['cycles']:
        if left:
            continue
        s = sites.get(site) or {}
        if s.get('co') in (None, 'Other'):
            continue
        k = int(a[:4] + a[5:7])
        sp = sepa_stock(link.get(site, []), k) if k <= sepa_last else None
        d0 = dt.date.fromisoformat(a)
        boats = [{'boat': v['boat'], 'from': v['from'][:10], 'why': v['why']} for v in wb.get(site, [])
                 if -21 <= (dt.date.fromisoformat(v['from'][:10]) - d0).days <= 35]
        ev.append({'site': site, 'name': s.get('name'), 'co': s['co'], 'week': a, 'cap': s.get('cap'), 'open': bool(open_),
                   'sepa_month': sp[0] if sp else None, 'sepa_t': round(sp[1]) if sp else None,
                   'sepa_status': 'found' if sp else ('not yet published' if k > sepa_full else 'not found'), 'boats': boats})
    # accord des sources (la ou la SEPA est publiee)
    chk = [e for e in ev if e['sepa_status'] != 'not yet published']
    found = [e for e in chk if e['sepa_month']]
    lag = collections.Counter((e['sepa_month'] // 100 * 12 + e['sepa_month'] % 100) - (int(e['week'][:4]) * 12 + int(e['week'][5:7])) for e in found)
    # ratio tonnes de smolts / tonne de capacite par fermier
    ratio = {}
    for c in sorted({e['co'] for e in ev}):
        v = [e['sepa_t'] / e['cap'] for e in found if e['co'] == c and e['cap'] and e['week'] >= '2021-06-01' and e['sepa_t'] > 0]
        if len(v) >= 4:
            ratio[c] = {'n': len(v), 'median': round(st.median(v), 3), 'q1': round(st.quantiles(v, n=4)[0], 3), 'q3': round(st.quantiles(v, n=4)[2], 3)}
    for e in ev:
        if e['sepa_t'] is None and e['cap'] and e['co'] in ratio:
            e['est_t'] = round(e['cap'] * ratio[e['co']]['median'])
    ev.sort(key=lambda e: e['week'], reverse=True)
    # tonnage par fermier et par annee (publie + estime)
    yr = collections.defaultdict(lambda: collections.defaultdict(lambda: {'n': 0, 'sepa_t': 0, 'est_t': 0, 'cap': 0}))
    for e in ev:
        x = yr[e['co']][e['week'][:4]]
        x['n'] += 1; x['cap'] += e['cap'] or 0
        x['sepa_t'] += e['sepa_t'] or 0; x['est_t'] += e.get('est_t') or 0
    # meme periode chaque annee (1er janvier -> jour de la derniere semaine), pour comparer l'annee en cours
    doy = dt.date.fromisoformat(last_week).timetuple().tm_yday
    ytd = collections.defaultdict(lambda: collections.defaultdict(lambda: {'n': 0, 't': 0, 'cap': 0}))
    for e in ev:
        if dt.date.fromisoformat(e['week']).timetuple().tm_yday <= doy:
            x = ytd[e['co']][e['week'][:4]]
            x['n'] += 1; x['cap'] += round(e['cap'] or 0); x['t'] += (e['sepa_t'] if e['sepa_t'] is not None else e.get('est_t')) or 0
    out = {'meta': {'built': dt.date.today().isoformat(), 'lice_last_week': last_week, 'sepa_last_month': sepa_last, 'sepa_last_complete_month': sepa_full,
                    'ais_first': ais_first,
                    'sources': ['Scottish Government weekly sea-lice counts (date of stocking)', 'SEPA monthly site returns (tonnes on site; published by batches, months late)',
                                'AIS wellboat calls (aisstream.io)'],
                    'note': ('Stocking week from the lice reports; tonnes = SEPA biomass in the first month(s) with fish after the site was empty. '
                             'Where SEPA has not published yet, tonnes are estimated from the site\'s licensed capacity and the farmer\'s usual smolt tonnes per tonne of capacity.')},
           'check': {'events_with_sepa': len(chk), 'matched': len(found),
                     'lag_months': {str(k): v for k, v in sorted(lag.items())}},
           'ratio': ratio,
           'ytd': {c: dict(sorted(d.items())) for c, d in ytd.items()},
           'years': {c: dict(sorted(d.items())) for c, d in yr.items()},
           'events': ev}
    json.dump(out, open(OUT, 'w'), separators=(',', ':'), ensure_ascii=False, allow_nan=False)
    print('Ecrit', OUT, len(ev), 'mises a l eau ; SEPA jusqu a', sepa_last, '(complet', sepa_full, ') ;', len(found), '/', len(chk), 'retrouvees a la SEPA ; ecart', dict(lag))
    print('ratio', ratio)


if __name__ == '__main__':
    main()
