"""Small PDF follow-up to the verified XML pilot. No paywalls, paid API or LLM."""
import io
import json
import os
import re
import time
from urllib.parse import quote, urlsplit
import science_verified_archive as core

# Existing panel DOI, four distinct XML failures only; no new bibliography.
PDF_CANDIDATES = {
    "10.1038/s41598-021-93874-6": "https://www.nature.com/articles/s41598-021-93874-6.pdf",
    "10.3389/faquc.2026.1835152": "https://www.frontiersin.org/journals/aquaculture/articles/10.3389/faquc.2026.1835152/pdf",
    "10.3389/fmars.2023.1094247": "https://www.frontiersin.org/journals/marine-science/articles/10.3389/fmars.2023.1094247/pdf",
    "10.3390/fishes8040212": "https://www.mdpi.com/2410-3888/8/4/212/pdf",
}
CONTROL="10.3390/microorganisms8010117"
# Both completed pilots reserved the full authorized 20 MB (8 + 12).
# Do not restart until a new explicitly approved budget is recorded.
PRIOR_RESERVED_BYTES=20_000_000
MAX_ATTEMPTS=max(0,(core.MAX_BYTES-PRIOR_RESERVED_BYTES)//core.MAX_DOC_BYTES)
ALLOWED_HOSTS=("nature.com","frontiersin.org","mdpi.com","springer.com",
               "springernature.com","pmc.ncbi.nlm.nih.gov","europepmc.org",
               "ebi.ac.uk","nva.sikt.no","sikt.no","biorxiv.org",
               "plos.org","ars.usda.gov","usda.gov")
BY4="https://creativecommons.org/licenses/by/4.0/"

def allowed_url(url):
    try:
        p=urlsplit(url)
        h=p.hostname or ""
        return p.scheme=="https" and not p.username and not p.password and p.port in (None,443) and any(h==x or h.endswith("."+x) for x in ALLOWED_HOSTS)
    except ValueError:
        return False

def check_pdf(data,doi):
    from pypdf import PdfReader
    if not data.startswith(b"%PDF-") or len(data)>core.MAX_DOC_BYTES:
        raise ValueError("not_bounded_pdf")
    reader=PdfReader(io.BytesIO(data),strict=False)
    if reader.is_encrypted or len(reader.pages)<2 or len(reader.pages)>200:
        raise ValueError("unreadable_or_short_pdf")
    first=" ".join((p.extract_text() or "") for p in reader.pages[:2])
    last=" ".join((p.extract_text() or "") for p in reader.pages[-2:])
    first=re.sub(r"\s+"," ",first.lower())
    evidence=re.sub(r"\s+"," ",first+" "+last.lower())
    if not re.search(re.escape(doi.lower())+r"(?![a-z0-9/._-])",first):
        raise ValueError("doi_mismatch")
    if re.search(r"(?:retraction notice|notice of retraction|expression of concern|this article has been retracted)",first):
        raise ValueError("excluded_article_type")
    if re.search(r"creativecommons\.org/licenses/by-(?:nc|nd|sa)|creative commons attribution[- ](?:noncommercial|no.?derivatives|share.?alike)",evidence):
        raise ValueError("license_conflict")
    if not re.search(r"creativecommons\.org/\s*licenses/\s*by/\s*4\.0|creative commons attribution 4\.0 international",evidence):
        raise ValueError("license_unconfirmed")
    return BY4

def resolver(session,doi,email):
    if not email: return []
    r=session.get("https://api.unpaywall.org/v2/"+quote(doi,safe="/"),params={"email":email},timeout=(5,15))
    r.raise_for_status()
    item=r.json()
    if core.normalize_doi(item.get("doi",""))!=doi or item.get("is_oa") is not True:
        return []
    locs=[item.get("best_oa_location") or {}]+item.get("oa_locations",[])
    result=[]
    for loc in locs:
        url=loc.get("url_for_pdf") or ""
        if loc.get("license")=="cc-by" and allowed_url(url) and url not in result:
            result.append(url)
    return result

def download(session,url):
    for _ in range(4):
        if not allowed_url(url): raise ValueError("unapproved_pdf_host")
        with session.get(url,stream=True,allow_redirects=False,timeout=(5,20)) as r:
            if r.is_redirect:
                from urllib.parse import urljoin
                url=urljoin(url,r.headers["Location"])
                continue
            r.raise_for_status()
            if r.headers.get("Content-Length") and int(r.headers["Content-Length"])>core.MAX_DOC_BYTES:
                raise ValueError("size_limit")
            data=bytearray()
            for chunk in r.iter_content(32768):
                if len(data)+len(chunk)>core.MAX_DOC_BYTES: raise ValueError("size_limit")
                data.extend(chunk)
            return bytes(data),url
    raise ValueError("redirect_limit")

def archive_pdf(s3,bucket,doi,data,url,run):
    lic=check_pdf(data,doi)
    digest=core.sha(data)
    key=core.base_key(doi)+"/"+digest+".pdf"
    created=core.ensure_object(s3,bucket,key,data)
    m={"schema":1,"doi":doi,"format":"PDF","license":lic,"license_evidence":"CC BY 4.0 in PDF text (first/last pages)","key":key,"sha256":digest,"bytes":len(data),"verified":True,"first_verified_run":run,"source":url,"scientific_validation":None}
    core.ensure_object(s3,bucket,core.base_key(doi)+"/manifest.json",json.dumps(m,sort_keys=True).encode())
    return m,created

def count_pdf_records(records):
    """Only verified PDF manifests count as verified PDF; XML remains valid full text."""
    return len({m["doi"] for m in records if m.get("verified") is True and m.get("format")=="PDF"})


def http_action(status):
    if status in (429, None): return "stop_pass"
    if status == 403: return "stop_doi"
    return "continue"


def live():
    if MAX_ATTEMPTS <= 0:
        raise SystemExit("pilot budget exhausted; explicit new authorization required")
    import requests
    import boto3
    from botocore.config import Config
    required=("R2_BUCKET","R2_ACCOUNT_ID","R2_ACCESS_KEY_ID","R2_SECRET_ACCESS_KEY","CERVEAU_WRITE_TOKEN")
    if os.getenv("SCIENCE_QUOTA_CONFIRMED")!="yes" or not all(os.getenv(n) for n in required):
        raise SystemExit("quota/configuration unavailable")
    run=os.getenv("GITHUB_RUN_ID","local")+"-"+os.getenv("GITHUB_RUN_ATTEMPT","1")
    sess=requests.Session()
    headers={"Authorization":"Bearer "+os.environ["CERVEAU_WRITE_TOKEN"],"Accept":"application/vnd.github+json"}
    _,registry=core.fetch_registry(sess,headers)
    s3=boto3.client("s3",endpoint_url="https://"+os.environ["R2_ACCOUNT_ID"]+".r2.cloudflarestorage.com",aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"],aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"],region_name="auto",config=Config(connect_timeout=5,read_timeout=15,retries={"total_max_attempts":2}))
    bucket=os.environ["R2_BUCKET"]
    control=core.existing(s3,bucket,CONTROL)
    if control is None or control.get("format") != "JATS XML": raise SystemExit("existing XML control missing")
    print("CONTROL_REVERIFIED",CONTROL,control["sha256"],flush=True)
    attempts=0; results=[]; blocked=[]; new=0; start=time.monotonic()
    stop=False
    for doi,direct in PDF_CANDIDATES.items():
        if attempts>=MAX_ATTEMPTS or time.monotonic()-start>250 or stop: break
        old=core.existing(s3,bucket,doi)
        if old:
            results.append(old); continue
        urls=[direct]
        try:
            urls+= [u for u in resolver(sess,doi,os.getenv("SCIENCE_CONTACT_EMAIL")) if u!=direct][:1]
        except requests.RequestException:
            blocked.append({"doi":doi,"stage":"resolver","reason":"resolver_unavailable"})
        for url in urls:
            if attempts>=MAX_ATTEMPTS or time.monotonic()-start>250: break
            attempts+=1
            try:
                data,final_url=download(sess,url)
                record,created=archive_pdf(s3,bucket,doi,data,final_url,run)
                results.append(record); new+=int(created)
                print("PDF_VERIFIED",doi,record["bytes"],record["sha256"],flush=True)
                break
            except requests.HTTPError as e:
                status=e.response.status_code if e.response is not None else None
                blocked.append({"doi":doi,"stage":"pdf","reason":"http_"+str(status)})
                action=http_action(status)
                if action=="stop_pass": stop=True; break
                if action=="stop_doi": break
            except requests.Timeout:
                blocked.append({"doi":doi,"stage":"pdf","reason":"timeout"})
            except ValueError as e:
                blocked.append({"doi":doi,"stage":"pdf","reason":str(e)})
            except Exception as e:
                blocked.append({"doi":doi,"stage":"pdf","reason":type(e).__name__})
                stop=True; break
        time.sleep(.5)
    registry=core.sync_registry(sess,headers,results+[control])
    print(json.dumps({"run":run,"control_reverified":True,"new_pdf":new,"pdf_verified":count_pdf_records(results),"fulltext_verified":len({m["doi"] for m in results if m.get("verified") is True}),
        "attempts":attempts,"reserved_bytes":attempts*core.MAX_DOC_BYTES,
        "prior_reserved_bytes":PRIOR_RESERVED_BYTES,"blocked":blocked,
        **core.counters(registry,results+[control])},sort_keys=True))
    if not count_pdf_records(results): raise SystemExit("no verified eligible PDF")

if __name__=="__main__":
    live()
