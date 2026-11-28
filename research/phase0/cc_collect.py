"""Collect Baldor motor datasheets (and spec pages for answer keys) from Common Crawl.

Common Crawl is the public web archive (commoncrawl.org); its terms allow reuse. Nothing here touches
baldor.com: we read Common Crawl's index and pull archived copies from data.commoncrawl.org.

Usage (PowerShell, in this folder):
  python cc_collect.py index  [N]   # list archived infopacket PDFs + catalog pages in the newest N crawls (default 30)
  python cc_collect.py fetch        # download each unique motor's newest archived PDF (+ its catalog page)
  python cc_collect.py stats        # counts so far (free)
Resumable: re-run any step and it skips what's already done.
"""
import gzip, io, json, re, sys, time, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import requests

HERE = Path(__file__).parent
OUT = HERE / "cc"; PDF = OUT / "pdf"; HTML = OUT / "catalog_html"; IDX = OUT / "index"
for d in (OUT, PDF, HTML, IDX): d.mkdir(parents=True, exist_ok=True)
INDEX_HOST = "https://index.commoncrawl.org"
DATA_HOST = "https://data.commoncrawl.org"
UA = {"User-Agent": "DatasheetBacklog-research/0.1 (Muse Ember hackathon; github.com/Bhargavi2212)"}
S = requests.Session(); S.headers.update(UA)
LOG = OUT / "progress.log"

def log(msg):
    """Print AND append to cc/progress.log so progress can be checked from outside the terminal."""
    line = f"{time.strftime('%H:%M:%S')} {msg}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f: f.write(line + "\n")

def get(url, tries=6, **kw):
    """Polite GET: backs off on 503/504/429 (the CC index is shared and often busy)."""
    for t in range(tries):
        try:
            r = S.get(url, timeout=60, **kw)
            if r.status_code in (429, 500, 502, 503, 504):
                wait = 10 * (t + 1); log(f"    {r.status_code} on {url[:90]} - waiting {wait}s"); time.sleep(wait); continue
            return r
        except requests.RequestException as e:
            wait = 10 * (t + 1); log(f"    {type(e).__name__} on {url[:90]} - waiting {wait}s"); time.sleep(wait)
    return None

def crawls(n):
    r = get(f"{INDEX_HOST}/collinfo.json")
    return [c["id"] for c in r.json()][:n]

def query(crawl, url_pattern, tag):
    """All index rows for one URL pattern in one crawl, page by page. Cached to cc/index/."""
    cache = IDX / f"{crawl}__{tag}.jsonl"
    if cache.exists(): return [json.loads(l) for l in cache.read_text().splitlines() if l.strip()]
    base = f"{INDEX_HOST}/{crawl}-index?url={url_pattern}&output=json"
    r = get(base + "&showNumPages=true")
    if r is None or r.status_code == 404: cache.write_text(""); return []
    try: pages = json.loads(r.text.strip().splitlines()[0]).get("pages", 1)
    except Exception: pages = 1
    rows = []
    log(f"  {crawl} {tag}: {pages} index page(s)")
    for p in range(pages):
        r = get(f"{base}&page={p}&fl=url,status,mime-detected,filename,offset,length,timestamp")
        if r is None: log(f"    gave up on page {p}"); continue
        if r.status_code == 404: break
        for l in r.text.splitlines():
            try: rows.append(json.loads(l))
            except Exception: pass
        time.sleep(2)
    cache.write_text("\n".join(json.dumps(x) for x in rows))
    return rows

def index(n=30):
    log(f"index: starting, newest {n} crawls")
    for c in crawls(n):
        log(f"{c}:")
        pdf = [x for x in query(c, "www.baldor.com/api/products/*", "products")
               if x.get("status") == "200" and x["url"].rstrip("/").endswith("/infopacket")]
        cat = [x for x in query(c, "www.baldor.com/catalog/*", "catalog") if x.get("status") == "200"]
        log(f"  infopacket PDFs: {len(pdf)}   catalog pages: {len(cat)}")
        time.sleep(3)
    stats()

def best_rows():
    """Newest archived capture per motor code, for PDFs and for catalog pages."""
    pdfs, cats = {}, {}
    for f in IDX.glob("*__products.jsonl"):
        for l in f.read_text().splitlines():
            x = json.loads(l)
            m = re.search(r"/api/products/([^/?#]+)/infopacket$", x["url"].rstrip("/"))
            if m and x.get("status") == "200" and (m[1] not in pdfs or x["timestamp"] > pdfs[m[1]]["timestamp"]):
                pdfs[m[1]] = x
    for f in IDX.glob("*__catalog.jsonl"):
        for l in f.read_text().splitlines():
            x = json.loads(l)
            m = re.search(r"/catalog/([A-Za-z0-9][^/?#]*)$", x["url"])
            if m and x.get("status") == "200" and (m[1] not in cats or x["timestamp"] > cats[m[1]]["timestamp"]):
                cats[m[1]] = x
    return pdfs, cats

def warc_body(row):
    """Fetch one archived record by byte range and return (http_body, truncated?)."""
    start = int(row["offset"]); end = start + int(row["length"]) - 1
    r = get(f"{DATA_HOST}/{row['filename']}", headers={"Range": f"bytes={start}-{end}"})
    if r is None or r.status_code not in (200, 206): return None, None
    raw = gzip.GzipFile(fileobj=io.BytesIO(r.content)).read()
    warc_head, _, rest = raw.partition(b"\r\n\r\n")
    truncated = b"WARC-Truncated" in warc_head
    _, _, body = rest.partition(b"\r\n\r\n")           # strip the archived HTTP headers
    return body, truncated

lock = threading.Lock(); counts = {"pdf_ok": 0, "pdf_truncated": 0, "pdf_bad": 0, "html_ok": 0}

def fetch_pdf(code, row):
    dest = PDF / f"{code}.pdf"
    if dest.exists(): return
    body, trunc = warc_body(row)
    with lock:
        if body is None or not body.startswith(b"%PDF"): counts["pdf_bad"] += 1; return
        if trunc or b"%%EOF" not in body[-2048:]: counts["pdf_truncated"] += 1; return   # CC cuts files at 1 MB
        dest.write_bytes(body); counts["pdf_ok"] += 1
        if counts["pdf_ok"] % 25 == 0: log(f"  fetched {counts['pdf_ok']} PDFs  {counts}")

def fetch_html(code, row):
    dest = HTML / f"{code}.html"
    if dest.exists(): return
    body, _ = warc_body(row)
    if body and b"<html" in body[:5000].lower():
        dest.write_bytes(body)
        with lock: counts["html_ok"] += 1

def fetch():
    pdfs, cats = best_rows()
    log(f"fetch: unique motors with an archived PDF: {len(pdfs)}; with a catalog page: {len(cats)}; both: {len(set(pdfs) & set(cats))}")
    with ThreadPoolExecutor(max_workers=4) as ex:      # 4 at a time: polite to the public archive
        for code, row in pdfs.items(): ex.submit(fetch_pdf, code, row)
        # Archived catalog pages turned out to hold only the one-line description (specs are loaded by
        # JavaScript), so they're not used as answer keys; keys come from Baldor product data via the browser.
    log(f"fetch done {counts}"); stats()

def stats():
    pdfs, cats = best_rows()
    print(f"\nindexed: {len(pdfs)} motors with PDFs, {len(cats)} with catalog pages, {len(set(pdfs) & set(cats))} with both")
    print(f"on disk: {len(list(PDF.glob('*.pdf')))} PDFs in cc\\pdf, {len(list(HTML.glob('*.html')))} catalog pages in cc\\catalog_html")

def siemens(n=12):
    """Probe: Siemens per-product datasheets (docuservice) in recent crawls; counts induction motors by code."""
    import collections
    kinds = collections.Counter(); codes = {}
    for c in crawls(n):
        rows = [x for x in query(c, "mall.industry.siemens.com/spice/docuservice/*", "siemens") if x.get("status") == "200"]
        for x in rows:
            m = re.search(r"docu\.mlfb=([0-9A-Z]{4}[0-9A-Z-]+)", x["url"])
            if not m: continue
            code = m[1]; fam = code[:4]
            kind = ("IEC induction motor" if fam in ("1LE1", "1LE5", "1LA7", "1LA9", "1LE0", "1PC1", "1MB1", "1LA5", "1LA6") else
                    "NEMA motor" if fam.startswith("1LE2") or fam.startswith("1LA2") or fam.startswith("1PH") else
                    "servo motor" if fam.startswith("1FK") or fam.startswith("1FT") or fam.startswith("1FG") else
                    "drive" if fam.startswith("6S") else "other")
            if code not in codes: codes[code] = (kind, x); kinds[kind] += 1
        log(f"  {c}: {len(rows)} docuservice rows; unique so far {dict(kinds)}")
        time.sleep(3)
    with open(OUT / "siemens_candidates.jsonl", "w") as f:
        for code, (kind, x) in codes.items(): f.write(json.dumps({"code": code, "kind": kind, **x}) + "\n")
    log(f"siemens probe done: {dict(kinds)} -> cc/siemens_candidates.jsonl")

PROBE_SITES = {   # site prefix (Common Crawl index supports prefix/domain queries only)
    "AutomationDirect": "*.automationdirect.com",
    "WorldWide Electric": "*.worldwideelectric.net",
    "WEG (static)": "static.weg.net/*",
    "WEG (www)": "www.weg.net/catalog/*",
    "TECO-Westinghouse": "*.tecowestinghouse.com",
    "Toshiba TIC": "www.toshiba.com/tic/*",
    "Nidec US Motors": "acim.nidec.com/motors/*",
    "Regal Rexnord": "*.regalrexnord.com",
    "Marathon (legacy)": "*.marathonelectric.com",
    "Leeson (legacy)": "*.leeson.com",
    "Hyundai motors": "*.hyundai-electric.com",
    "Lafert": "*.lafert.com",
    "Brook Crompton": "*.brookcrompton.com",
    "Dayton/Grainger": "static.grainger.com/*",
}
DS = re.compile(r"data.?sheet|datasheet|spec|submittal|_tech|motor.?data|catalog.?page|cut.?sheet", re.I)

def probe(n=3):
    """For each candidate site: how many archived PDFs, how many look like datasheets, and example URLs."""
    import collections
    results = {}
    for name, pat in PROBE_SITES.items():
        pdfs, ds, ex = set(), set(), []
        for c in crawls(n):
            rows = query(c, pat, "probe_" + re.sub(r"\W+", "_", name))
            for x in rows:
                if x.get("status") != "200" or x.get("mime-detected") != "application/pdf": continue
                u = x["url"].split("?")[0]; pdfs.add(u)
                if DS.search(u): ds.add(u); ex.append(u) if len(ex) < 4 else None
            time.sleep(2)
        results[name] = (len(pdfs), len(ds), ex)
        log(f"PROBE {name:20s} PDFs={len(pdfs):6d}  datasheet-like={len(ds):6d}  e.g. {ex[:2]}")
    with open(OUT / "probe_results.json", "w") as f: json.dump(results, f, indent=1)
    log("probe done -> cc/probe_results.json")

EXTRA = {   # vendor -> exact folder prefixes that hold single-motor sheets (found by `probe`)
    "TECO": ["buy.tecowestinghouse.com/EcommerceFiles/submittals/*", "buy.tecowestinghouse.com/EcommerceFiles/Performance/*"],
    "IronHorse": ["cdn.automationdirect.com/static/manuals/ironhorsemanual/ironhorsedatapacks/*"],
    "Marathon (AD)": ["cdn.automationdirect.com/static/specs/cutsheet/*"],
    "WEG (AD)": ["cdn.automationdirect.com/static/manuals/wegmotors/*"],
    "Toshiba (AD)": ["cdn.automationdirect.com/static/manuals/toshibamotors/*"],
}

def extra(n=30):
    """Index + fetch the cross-vendor motor sheets into cc/extra/<vendor>/ (newest capture per URL)."""
    best = {}
    for vendor, pats in EXTRA.items():
        for pat in pats:
            tag = "extra_" + re.sub(r"\W+", "_", pat)[:60]
            for c in crawls(n):
                for x in query(c, pat, tag):
                    if x.get("status") != "200" or x.get("mime-detected") != "application/pdf": continue
                    u = x["url"].split("?")[0]
                    if u not in best or x["timestamp"] > best[u][1]["timestamp"]: best[u] = (vendor, x)
                time.sleep(2)
            log(f"EXTRA {vendor:14s} {pat[:60]:60s} unique so far {sum(1 for v in best.values() if v[0] == vendor)}")
    ok = trunc = 0
    for u, (vendor, x) in best.items():
        d = OUT / "extra" / re.sub(r"\W+", "_", vendor); d.mkdir(parents=True, exist_ok=True)
        dest = d / u.rsplit("/", 1)[-1]
        if dest.exists(): continue
        body, t = warc_body(x)
        if not body or not body.startswith(b"%PDF"): continue
        if t or b"%%EOF" not in body[-2048:]: trunc += 1; continue
        dest.write_bytes(body); ok += 1
    import collections
    log(f"extra done: fetched {ok}, truncated {trunc}; per vendor {dict(collections.Counter(v for v, _ in best.values()))}")

if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "stats"
    if cmd == "index": index(int(sys.argv[2]) if len(sys.argv) > 2 else 30)
    elif cmd == "fetch": fetch()
    elif cmd == "extra": extra(int(sys.argv[2]) if len(sys.argv) > 2 else 30)
    elif cmd == "probe": probe(int(sys.argv[2]) if len(sys.argv) > 2 else 3)
    elif cmd == "siemens": siemens(int(sys.argv[2]) if len(sys.argv) > 2 else 12)
    else: stats()
