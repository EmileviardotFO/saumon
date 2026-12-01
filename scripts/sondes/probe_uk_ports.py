"""Sonde : importations britanniques de saumon entier frais (03021400) par mois, pays et port d'entree (HMRC OTS)."""
import base64, collections, gzip, json, re, requests

B = 'https://api.uktradeinfo.com'
H = {'User-Agent': 'Mozilla/5.0 saumon-dashboard'}


def pages(url):
    out = []
    while url:
        r = requests.get(url, headers=H, timeout=180)
        r.raise_for_status()
        j = r.json()
        out += j.get('value', [])
        url = j.get('@odata.nextLink')
    return out


fl = pages(B + '/FlowType'); print('FLOWS', fl)
imp = {f['FlowTypeId'] for f in fl if re.search(r'mport', ' '.join(str(v) for v in f.values()))}
cm = {c['CountryId']: (c.get('CountryCodeAlpha') or '').strip() for c in pages(B + '/Country')}
ports = pages(B + '/Port'); print('PORT keys', list(ports[0].keys()), len(ports))
pm = {p['PortId']: (p.get('PortName') or p.get('PortCodeAlpha') or str(p['PortId'])) for p in ports}
out = {}
for code in (3021400, 3044100):
    rows = pages(B + '/OTS?$filter=' + requests.utils.quote('CommodityId eq %d and MonthId ge 202301' % code))
    print(code, len(rows), 'lignes ; cles', list(rows[0].keys()) if rows else None)
    agg = collections.defaultdict(lambda: [0.0, 0.0])
    for r in rows:
        if r['FlowTypeId'] not in imp:
            continue
        c = cm.get(r['CountryId'], '?')
        if c not in ('FO', 'NO', 'IS', 'IE'):
            c = 'XX'
        a = agg[(r['MonthId'], c, pm.get(r.get('PortId'), str(r.get('PortId'))), r['FlowTypeId'])]
        a[0] += r.get('NetMass') or 0; a[1] += r.get('Value') or 0
    out[str(code)] = [[k[0], k[1], k[2], k[3], round(v[0]), round(v[1])] for k, v in sorted(agg.items())]
print('==NI==' + base64.b64encode(gzip.compress(json.dumps(out, separators=(',', ':')).encode())).decode() + '==CF==')
