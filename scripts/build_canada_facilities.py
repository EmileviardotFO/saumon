#!/usr/bin/env python3
"""
data/canada_facilities.json : tous les etablissements d'aquaculture de saumon du Canada, pour la carte
(docs/canada-map.html), ranges par nature :
  farm      ferme en mer        data/canada_atl.json (N.-B., N.-E., T.-N. : registres provinciaux) et
                                data/canada_extra.json (C.-B. : sites declares a Peches et Oceans)
  hatchery  ecloserie / a terre data/canada_atl.json (sites 'land')
  plant     usine               data/canada_facilities_manual.json (numero d'agrement de l'ACIA)
  smolt     chargement des smolts
  landing   debarquement de la recolte      } data/canada_facilities_manual.json (escales des wellboats)
  base      port d'attache de wellboats
Les fermes et ecloseries recoivent l'historique des cessions de leur titulaire (cle 'ownership' du fichier manuel).
Seul data/canada_facilities_manual.json est tenu a la main. Rien n'est telecharge.

    python3 scripts/build_canada_facilities.py
"""
import collections
import datetime as dt
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = lambda f: os.path.join(ROOT, 'data', f)


def co(x):
    x = (x or '').lower()
    for k, v in (('cooke', 'Cooke'), ('kelly cove', 'Cooke'), ('cold ocean', 'Cooke'), ('mowi', 'Mowi'), ('northern harvest', 'Mowi'),
                 ('cermaq', 'Cermaq'), ('grieg', 'Cermaq'), ('nova fish', 'Nova Fish Farms'), ('creative', 'Creative Salmon')):
        if k in x:
            return v
    return 'Other'


def main():
    out = []
    try:
        for s in json.load(open(D('canada_atl.json'), encoding='utf-8'))['sites']:
            if not s.get('lat'):
                continue
            sp = s.get('species') or ''
            out.append({'kind': 'farm' if s['type'] == 'marine' else 'hatchery', 'name': s['name'], 'co': co(s.get('group') or s.get('holder')),
                        'holder': s.get('holder') or s.get('group'), 'prov': s['prov'], 'id': s.get('id'), 'species': sp,
                        'salmon': ('salmon' in sp.lower()) or not sp, 'status': s.get('status'), 'lat': round(s['lat'], 5), 'lon': round(s['lon'], 5)})
    except Exception as e:  # noqa: BLE001
        print('ATTENTION canada_atl.json illisible :', repr(e)[:100])
    try:
        L = json.load(open(D('canada_extra.json'), encoding='utf-8'))['carcass']['sites']
        last = max(s['last'] for s in L)
        for s in L:
            if s.get('lat'):
                out.append({'kind': 'farm', 'name': s['n'], 'co': co(s['co']), 'holder': s['co'], 'prov': 'BC', 'id': s['id'], 'species': 'Atlantic Salmon',
                            'salmon': True, 'status': {'grow': 'growing', 'harvest': 'harvesting'}.get(s['st'], 'empty') if s['last'] == last else 'no report since ' + str(s['last']),
                            'area': s.get('amu'), 'lat': round(s['lat'], 5), 'lon': round(s['lon'], 5)})
    except Exception as e:  # noqa: BLE001
        print('ATTENTION canada_extra.json illisible :', repr(e)[:100])
    M = json.load(open(D('canada_facilities_manual.json'), encoding='utf-8'))
    for p in M['plants']:
        out.append({'kind': 'plant', 'name': p['name'], 'co': p['co'] if p['co'] != 'contract' else 'Other', 'prov': p['prov'], 'id': 'CFIA ' + p['ref'],
                    'town': p['town'], 'role': p['role'], 'salmon': True, 'approx': True, 'lat': p['lat'], 'lon': p['lon']})
    for p in M['ports']:
        out.append({'kind': p['kind'], 'name': p['name'], 'co': p['co'], 'prov': p['prov'], 'role': p['why'], 'inferred': p['inferred'], 'salmon': True,
                    'lat': p['lat'], 'lon': p['lon']})
    # historique des cessions, au niveau de la societe titulaire (fichier tenu a la main)
    for x in out:
        if x['kind'] in ('farm', 'hatchery'):
            h = (x.get('holder') or '').lower()
            for c in M.get('ownership', {}).get('chains', []):
                if c['match'] in h and x['prov'] in c['prov']:
                    x['history'] = c['events']; break
    n = collections.Counter(x['kind'] for x in out)
    json.dump({'meta': {'built': dt.date.today().isoformat(), 'counts': dict(n),
                        'sources': 'Provincial aquaculture registers (NB, NS, NL); Fisheries and Oceans Canada (BC sites); Canadian Food Inspection Agency '
                                   '(fish establishments approved for export); Global Fishing Watch (wellboat port visits).',
                        'note': 'Plants are placed at the town or wharf. Ports marked inferred have their role deduced from wellboat calls only.'},
               'sites': out}, open(D('canada_facilities.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print('canada_facilities.json :', dict(n))


if __name__ == '__main__':
    main()
