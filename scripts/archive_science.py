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
                    if not allowed:
                        row["archive_status"]="license_not_verified"
                        continue
                    digest=hashlib.sha256(buf).hexdigest()
                    key="raw/xml/"+digest+".xml.gz"
                    put(key,gzip.compress(buf,mtime=0))
                    check=s3.get_object(Bucket=bucket,Key=key)["Body"].read()
                    if hashlib.sha256(gzip.decompress(check)).hexdigest()!=digest: raise ValueError("Hash mismatch")
                    row.update(license=allowed[0],archive=key,sha256=digest)
        except Exception as e: errors.append("XML:"+type(e).__name__)

# Lot persistant : les catalogues originaux restent intacts.
source=os.environ.get("SCIENCE_CATALOG","catalog/pilot/49428317889-1.json.gz")
if not re.fullmatch(r"catalog/pilot/\d+-\d+\.json\.gz",source):
    raise ValueError("Catalogue invalide")
state="archive/state/"+source.split("/")[-1]
try:
    payload=s3.get_object(Bucket=bucket,Key=state)["Body"].read()
except ClientError as e:
    if e.response["Error"]["Code"] not in ("NoSuchKey","404"): raise
    payload=s3.get_object(Bucket=bucket,Key=source)["Body"].read()
rows={r["doi"]:r for r in json.loads(gzip.decompress(payload))}
pending=[r for r in rows.values() if r.get("pmcid") and not r.get("archive")]
pending.sort(key=lambda r:r.get("attempts",0))
allrows=rows
rows={r["doi"]:r for r in pending[:5]}
for row in rows.values():
    row["attempts"]=row.get("attempts",0)+1
    row["last_attempt"]=time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime())
archive()
put(state,gzip.compress(json.dumps(list(allrows.values()),ensure_ascii=False).encode(),mtime=0))
print(json.dumps({"attempted":len(rows),"archived":sum(bool(r.get("archive")) for r in rows.values()),"pending":sum(bool(r.get("pmcid")) and not r.get("archive") for r in allrows.values()),"errors":errors,"state":state}))
if errors: raise SystemExit(1)
