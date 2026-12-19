"""Official English GACC export, by month, import, partner, kilograms and USD."""
import csv, datetime as dt, math, re
from pathlib import Path

CODES={'03021410':'0','03031310':'1'}
PARTNERS={'303':'GB','326':'NO','357':'FO','601':'AU','412':'CL','501':'CA','322':'IS'}
NAMES={'303':'United Kingdom','326':'Norway','357':'Faroe Islands','601':'Australia','412':'Chile','501':'Canada','322':'Iceland'}

def number(s):
    if not re.fullmatch(r'(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?',s.strip()):
        raise ValueError('nombre invalide')
    value=float(s.replace(',',''))
    if not math.isfinite(value) or value<0:raise ValueError('valeur invalide')
    return value

def read(path):
    result={}
    with Path(path).open(encoding='utf-8-sig',newline='') as fh:
        reader=csv.DictReader(fh)
        if not {'Commodity code','Trading partner code','Trading partner','Quantity','Unit','US dollar','Date of data'} <= set(reader.fieldnames or []):
            raise ValueError('Colonnes GACC absentes')
        for r in reader:
            k=int(r['Date of data'])
            code=r['Commodity code'].strip()
            if code not in CODES or r['Unit'].strip()!='Kilogram' or not 1<=k%100<=12 or k<201801:
                raise ValueError('Produit, mois ou unité inattendu')
            if any(r.get(key) and r[key].strip().lower() not in ('import','imports','i','1') for key in ['Flow','Trade flow','Import/Export']):
                raise ValueError('Flux autre que les importations')
            p=r['Trading partner code'].strip()
            if not re.fullmatch('[0-9]{3}',p) or p=='000' or (p in NAMES and NAMES[p]!=r['Trading partner'].strip()):
                raise ValueError('Partenaire incohérent')
            key=(k,CODES[code],p)
            if key in result:raise ValueError('Doublon mois, produit et origine')
            result[key]=(number(r['Quantity']),number(r['US dollar']))
    if not result:raise ValueError('Fichier vide')
    return result

def observations(folder,periods):
    out={}
    for year in sorted({k//100 for k in periods}):
        base=folder/f'{year}_monthly_by_partner.csv'
        if base.exists():out.update(read(base))
    for path in sorted(folder.glob('??????_monthly_by_partner.csv')):
        k=int(path.name[:6])
        if k not in periods:continue
        batch=read(path)
        if set(row[0] for row in batch)!={k}:raise ValueError('Mois incorrect')
        for f in {r[1] for r in batch}:
            out={key:v for key,v in out.items() if key[:2]!=(k,f)}
        out.update(batch)
    return [(k,f,PARTNERS[p],kg/1000) for (k,f,p),(kg,usd) in out.items()
            if k in periods and p in PARTNERS and kg>0 and usd>0]
