"""Sonde : tables Hagstova UH01 couvrant 2022 (exportations par pays et produit)."""
import json, urllib.request
UA = 'Mozilla/5.0 (X11; Linux x86_64) saumon-dashboard (github.com/emileviardotfo/saumon)'
def get(u):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA, 'Accept': 'application/json'}), timeout=90) as r:
            return json.loads(r.read().decode('utf-8-sig'))
    except Exception as e:
        print('ERR', u[-60:], repr(e)[:120]); return None
for lang in ('en', 'fo'):
    for path in ('H2/UH/UH01/', 'H2/UH/', 'H2/'):
        j = get(f'https://statbank.hagstova.fo/api/v1/{lang}/{path}')
        if j:
            for t in j: print(lang, path, '|', t.get('id'), '|', t.get('text'), '|', t.get('updated'))
            if path == 'H2/UH/UH01/':
                for t in j:
                    if str(t.get('id', '')).endswith('.px'):
                        m = get(f'https://statbank.hagstova.fo/api/v1/{lang}/H2/UH/UH01/' + t['id'])
                        if m:
                            print('  ==', t['id'], m.get('title'))
                            for v in m.get('variables', []):
                                vals = v.get('values', []); txt = v.get('valueTexts', [])
                                print('     ', v.get('code'), len(vals), vals[:3], vals[-3:], [x for x in txt if 'almon' in x or 'aks' in x or '0302' in x][:3])
                break
