"""Sonde 2 : contenu des fichiers de transparence Sernapesca et du calendrier des repos par ACS."""
import io, re, requests, openpyxl, pdfplumber
UA = {'User-Agent': 'Mozilla/5.0 (salmon-outlook research)'}
B = 'https://www.sernapesca.cl/app/uploads/'
for u in ('2026/08/Cosechas_2023_202520_v20260826.xlsx', '2026/08/Mortalidades_2023_202520_v20260826-1.xlsx', '2026/08/Tratamientos_2023_202520_v20260826.xlsx'):
    p = requests.get(B + u, headers=UA, timeout=180)
    wb = openpyxl.load_workbook(io.BytesIO(p.content), read_only=True, data_only=True)
    for ws in wb.worksheets:
        rows = list(ws.iter_rows(values_only=True))
        print('FILE', u.split('/')[-1], 'SHEET', ws.title, len(rows))
        nz = [r for r in rows if any(c is not None for c in r)]
        for r in nz[:14]: print('   ', [str(c)[:34] for c in r])
        print('    ...'); 
        for r in nz[-3:]: print('   ', [str(c)[:34] for c in r])
p = requests.get(B + '2018/03/Descansos-sanitarios-coordinados-ACS-desde-2026_v20261009.pdf', headers=UA, timeout=180)
print('PDF', p.status_code, len(p.content))
with pdfplumber.open(io.BytesIO(p.content)) as pdf:
    t = '\n'.join((pg.extract_text() or '') for pg in pdf.pages)
print(len(pdf.pages), 'pages'); print(t[:6000])
