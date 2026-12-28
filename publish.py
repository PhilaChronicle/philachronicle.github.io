"""Build only public, watermarked archive assets; never copy the private manifest."""
import hashlib, io, json, os, re, shutil, sys
from pathlib import Path
from urllib.parse import urlsplit
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / ".processed-cache"
OUT = ROOT / "public"
MAX_BYTES = 30 * 1024 * 1024
Image.MAX_IMAGE_PIXELS = 60_000_000
WATERMARK = ROOT / "watermark.png"
PIPELINE = "phila53-v1"

def digest(data):
    return hashlib.sha256(data).hexdigest()

def read_json(data):
    return json.loads(data)

def public_url(value):
    try:
        u = urlsplit(value)
        if u.scheme in ("https", "http") and u.hostname and not u.username and not u.password:
            if u.hostname.lower() not in ("drive.google.com","docs.google.com","script.google.com","script.googleusercontent.com") and not u.hostname.lower().endswith(".googleusercontent.com"):
                return value
    except (ValueError, TypeError):
        pass
    return ""

def safe_json(data):
    return json.dumps(data,ensure_ascii=False,separators=(",",":")).replace("<","\\u003c").replace(">","\\u003e").replace("&","\\u0026").replace("\u2028","\\u2028").replace("\u2029","\\u2029")

def session_fetcher():
    from google.oauth2 import service_account
    from google.auth.transport.requests import AuthorizedSession
    creds = service_account.Credentials.from_service_account_info(json.loads(os.environ["DRIVE_SERVICE_ACCOUNT_JSON"]), scopes=["https://www.googleapis.com/auth/drive.readonly"])
    session = AuthorizedSession(creds)
    def fetch(file_id):
        if not re.fullmatch(r"[A-Za-z0-9_-]{10,200}",file_id):
            raise ValueError("Invalid private file reference")
        try:
            with session.get("https://www.googleapis.com/drive/v3/files/"+file_id,params={"alt":"media","supportsAllDrives":"true"},timeout=(10,90),stream=True) as response:
                response.raise_for_status()
                buf=bytearray()
                for chunk in response.iter_content(65536):
                    buf.extend(chunk)
                    if len(buf)>MAX_BYTES: raise ValueError("Source exceeds 30 MB")
                return bytes(buf)
        except Exception:
            raise RuntimeError("Unable to read an approved private source file. Check permissions, size or connection.") from None
    return fetch

def render_watermarked(raw, target, watermark, limit, quality):
    # EXIF orientation is applied; saving a fresh image strips original metadata.
    with Image.open(io.BytesIO(raw)) as input_image:
        im=ImageOps.exif_transpose(input_image).convert("RGBA")
    im.thumbnail((limit,limit),Image.Resampling.LANCZOS)
    bg=Image.new("RGBA",im.size,"white")
    bg.alpha_composite(im)
    mark=watermark.copy()
    mark.thumbnail((max(1,int(bg.width*.58)),max(1,int(bg.height*.45))),Image.Resampling.LANCZOS)
    # Use the approved watermark, centrally placed on every display rendition.
    bg.alpha_composite(mark,((bg.width-mark.width)//2,(bg.height-mark.height)//2))
    bg.convert("RGB").save(target,format="WEBP",quality=quality,method=5)

def render_pdf_copy(raw, target, watermark):
    import fitz
    with fitz.open(stream=raw,filetype="pdf") as src, fitz.open() as out:
        if src.needs_pass or not 1<=len(src)<=60:
            raise ValueError("PDF must be unlocked and 1–60 pages")
        for page in src:
            rect=page.rect
            scale=min(2.25,1800/max(rect.width,rect.height))
            pix=page.get_pixmap(matrix=fitz.Matrix(scale,scale),colorspace=fitz.csRGB,alpha=False)
            im=Image.frombytes("RGB",(pix.width,pix.height),pix.samples).convert("RGBA")
            mark=watermark.copy()
            mark.thumbnail((max(1,int(im.width*.55)),max(1,int(im.height*.35))),Image.Resampling.LANCZOS)
            im.alpha_composite(mark,((im.width-mark.width)//2,(im.height-mark.height)//2))
            buf=io.BytesIO();im.convert("RGB").save(buf,format="JPEG",quality=88,optimize=True)
            dest=out.new_page(width=rect.width,height=rect.height)
            dest.insert_image(dest.rect,stream=buf.getvalue())
        out.set_metadata({"title":"PhilaChronicle reference document","creator":"PhilaChronicle"})
        out.save(str(target),garbage=4,deflate=True)
    if target.stat().st_size>MAX_BYTES:
        target.unlink()
        raise ValueError("Watermarked PDF copy exceeds 30 MB")

def build(manifest, fetch):
    if manifest.get("version") != 1 or not isinstance(manifest.get("records"),list) or not isinstance(manifest.get("sections"),list):
        raise ValueError("Unexpected publishing manifest format")
    if not manifest["records"]:
        raise ValueError("Empty archive; refusing to replace the existing public site")
    if OUT.exists(): shutil.rmtree(OUT)
    OUT.mkdir()
    shutil.copytree(ROOT/"site-assets",OUT/"assets")
    (OUT/"images").mkdir()
    (OUT/"documents").mkdir()
    CACHE.mkdir(exist_ok=True)
    watermark=Image.open(WATERMARK).convert("RGBA")
    watermark=watermark.crop(watermark.getbbox())
    mark_hash=digest(WATERMARK.read_bytes())
    used=set()
    def publish_images(refs):
        published=[]
        thumbs=[]
        for ref in refs:
            if not isinstance(ref,dict) or not ref.get("id") or not ref.get("modified"):
                raise ValueError("Invalid approved image reference")
            if int(ref.get("size",0))>MAX_BYTES: raise ValueError("Approved image exceeds 30 MB")
            key=digest(json.dumps([PIPELINE,mark_hash,ref["id"],ref["modified"],ref.get("size")],separators=(",",":")).encode())[:32]
            full=key+".webp"; thumb=key+"-thumb.webp"
            if not all((CACHE/n).is_file() for n in (full,thumb)):
                raw=fetch(ref["id"])
                if len(raw)>MAX_BYTES: raise ValueError("Approved image exceeds 30 MB")
                for n,limit,q in [(full,1600,82),(thumb,440,76)]:
                    temp=CACHE/(n+".tmp")
                    render_watermarked(raw,temp,watermark,limit,q)
                    temp.replace(CACHE/n)
                del raw
            for n in (full,thumb):
                if n not in used: shutil.copyfile(CACHE/n,OUT/"images"/n); used.add(n)
            published.append("images/"+full); thumbs.append("images/"+thumb)
        return published,thumbs
    def publish_pdfs(refs):
        published=[]
        for ref in refs:
            if not ref.get("id") or not ref.get("modified") or int(ref.get("size",0))>MAX_BYTES:
                raise ValueError("Invalid or oversized approved PDF")
            key=digest(json.dumps([PIPELINE,mark_hash,"pdf",ref["id"],ref["modified"],ref.get("size")],separators=(",",":")).encode())[:32]
            name=key+".pdf"
            if not (CACHE/name).is_file():
                raw=fetch(ref["id"])
                if len(raw)>MAX_BYTES: raise ValueError("Approved PDF exceeds 30 MB")
                temp=CACHE/(key+".tmp.pdf")
                render_pdf_copy(raw,temp,watermark)
                temp.replace(CACHE/name)
            if name not in used:
                shutil.copyfile(CACHE/name,OUT/"documents"/name);used.add(name)
            published.append({"title":str(ref.get("name","Reference document")).removesuffix(".pdf"),"url":"documents/"+name})
        return published
    category_content=[]
    allowed_categories={"about-cancellations":"About","how-to-collect":"How to Collect","news-resources":"News & Resources"}
    for cat in manifest.get("categoryContent",[]):
        key=cat.get("key")
        if key not in allowed_categories: continue
        entries=[]
        for x in cat.get("entries",[]):
            entry={k:str(x.get(k,"")) for k in ("heading","date","content")}
            entry["order"]=float(x["order"]);entry["url"]=public_url(x.get("url",""))
            full,thumbs=publish_images(x.get("privateImages",[]))
            entry["images"]=full;entry["thumbs"]=thumbs
            entry["pdfs"]=publish_pdfs(x.get("privatePdfs",[]))
            if entry["heading"]:entries.append(entry)
        if entries:category_content.append({"key":key,"name":allowed_categories[key],"entries":entries})
    records=[]
    for r in manifest["records"]:
        rec={k:str(r.get(k,"")) for k in ("date","title","office","pin","circle")}
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}",rec["date"]) or not rec["title"] or not rec["office"]:
            raise ValueError("Invalid eligible archive record")
        if rec["pin"] and not re.fullmatch(r"\d{6}",rec["pin"]): raise ValueError("Invalid postal PIN")
        full,thumbs=publish_images(r.get("privateImages",[]))
        rec["imageMatched"]=bool(full)
        if full: rec["images"]=full; rec["thumb"]=thumbs[0]
        records.append(rec)
    sections=[]
    for s in manifest["sections"]:
        sec={k:str(s.get(k,"")) for k in ("heading","content","caption","type")}
        sec["order"]=float(s["order"]); sec["url"]=public_url(s.get("url",""))
        full,thumbs=publish_images(s.get("privateImages",[]))
        sec["imageCount"]=len(full)
        if full: sec["images"]=full
        sections.append(sec)
    menu=[{k:m[k] for k in ("order","name","type","layout","page")} for m in manifest["menu"] if m.get("page") in ("special-cancellations","about")]
    if not menu: raise ValueError("No supported public menu items")
    settings={p:{"text":str(manifest.get("settings",{}).get(p,{}).get("text","")),"visible":manifest.get("settings",{}).get(p,{}).get("visible") is True} for p in ("left","centre","right")}
    years={}
    for r in records: years[r["date"][:4]]=years.get(r["date"][:4],0)+1
    stats={"total":len(records),"circles":len({r["circle"].casefold() for r in records if r["circle"]}),"offices":len({(r["office"].casefold(),r["pin"],r["circle"].casefold()) for r in records}),"matchedImages":sum(bool(r.get("images")) for r in records),"publishedImages":sum(bool(r.get("images")) for r in records),"yearCounts":years,"period":[min(r["date"] for r in records),max(r["date"] for r in records)]}
    payload={"version":5.3,"categoryContent":category_content,"updatedAt":str(manifest["updatedAt"]),"menu":menu,"settings":settings,"sections":sections,"records":records,"stats":stats}
    template=(ROOT/"index.template.html").read_text(encoding="utf-8")
    assert template.count("/*PHILA_PAYLOAD*/")==1
    page=template.replace("/*PHILA_PAYLOAD*/",safe_json(payload),1)
    (OUT/"index.html").write_text(page,encoding="utf-8")
    (OUT/".nojekyll").touch()
    # Only generated, watermarked files are deployable. No credentials, raw images,
    # private identifiers or the source manifest are written into public/.
    for f in CACHE.iterdir():
        if f.is_file() and f.name not in used: f.unlink()
    print(f"Public build: {len(records)} records, {stats['publishedImages']} cancellations with images, {len(used)} processed image/document assets.")

if __name__=="__main__":
    fetch=session_fetcher()
    manifest=read_json(fetch(os.environ["DRIVE_MANIFEST_ID"]))
    build(manifest,fetch)
