"""Sonde : tables Hagstova UH01 ; cherche une serie exportations par pays et produit couvrant 2022 (saumon frais entier 0302 14)."""
import json, requests
B = 'https://statbank.hagstova.fo/api/v1/en/H2/UH/UH01/'
H = {'User-Agent': 'Mozilla/5.0 saumon-dashboard'}
r = requests.get(B, headers=H, timeout=60); print(r.status_code)
tabs = r.json() if r.ok else []
for t in tabs: print('TAB', t.get('id'), '|', t.get('text'), '|', t.get('updated'))
for t in tabs:
    tid = t.get('id')
    if not tid or not tid.endswith('.px'):
        continue
    m = requests.get(B + tid, headers=H, timeout=60)
    if not m.ok:
        continue
    j = m.json()
    print('\n==', tid, j.get('title'))
    for v in j.get('variables', []):
        vals = v.get('values', []); txt = v.get('valueTexts', [])
        print('   ', v.get('code'), len(vals), vals[:4], vals[-4:], [x for x in txt if 'almon' in x or 'Laks' in x or '0302' in x][:4])
