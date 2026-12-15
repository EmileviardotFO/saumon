"""Pilote scientifique : collecte OpenAlex et Europe PMC, archive R2 et registre Cerveau.
Lancement : python scripts/collect_science_pilot.py (secrets via environnement).
"""
import os, time, json, hashlib, gzip, re, base64
from urllib.parse import quote
import requests
import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

START=time.monotonic()
LIMIT=100_000_000
used=0
rows={}
errors=[]
bucket=os.environ["R2_BUCKET"]
s3=boto3.client("s3",endpoint_url="https://"+os.environ["R2_ACCOUNT_ID"]+".r2.cloudflarestorage.com",aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"],aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"],region_name="auto",config=Config(connect_timeout=5,read_timeout=10,retries={"total_max_attempts":2}))
def remaining():
    return time.monotonic()-START<480
def get(url,params=None):
    r=requests.get(url,params=params,timeout=30)
    r.raise_for_status()
    return r.json()
def put(key,data):
    s3.put_object(Bucket=bucket,Key=key,Body=data)
def add(doi,title,year,authors,source,pmcid=None,license=None):
    doi=(doi or "").lower().removeprefix("https://doi.org/").strip()
    if not doi or len(rows)>=100 and doi not in rows: return
    row=rows.setdefault(doi,dict(doi=doi,title=title,year=year,authors=authors,sources=[],pmcid=None,license=None,archive=None))
    if source not in row["sources"]: row["sources"].append(source)
    if pmcid: row["pmcid"]=pmcid
    if license: row["license"]=license
def safe(label,fn):
    try: fn()
    except Exception as e:
        errors.append(label+":"+type(e).__name__)
        print("ATTENTION",label,type(e).__name__)
def openalex():
    for topic in ["smolt seawater adaptation","thermal growth coefficient","hypoxia feeding physiology","gill disease harmful algae","salinity welfare stress"]:
        if not remaining(): break
        data=get("https://api.openalex.org/works",{"search":"Atlantic salmon aquaculture "+topic,"per_page":20,"api_key":os.environ["OPENALEX_API_KEY"]})
        for w in data["results"]:
            add(w.get("doi"),w.get("title"),w.get("publication_year"),[a["author"]["display_name"] for a in w.get("authorships",[])],"OpenAlex")
def epmc():
    data=get("https://www.ebi.ac.uk/europepmc/webservices/rest/search",{"query":'("Atlantic salmon" OR "Salmo salar") AND (aquaculture OR farmed) AND OPEN_ACCESS:Y',"format":"json","pageSize":25,"resultType":"core"})
    for w in data["resultList"]["result"]:
        add(w.get("doi"),w.get("title"),w.get("pubYear"),w.get("authorString"),"Europe PMC",w.get("pmcid"),w.get("license"))
def archive():
    global used
    from xml.etree import ElementTree as ET
    for row in rows.values():
        if not remaining() or used>=LIMIT: break
        pmc=row["pmcid"]
        if not pmc or not re.fullmatch(r"PMC\d+",pmc): continue
        try:
            with requests.get("https://www.ebi.ac.uk/europepmc/webservices/rest/"+pmc+"/fullTextXML",stream=True,timeout=25) as r:
                r.raise_for_status()
                buf=bytearray()
                for chunk in r.iter_content(65536):
                    used+=len(chunk)
                    if used>LIMIT or len(buf)+len(chunk)>5_000_000 or not remaining(): break
                    buf.extend(chunk)
                else:
                    root=ET.fromstring(buf)
                    licenses=root.findall(".//article-meta/permissions/license")
                    links=[v for el in licenses for k,v in el.attrib.items() if k.endswith("href")]
                    allowed=[v for v in links if re.fullmatch(r"https?://creativecommons.org/licenses/(by|by-sa)/[0-9.]+/?",v)]
                    if not allowed: continue
                    digest=hashlib.sha256(buf).hexdigest()
                    key="raw/xml/"+digest+".xml.gz"
                    put(key,gzip.compress(buf,mtime=0))
                    row.update(license=allowed[0],archive=key,sha256=digest)
        except Exception as e: errors.append("XML:"+type(e).__name__)
def sync():
    token=os.getenv("CERVEAU_WRITE_TOKEN")
    if not token: raise RuntimeError("CERVEAU_WRITE_TOKEN absent")
    path="10 Seafood/Salmon Outlook/Salmon Outlook — registre scientifique.md"
    url="https://api.github.com/repos/EmileviardotFO/cerveau/contents/"+quote(path)
    headers={"Authorization":"Bearer "+token,"Accept":"application/vnd.github+json"}
    r=requests.get(url,headers=headers,timeout=15);r.raise_for_status(); f=r.json()
    old=base64.b64decode(f["content"]).decode()
    def clean(x): return str(x or "").replace("|","/").replace("\n"," ")
    lines=["","## Pilote API "+run,"","Catalogue R2 : "+catalog,"","| DOI | Titre | Année | Sources | Licence | Archive |","|---|---|---|---|---|---|"]
    for row in rows.values():
        if row["doi"].lower() in old.lower(): continue
        lines.append("| "+" | ".join(clean(x) for x in [row["doi"],row["title"],row["year"],", ".join(row["sources"]),row["license"],row["archive"]])+" |")
    lines.append("\nRéférences du lot : "+str(len(rows))+" ; XML archivés : "+str(sum(bool(r["archive"]) for r in rows.values()))+" ; erreurs : "+str(len(errors))+".")
    if "## Pilote API "+run in old: return
    r=requests.put(url,headers=headers,json={"message":"chatgpt: registre pilote scientifique","sha":f["sha"],"content":base64.b64encode((old+"\n".join(lines)+"\n").encode()).decode()},timeout=20);r.raise_for_status()
run=os.environ.get("GITHUB_RUN_ID","local")+"-"+os.environ.get("GITHUB_RUN_ATTEMPT","1")
catalog="catalog/pilot/"+run+".json.gz"
safe("Europe PMC",epmc)
safe("OpenAlex",openalex)
safe("catalogue initial R2",lambda:put(catalog,gzip.compress(json.dumps(list(rows.values()),ensure_ascii=False).encode(),mtime=0)))
safe("XML R2",archive)
safe("catalogue R2",lambda:put(catalog,gzip.compress(json.dumps(list(rows.values()),ensure_ascii=False).encode(),mtime=0)))
safe("Cerveau",sync)
print(json.dumps({"references":len(rows),"xml_archives":sum(bool(r["archive"]) for r in rows.values()),"download_bytes":used,"errors":errors,"catalog":catalog}))
if errors or not rows: raise SystemExit(1)
