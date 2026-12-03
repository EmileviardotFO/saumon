"""Sonde : sources chiliennes par barrio (ACS). Geoportail Subpesca (ACS, concessions), calendrier des repos sanitaires,
fichiers de transparence Sernapesca (mortalites, recoltes, traitements). Ecrit des extraits dans sonde_out/."""
import io, json, os, re, requests
UA = {'User-Agent': 'Mozilla/5.0 (salmon-outlook research)'}
G = 'https://geoportal.subpesca.cl/server/rest/services/GEOP_SUB/SRMPUB_STATS/MapServer'
os.makedirs('sonde_out', exist_ok=True)

def get(u, **k):
    try:
        r = requests.get(u, headers=UA, timeout=180, **k); print('GET', u[:110], r.status_code, len(r.content)); return r
    except Exception as e:
        print('ERR', u[:110], str(e)[:150]); return None

r = get(G + '/7/query', params={'where': '1=1', 'outFields': '*', 'outSR': 4326, 'geometryPrecision': 3, 'f': 'geojson'})
if r is not None and r.ok:
    j = r.json(); F = j.get('features', []); print('ACS', len(F), sorted(f['properties']['AGRUPCONCESIONESID'] for f in F)[:200])
    open('sonde_out/acs.geojson', 'w').write(r.text); print('acs bytes', len(r.text))
r = get(G + '/0/query', params={'where': 'GP_SALMONES=1', 'outFields': 'N_CODIGOCENTRO,TITULAR,AGRUPCONCESIONESID,ESTADO,ESPECIES,REGION,SUPERFICIE,TOPONIMIO', 'returnGeometry': 'false', 'f': 'json'})
if r is not None and r.ok:
    F = r.json().get('features', []); print('concessions', len(F), 'exceeded', r.json().get('exceededTransferLimit'))
    for f in F[:5]: print('  ', f['attributes'])
    import collections
    print('  by region', collections.Counter(f['attributes']['REGION'] for f in F).most_common(6))
    print('  no ACS', sum(1 for f in F if not f['attributes'].get('AGRUPCONCESIONESID')), '| no code', sum(1 for f in F if not f['attributes'].get('N_CODIGOCENTRO')))
    print('  top titulares', collections.Counter(f['attributes']['TITULAR'] for f in F).most_common(12))
r = get(G + '/0/query', params={'where': 'GP_SALMONES=1', 'outFields': 'N_CODIGOCENTRO', 'returnCentroid': 'true', 'returnGeometry': 'false', 'outSR': 4326, 'resultRecordCount': 3, 'f': 'json'})
if r is not None and r.ok: print('centroid sample', r.text[:400])

# calendrier des repos sanitaires
r = get('https://www.sernapesca.cl/informacion-utilidad/descansos-sanitarios/')
pdfs = re.findall(r'href="([^"]+\.pdf)"', r.text) if r is not None and r.ok else []
print('descansos pdfs', pdfs[:8])
import pdfplumber
for u in pdfs[:1]:
    p = get(u)
    if p is not None and p.ok:
        with pdfplumber.open(io.BytesIO(p.content)) as pdf:
            t = '\n'.join((pg.extract_text() or '') for pg in pdf.pages)
        open('sonde_out/descansos.txt', 'w').write(t); print('descansos pages', len(pdf.pages)); print(t[:2500])

# transparence
r = get('https://www.sernapesca.cl/manuales_y_publicaciones/informacion-para-la-transparencia-en-la-acuicultura/')
xl = sorted(set(re.findall(r'href="([^"]+\.xlsx?)"', r.text))) if r is not None and r.ok else []
print('transparence xlsx', xl)
import openpyxl
for u in xl:
    p = get(u)
    if p is None or not p.ok: continue
    try:
        wb = openpyxl.load_workbook(io.BytesIO(p.content), read_only=True, data_only=True)
    except Exception as e:
        print('  open fail', e); continue
    for ws in wb.worksheets[:4]:
        print('  SHEET', ws.title, ws.max_row, ws.max_column)
        for i, row in enumerate(ws.iter_rows(values_only=True)):
            if i >= 9: break
            print('    ', [str(c)[:28] for c in row[:16]])
