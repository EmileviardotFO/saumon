"""Sonde : sources plus rapides qu'Eurostat pour les exportations polonaises de saumon.
France (lekiosque, NC8 x pays), Danemark (Statistikbanken KN8MEST), Pologne (dane.gov.pl 1132),
Allemagne (GENESIS, jeton requis), et etat de septembre 2026 dans Eurostat Comext pour la Pologne."""
import io, json, re, zipfile, requests

UA = {'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) saumon-dashboard'}


def show(title):
    print('\n=====', title)


# --- France
show('France lekiosque')
for page in ('telechargement_pays.asp', 'telechargement_produits.asp', 'telechargement_SGBD.asp'):
    u = 'https://lekiosque.finances.gouv.fr/site_fr/telechargement/' + page
    try:
        r = requests.get(u, headers=UA, timeout=60)
        print(u, r.status_code, len(r.text))
        txt = r.content.decode('latin-1', 'replace')
        for m in re.findall(r'(?:href|value)\s*=\s*["\']([^"\']+\.(?:zip|txt|csv|7z)[^"\']*)', txt, re.I)[:60]:
            print('   LINK', m)
        for m in re.findall(r'[Mm]ise à jour[^<]{0,120}|résultats de [a-zéû]+ 20\d\d', txt)[:5]:
            print('   MAJ', m)
        for m in re.findall(r'<option[^>]*>([^<]{0,80})', txt)[:40]:
            print('   OPT', m.strip())
        for m in re.findall(r'<form[^>]*>', txt)[:5]:
            print('   FORM', m)
    except Exception as e:
        print(u, repr(e)[:200])

# --- Danemark
show('Danemark KN8MEST')
try:
    r = requests.get('https://api.statbank.dk/v1/tableinfo/KN8MEST?format=JSON&lang=en', headers=UA, timeout=60)
    print(r.status_code)
    j = r.json()
    print('updated', j.get('updated'), j.get('text'))
    for v in j.get('variables', []):
        vals = v.get('values', [])
        print('  VAR', v['id'], v.get('text'), len(vals), [x['id'] + '=' + x['text'][:30] for x in vals[:6]], '...', [x['id'] for x in vals[-3:]])
        hit = [x['id'] + '=' + x['text'][:40] for x in vals if x['id'] in ('PL', 'POL') or 'Poland' in x['text'] or x['id'].startswith('0302140') or x['id'].startswith('030541')]
        if hit: print('     HIT', hit[:10])
except Exception as e:
    print(repr(e)[:300])

# --- Pologne dane.gov.pl
show('Pologne dane.gov.pl 1132')
for u in ('https://api.dane.gov.pl/1.4/datasets/1132', 'https://api.dane.gov.pl/1.4/datasets/1132/resources?per_page=50'):
    try:
        r = requests.get(u, headers=UA, timeout=60)
        print(u, r.status_code)
        j = r.json()
        d = j.get('data')
        items = d if isinstance(d, list) else [d]
        for it in items[:50]:
            a = (it or {}).get('attributes', {})
            print('   ', a.get('title'), '|', a.get('format'), '|', a.get('modified') or a.get('data_date'), '|', a.get('link') or a.get('download_url') or a.get('file_url'))
            if not isinstance(d, list):
                print('   DESC', (a.get('notes') or a.get('description') or '')[:800])
                print('   FREQ', a.get('update_frequency'), a.get('modified'))
    except Exception as e:
        print(u, repr(e)[:300])
for u in ('https://dbw.stat.gov.pl/en', 'https://dbw.stat.gov.pl/'):
    try:
        r = requests.get(u, headers=UA, timeout=60)
        print(u, r.status_code, len(r.text))
        print('   ', re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', r.text))[:600])
        for m in re.findall(r'href=["\']([^"\']*(?:api|handel|trade|swagger)[^"\']*)', r.text, re.I)[:20]:
            print('   LINK', m)
    except Exception as e:
        print(u, repr(e)[:200])

# --- Allemagne
show('Allemagne GENESIS')
try:
    r = requests.get('https://genesis.destatis.de/genesisWS/rest/2020/helloworld/whoami', headers=UA, timeout=60)
    print('whoami', r.status_code, r.text[:200])
    r = requests.post('https://genesis.destatis.de/genesisWS/rest/2020/catalogue/tables',
                      headers=dict(UA, username='GAST', password='GAST'), data={'selection': '51000-00*', 'pagelength': '50', 'language': 'en'}, timeout=60)
    print('catalogue GAST', r.status_code, r.text[:1500])
except Exception as e:
    print(repr(e)[:300])

# --- Eurostat : septembre 2026 pour la Pologne
show('Eurostat PL 2026-09/10')
BASE = 'https://ec.europa.eu/eurostat/api/comext/dissemination/sdmx/2.1/data/DS-045409'
for flow in (1, 2):
    u = f'{BASE}/M.PL..03021400+03054100+03044100.{flow}.QUANTITY_IN_100KG?startPeriod=2026-08&format=SDMX-CSV'
    try:
        r = requests.get(u, headers=dict(UA, Accept='application/vnd.sdmx.data+csv'), timeout=300)
        tot = {}
        for line in r.text.splitlines()[1:]:
            c = line.split(',')
            try:
                tot[(c[-3], c[4])] = tot.get((c[-3], c[4]), 0) + float(c[-2]) / 10
            except Exception:
                pass
        print('flow', flow, r.status_code, sorted((k, round(v)) for k, v in tot.items()))
        if not tot: print(r.text[:400])
    except Exception as e:
        print(repr(e)[:200])
