#!/usr/bin/env python3
"""
Chine : importations de saumon atlantique par mois et par pays d'origine, douanes chinoises.

    python3 scripts/build_china_customs.py      -> data/china_customs.json

Source : Administration generale des douanes de Chine, requete en ligne publique http://stats.customs.gov.cn/
(Flow: Import ; Currency: US dollar ; By month ; commodity 03021410 frais et 03031310 congele ; par « trading partner »).
Le site ne se laisse pas lire par un script depuis nos serveurs : l'export est fait a la main, un fichier par annee, et
depose dans data/manual/china_customs/. Ce script lit tous les .csv du dossier (les mois d'un fichier plus recent remplacent
ceux d'un plus ancien). Publie vers le 20 du mois suivant : plus rapide que les statistiques des pays exportateurs.
Quantites en kg, valeur en dollars a l'arrivee (CIF).
"""
import collections
import csv
import datetime as dt
import glob
import re
from pathlib import Path
import gacc_monthly
import io
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'data', 'manual', 'china_customs')
OUT = os.path.join(ROOT, 'data', 'china_customs.json')
FORM = {'03021410': 'fresh', '03031310': 'frozen', '03031300': 'frozen'}
NAME = {'United Kingdom': 'Scotland', 'Faroe Islands': 'Faroes'}
MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
ml = lambda k: f'{MON[k % 100 - 1]} {k // 100}'


def main():
    rows = {}
    for p in sorted(glob.glob(os.path.join(SRC, '*.csv')), key=lambda p:(bool(re.fullmatch(r'\d{6}_monthly_by_partner.csv',os.path.basename(p))),os.path.basename(p))):
        if re.fullmatch(r'\d{6}_monthly_by_partner.csv', os.path.basename(p)):
            k = int(os.path.basename(p)[:6])
            batch = gacc_monthly.read(Path(p))
            if {key[0] for key in batch} != {k} or {key[1] for key in batch} != {'0','1'}:
                raise ValueError('Expected both products and exactly one month')
            rows = {key:v for key,v in rows.items() if key[0]!=k}
        with io.open(p, encoding='utf-8-sig', errors='replace') as f:
            for r in csv.DictReader(f):
                try:
                    k, form = int(r['Date of data']), FORM.get(r['Commodity code'].strip())
                    kg, usd = float(r['Quantity'].replace(',', '')), float(r['US dollar'].replace(',', ''))
                except (KeyError, ValueError, TypeError):
                    continue                                   # fichier sans detail par mois, ou ligne illisible
                if form:
                    rows[(k, form, NAME.get(r['Trading partner'].strip(), r['Trading partner'].strip()))] = (kg / 1000, usd / 1000)
    if not rows:
        print('china customs: no monthly file in', SRC)
        return
    months = sorted({k for k, _, _ in rows})
    out_m = []
    for k in months:
        fr = {o: v for (kk, f, o), v in rows.items() if kk == k and f == 'fresh'}
        fz = {o: v for (kk, f, o), v in rows.items() if kk == k and f == 'frozen'}
        t, u = sum(v[0] for v in fr.values()), sum(v[1] for v in fr.values())
        ly = [v for (kk, f, o), v in rows.items() if kk == k - 100 and f == 'fresh']
        t0 = sum(v[0] for v in ly) if ly else None
        out_m.append({'k': k, 'label': ml(k), 'fresh_t': round(t), 'fresh_t_ly': round(t0) if t0 else None, 'usd_kg': round(u / t, 2) if t else None,
                      'frozen_t': round(sum(v[0] for v in fz.values())),
                      'origins': {o: {'t': round(v[0]), 'share': round(100 * v[0] / t, 1), 'usd_kg': round(v[1] / v[0], 2)} for o, v in sorted(fr.items(), key=lambda x: -x[1][0]) if v[0] >= 20}})
    out = {'meta': {'generated': dt.date.today().isoformat(), 'first': months[0], 'last': months[-1], 'last_label': ml(months[-1]),
                    'source': 'General Administration of Customs of China, online query (stats.customs.gov.cn), exported by hand',
                    'unit': 'tonnes of fresh Atlantic salmon (code 03021410) and frozen (03031310); US dollars per kg at arrival (CIF)',
                    'note': 'Counted by country of origin as declared to Chinese customs.'},
           'months': out_m}
    io.open(OUT, 'w', encoding='utf-8').write(json.dumps(out, ensure_ascii=False, separators=(',', ':')))
    for m in out_m:
        print(m['label'], m['fresh_t'], 't', m['usd_kg'], '$/kg  frozen', m['frozen_t'], {o: (v['t'], v['share'], v['usd_kg']) for o, v in list(m['origins'].items())[:6]})


if __name__ == '__main__':
    main()
