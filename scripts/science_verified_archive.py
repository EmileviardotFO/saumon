"""Bounded opt-in XML archive pilot; no model or LLM dependencies.
Run with --live only after account quota check. Default is offline self-contained
counter mode (--registry), not a network operation. No deletion or public data dump.
"""
import argparse
import base64
import hashlib
import json
import os
import re
import time
from urllib.parse import quote
import xml.etree.ElementTree as ET

MAX_DOCS = 10
MAX_BYTES = 20_000_000
MAX_DOC_BYTES = 2_000_000
# Fixed candidates from existing panel and Chile inventory. No broad discovery.
CANDIDATES = (
    "10.1038/s41598-021-93874-6",
    "10.1016/j.prevetmed.2022.105798",
    "10.3389/faquc.2026.1835152",
    "10.3389/fmars.2023.1094247",
    "10.3390/fishes8040212",
    "10.3390/toxins17010035",
    "10.1016/j.aquaculture.2022.738063",
    "10.1016/j.aquaculture.2025.743043",
    "10.1038/s41598-020-68990-4",
    "10.3390/microorganisms8010117",
)
EPMC = "https://www.ebi.ac.uk/europepmc/webservices/rest"
REGISTRY = "10 Seafood/Salmon Outlook/Salmon Outlook — registre scientifique.md"
GITHUB = "https://api.github.com/repos/EmileviardotFO/cerveau/contents/" + quote(REGISTRY)
DOI_RE = re.compile(r"10\.\d{4,9}/[^\s|<>\[\]]+", re.I)
CC_BY = re.compile(r"^https?://creativecommons\.org/licenses/by/4\.0/?$", re.I)

def normalize_doi(value):
    value = value.strip().lower()
    value = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", value)
    return value if re.fullmatch(r"10\.\d{4,9}/[^\s|<>\[\]]+", value) else None

def sha(data):
    return hashlib.sha256(data).hexdigest()

def registry_dois(text):
    """Only explicit primary DOI table cells; excludes incidental citations."""
    result = set()
    for line in text.splitlines():
        if not line.startswith("|"):
            continue
        cell = line.split("|", 2)[1].strip()
        match = re.fullmatch(r"\[([^\]]+)\]\([^\n]+\)", cell)
        if match:
            cell = match.group(1)
        doi = normalize_doi(cell)
        if doi:
            result.add(doi)
    return result

def counters(text, manifests):
    ids = registry_dois(text)
    unique = {m["doi"] for m in manifests if m.get("verified") is True}
    return {"registry_primary_dois":len(ids), "pilot_verified_unique_dois":len(unique),
            "pilot_in_registry":len(unique & ids), "coverage":None,
            "global_archives":None, "validated_analyses":None}

def check_xml(data, doi):
    # Reject DTD/entity declarations and non-article documents before parse.
    if re.search(br"<!\s*(?:DOCTYPE|ENTITY)\b", data, re.I):
        # JATS commonly includes a harmless external DOCTYPE. Refuse internal
        # subset/entity definitions; ElementTree never fetches external DTDs.
        if re.search(br"<!\s*ENTITY\b|<!DOCTYPE[^>]*\[", data, re.I):
            raise ValueError("xml_entity")
    root = ET.fromstring(data)
    if root.tag.rsplit("}",1)[-1] != "article":
        raise ValueError("not_article")
    # Do not accept retraction/correction notices as scientific evidence.
    if any(w in root.get("article-type","").lower() for w in ("retract","correction","expression-of-concern")):
        raise ValueError("excluded_article_type")
    for el in root.iter():
        el.tag = el.tag.rsplit("}",1)[-1]
    meta = root.find("./front/article-meta")
    if meta is None or root.find("./body") is None:
        raise ValueError("no_full_text")
    ids = {normalize_doi(e.text or "") for e in meta.findall("article-id") if e.get("pub-id-type") == "doi"}
    if doi not in ids:
        raise ValueError("doi_mismatch")
    # Only explicit article-level CC BY 4.0 link; no NC/ND or unknown rights.
    links = []
    for lic in meta.findall("./permissions/license"):
        for el in lic.iter():
            links.extend(v for k,v in el.attrib.items() if k.rsplit("}",1)[-1] == "href")
    if not any(CC_BY.fullmatch(v) for v in links):
        raise ValueError("license_unconfirmed")
    if any("creativecommons.org/licenses/" in v and not CC_BY.fullmatch(v) for v in links):
        raise ValueError("license_conflict")
    return "https://creativecommons.org/licenses/by/4.0/"

def base_key(doi):
    return "science/verified-v1/" + sha(doi.encode())

def read_optional(s3,bucket,key):
    try:
        return s3.get_object(Bucket=bucket,Key=key)["Body"].read(MAX_DOC_BYTES+1)
    except Exception as exc:
        code = getattr(exc,"response",{}).get("Error",{}).get("Code")
        if code in ("NoSuchKey","404","NotFound"):
            return None
        raise

def ensure_object(s3,bucket,key,data):
    """A repeated run reads and verifies the same key, never overwrites."""
    old = read_optional(s3,bucket,key)
    if old is None:
        s3.put_object(Bucket=bucket,Key=key,Body=data)
        old = read_optional(s3,bucket,key)
        created = True
    else:
        created = False
    if old is None or len(old)!=len(data) or sha(old)!=sha(data):
        raise ValueError("checksum_mismatch")
    return created

def archive(s3,bucket,doi,data,pmcid,run):
    license_url = check_xml(data,doi)
    digest = sha(data)
    key = base_key(doi)+"/"+digest+".xml"
    created = ensure_object(s3,bucket,key,data)
    record = {"schema":1,"doi":doi,"pmcid":pmcid,"format":"JATS XML","license":license_url,
              "license_evidence":"article-meta/permissions/license href","key":key,"sha256":digest,
              "bytes":len(data),"verified":True,"first_verified_run":run,
              "source":EPMC+"/"+pmcid+"/fullTextXML","scientific_validation":None}
    manifest_key=base_key(doi)+"/manifest.json"
    ensure_object(s3,bucket,manifest_key,json.dumps(record,sort_keys=True).encode())
    return record,created

def existing(s3,bucket,doi):
    raw=read_optional(s3,bucket,base_key(doi)+"/manifest.json")
    if raw is None:
        return None
    m=json.loads(raw)
    extension={"JATS XML":".xml","PDF":".pdf"}.get(m.get("format"))
    if extension is None: raise ValueError("manifest_format")
    expected_key=base_key(doi)+"/"+m["sha256"]+extension
    if m["doi"]!=doi or m["key"]!=expected_key or m.get("verified") is not True:
        raise ValueError("manifest_mismatch")
    data=read_optional(s3,bucket,expected_key)
    if data is None or len(data)!=m["bytes"] or sha(data)!=m["sha256"]:
        raise ValueError("checksum_mismatch")
    if extension==".xml": check_xml(data,doi)
    else:
        from science_pdf_pilot import check_pdf
        check_pdf(data,doi)
    return m

def registry_append(old,manifests):
    """Append evidence even if DOI is already present. One evidence row per hash."""
    rows=[]
    for m in sorted(manifests,key=lambda m:m["doi"]):
        marker="verified-v1:"+m["sha256"]
        if marker in old:
            continue
        rows.append("| "+ " | ".join([m["doi"],m["license"],m["key"],str(m["bytes"]),
                                      m["first_verified_run"],marker])+" |")
    if rows:
        old=old.rstrip()+"\n\n## Archives vérifiées — pilote v1\n\n| DOI | Licence | Clé R2 | Octets | Run initial | Preuve SHA256 |\n|---|---|---|---:|---|---|\n"+"\n".join(rows)+"\n"
    # Count only evidence rows, not citations or prose. Scope remains this pilot.
    verified_ids=set()
    for line in old.splitlines():
        if line.startswith("|") and re.search(r"verified-v1:[0-9a-f]{64}\s*\|",line):
            doi=normalize_doi(line.split("|")[1].strip())
            if doi: verified_ids.add(doi)
    start="<!-- science-v1-counters:start -->"
    end="<!-- science-v1-counters:end -->"
    block=(start+"\n| Indicateur déterministe v1 | Valeur |\n|---|---:|\n"
           f"| DOI uniques en première colonne | {len(registry_dois(old))} |\n"
           f"| DOI avec preuve historique du pilote v1 | {len(verified_ids)} |\n"
           "| Archives globales actuelles | ND |\n| Couverture globale | ND |\n"
           +end)
    pattern=re.escape(start)+r".*?"+re.escape(end)
    if start in old:
        if len(re.findall(pattern,old,re.S))!=1: raise ValueError("counter_markers_invalid")
        return re.sub(pattern,lambda _:block,old,flags=re.S)
    return old.rstrip()+"\n\n"+block+"\n"

def fetch_registry(session,headers):
    r=session.get(GITHUB,headers=headers,timeout=15)
    r.raise_for_status()
    f=r.json()
    return f["sha"],base64.b64decode(f["content"]).decode()

def sync_registry(session,headers,manifests):
    for _ in range(3):
        blob,old=fetch_registry(session,headers)
        new=registry_append(old,manifests)
        if old==new:
            return old
        r=session.put(GITHUB,headers=headers,timeout=20,json={"sha":blob,
          "message":"chatgpt: preuves archive XML scientifique pilote v1",
          "content":base64.b64encode(new.encode()).decode()})
        if r.status_code==409:
            continue
        r.raise_for_status()
        _,confirmed=fetch_registry(session,headers)
        if any("verified-v1:"+m["sha256"] not in confirmed for m in manifests):
            raise RuntimeError("registry_write_unconfirmed")
        return confirmed
    raise RuntimeError("registry_conflict")

def pmc_record(session,doi):
    r=session.get(EPMC+"/search",params={"query":f'DOI:"{doi}" AND OPEN_ACCESS:Y',"format":"json",
                                         "resultType":"core","pageSize":5},timeout=(5,15))
    r.raise_for_status()
    for row in r.json()["resultList"]["result"]:
        if normalize_doi(row.get("doi") or "")==doi:
            if "retract" in str(row.get("pubType","")).lower():
                raise ValueError("retraction")
            pmcid=row.get("pmcid","")
            if re.fullmatch(r"PMC\d+",pmcid):
                return pmcid
    raise ValueError("no_authorized_pmc_xml")

def download(session,pmcid,budget):
    allowed=min(MAX_DOC_BYTES,budget)
    if allowed<=0:
        raise ValueError("budget_exhausted")
    data=bytearray()
    with session.get(EPMC+"/"+pmcid+"/fullTextXML",timeout=(5,20),stream=True) as r:
        r.raise_for_status()
        length=r.headers.get("Content-Length")
        if length and int(length)>allowed:
            raise ValueError("size_limit")
        for chunk in r.iter_content(32768):
            if len(data)+len(chunk)>allowed:
                raise ValueError("size_limit")
            data.extend(chunk)
    return bytes(data)

def live():
    import requests
    import boto3
    from botocore.config import Config
    required=("R2_BUCKET","R2_ACCOUNT_ID","R2_ACCESS_KEY_ID","R2_SECRET_ACCESS_KEY","CERVEAU_WRITE_TOKEN")
    if not all(os.getenv(n) for n in required):
        raise SystemExit("missing configuration (no values logged)")
    if os.getenv("SCIENCE_QUOTA_CONFIRMED")!="yes":
        raise SystemExit("quota confirmation required")
    run=os.getenv("GITHUB_RUN_ID","local")+"-"+os.getenv("GITHUB_RUN_ATTEMPT","1")
    session=requests.Session()
    headers={"Authorization":"Bearer "+os.environ["CERVEAU_WRITE_TOKEN"],"Accept":"application/vnd.github+json"}
    _,registry=fetch_registry(session,headers) # confirm before writes
    s3=boto3.client("s3",endpoint_url="https://"+os.environ["R2_ACCOUNT_ID"]+".r2.cloudflarestorage.com",
        aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"],aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"],
        region_name="auto",config=Config(connect_timeout=5,read_timeout=15,retries={"total_max_attempts":2}))
    bucket=os.environ["R2_BUCKET"]
    results=[]; blocked=[]; bytes_reserved=0; written=0; start=time.monotonic()
    # Follow-up for run 50371121144: first DOI already attempted, reserve its 2 MB
    # in the same cumulative pilot envelope rather than retry it blindly.
    skip_first=os.getenv("SCIENCE_SKIP_FIRST")=="yes"
    candidates=CANDIDATES[1:] if skip_first else CANDIDATES
    if skip_first: bytes_reserved=MAX_DOC_BYTES
    for doi in candidates[:MAX_DOCS]:
        if time.monotonic()-start>300 or bytes_reserved+MAX_DOC_BYTES>MAX_BYTES:
            blocked.append({"doi":doi,"reason":"budget_or_time"}); break
        try:
            m=existing(s3,bucket,doi)
            if m is None:
                pmcid=pmc_record(session,doi)
                bytes_reserved+=MAX_DOC_BYTES # reserve even for failed/truncated transfers
                data=download(session,pmcid,MAX_DOC_BYTES)
                m,created=archive(s3,bucket,doi,data,pmcid,run)
                written+=int(created)
            results.append(m)
            print("VERIFIED",doi,m["bytes"],m["sha256"],flush=True)
        except ValueError as e:
            blocked.append({"doi":doi,"reason":str(e)})
        except requests.HTTPError as e:
            status=e.response.status_code if e.response is not None else None
            blocked.append({"doi":doi,"reason":"public_http_"+str(status)})
            if status==429 or status is None: break
        except requests.Timeout:
            blocked.append({"doi":doi,"reason":"public_timeout"})
        except Exception as e:
            # No URL, token, or response body in public logs.
            blocked.append({"doi":doi,"reason":type(e).__name__})
            # Stop on unexpected infrastructure error; already verified results sync.
            break
        time.sleep(0.5)
    registry=sync_registry(session,headers,results)
    print(json.dumps({"schema":1,"run":run,"new_objects":written,"blocked":blocked,
                      "download_budget_reserved":bytes_reserved,**counters(registry,results)},sort_keys=True))
    if not results:
        raise SystemExit("no verified document")

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--live",action="store_true")
    parser.add_argument("--registry",help="offline Markdown input")
    args=parser.parse_args()
    if args.live:
        live()
    elif args.registry:
        with open(args.registry,encoding="utf-8") as f:
            print(json.dumps(counters(f.read(),[]),sort_keys=True))
    else:
        parser.error("choose --registry or explicitly authorized --live")

if __name__=="__main__":
    main()
