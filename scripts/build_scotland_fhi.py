#!/usr/bin/env python3
"""
data/scotland_fhi.json : evenements de mortalite declares au Fish Health Inspectorate (Marine Directorate, Ecosse),
depuis 2014, ferme par ferme et semaine par semaine : poids moyen des poissons touches, taux de la semaine,
nombre de poissons morts, cause. Fichier brut : farming/donnees_gb/fhi_mortality.xlsx (collecte quotidienne).

Sert a : l'historique long de la mortalite (par an, par eleveur, par cause), le poids REEL des poissons de chaque
ferme (dernier poids declare), et une courbe de croissance observee (gain de poids par mois selon le poids),
pour projeter ce poids jusqu'a aujourd'hui.
Un evenement n'est declare qu'au-dessus des seuils de mortalite hebdomadaire : une ferme sans evenement n'est
pas une ferme sans morts.

    python3 scripts/build_scotland_fhi.py
"""
import collections, datetime as dt, json, os, re, statistics
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'farming', 'donnees_gb', 'fhi_mortality.xlsx')
OUT = os.path.join(ROOT, 'data', 'scotland_fhi.json')
CO = [('mowi', 'Mowi'), ('marine harvest', 'Mowi'), ('scottish sea', 'Scottish Sea Farms'), ('cooke', 'Cooke'), ('bakkafrost', 'Bakkafrost Scotland'),
      ('scottish salmon comp', 'Bakkafrost Scotland'), ('loch duart', 'Loch Duart'), ('grieg', 'Scottish Sea Farms'), ('organic sea', 'Organic Sea Harvest'),
      ('wester ross', 'Mowi'), ('kames', 'Kames'), ('dawnfresh', 'Dawnfresh'), ('hendrix', 'Hendrix Genetics')]
CAUSES = [('gills', r'gill|agd|cgd|amoeb'), ('viral', r'vir|cms|\bpd\b|hsmi|ipn|pancreas|cardiomyo'), ('bacterial', r'bacter|pasteur|pastur|yersin|furunc|moritella|tenaci|vibrio|winter ulcer'),
          ('jellyfish / plankton', r'jelly|plankton|algal|algae|bloom|hydro|clytia|muggiaea'), ('treatment / handling', r'treat|handl|thermo|hydrolic|fresh ?water|bath|transfer|grading|mechanical'),
          ('environment', r'environ|oxygen|\bdo\b|storm|weather|temperature'), ('lice', r'lice|louse'), ('predators', r'seal|predat'), ('maturation', r'matur'), ('other', r'.')]


def company(n):
    s = str(n).lower()
    for k, v in CO:
        if k in s: return v
    return 'Other'


def weight(s):
    s = str(s).lower().replace(',', '.')
    m = re.search(r'([\d.]+)\s*(kg|g)\b', s) or re.search(r'([\d.]+)\s*(kg|g)', s)
    if not m: return None
    try: v = float(m.group(1))
    except ValueError: return None
    v = v if m.group(2) == 'kg' else v / 1000
    return round(v, 3) if 0.02 <= v <= 12 else None


def causes(t):
    s = str(t).lower() if isinstance(t, str) else ''
    out = [c for c, rx in CAUSES[:-1] if re.search(rx, s)]
    return out or (['other'] if s.strip() else ['not explained'])


def norm(n):
    return re.sub(r'[^a-z0-9 ]', '', str(n).split(',')[0].lower()).strip()


def main():
    d = pd.read_excel(SRC)
    d['s'] = pd.to_datetime(d['Start Date'], errors='coerce'); d['e'] = pd.to_datetime(d['End Date'], errors='coerce')
    d = d[d['s'].notna() & (d['Water Type'].astype(str).str.upper().str.strip() == 'SW') & (d['Species'].astype(str).str.upper().str.strip() == 'SAL')].copy()
    d['co'] = d['Reporting Business Name'].map(company); d['w'] = d['Average weight of affected population'].map(weight)
    d['rate'] = pd.to_numeric(d['Mortality rate recorded(%)'], errors='coerce'); d['n'] = pd.to_numeric(d['Total mortality during event'], errors='coerce')
    d['c'] = d['Explained  reasons'].map(causes); d['site'] = d['Site Name'].astype(str).str.strip(); d['k'] = d['site'].map(norm)
    d = d.sort_values('s')
    # 1. par an : secteur et eleveurs
    years = {}
    for y, g in d.groupby(d['s'].dt.year):
        cc = collections.Counter(); cn = collections.Counter()
        for cs, n in zip(g['c'], g['n'].fillna(0)):
            for c in cs: cc[c] += 1; cn[c] += n / len(cs)
        years[int(y)] = {'events': int(len(g)), 'fish': int(g['n'].sum()), 'sites': int(g['k'].nunique()),
                         'co': {c: {'events': int(len(x)), 'fish': int(x['n'].sum()), 'sites': int(x['k'].nunique())} for c, x in g.groupby('co')},
                         'causes': {c: [cc[c], int(cn[c])] for c in cc}}
    months = {f'{y}{m:02d}': [int(len(g)), int(g['n'].sum())] for (y, m), g in d.groupby([d['s'].dt.year, d['s'].dt.month])}
    # 2. croissance observee : paires d'evenements d'une meme ferme a 3-10 semaines d'ecart, poids en hausse
    gains = collections.defaultdict(list)
    for k, g in d[d['w'].notna() & (d['w'] >= 0.08)].groupby('k'):
        r = list(zip(g['s'], g['w']))
        for i in range(len(r)):
            for j in range(i + 1, len(r)):
                days = (r[j][0] - r[i][0]).days
                if days < 21: continue
                if days > 70: break
                g_m = (r[j][1] - r[i][1]) / days * 30.44
                if -0.1 <= g_m <= 1.2: gains[min(6, int(r[i][1]))].append(g_m)
                break
    growth = {str(b): round(statistics.median(v), 3) for b, v in sorted(gains.items()) if len(v) >= 15}
    # 3. par ferme : derniers evenements, dernier poids declare
    today = d['s'].max()
    sites = {}
    for k, g in d.groupby('k'):
        last = g.iloc[-1]
        if (today - last['s']).days > 540: continue
        gw = g[g['w'].notna()]
        rec = g[g['s'] >= today - pd.Timedelta(days=365)]
        ev = [[r.s.strftime('%Y-%m-%d'), None if pd.isna(r.w) else float(r.w), None if pd.isna(r.rate) else round(float(r.rate), 1), None if pd.isna(r.n) else int(r.n), ', '.join(r.c)] for r in g.tail(40).itertuples()]
        sites[k] = {'name': last['site'], 'co': last['co'], 'no': str(last['Site No.']),
                    'w': None if gw.empty else [gw.iloc[-1]['s'].strftime('%Y-%m-%d'), float(gw.iloc[-1]['w'])],
                    'events_12m': int(len(rec)), 'fish_12m': int(rec['n'].sum()), 'first': g['s'].min().strftime('%Y-%m'), 'ev': ev}
    out = {'meta': {'built': dt.date.today().isoformat(), 'last_event': today.strftime('%Y-%m-%d'), 'first_event': d['s'].min().strftime('%Y-%m-%d'), 'events': int(len(d)),
                    'source': 'Marine Directorate, Fish Health Inspectorate: mortality events reported by salmon farmers (seawater, Atlantic salmon)',
                    'url': 'https://www.gov.scot/publications/fish-health-inspectorate-mortality-information/',
                    'note': 'An event is reported only above the weekly mortality thresholds, so a farm with no event is not a farm with no deaths. Weights are the average weight of the affected fish as declared. Growth = median monthly weight gain between two events of the same farm 3 to 10 weeks apart, by weight class.'},
           'years': years, 'months': months, 'growth_kg_per_month': growth, 'sites': sites}
    json.dump(out, open(OUT, 'w'), separators=(',', ':'), ensure_ascii=False, allow_nan=False)
    print('scotland_fhi.json :', len(d), 'evenements,', len(sites), 'fermes ; croissance', growth)
    for y in sorted(years)[-4:]: print(y, years[y]['events'], years[y]['fish'], {c: v['fish'] for c, v in years[y]['co'].items()})


if __name__ == '__main__':
    main()
