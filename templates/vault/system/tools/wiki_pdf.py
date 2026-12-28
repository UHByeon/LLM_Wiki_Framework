"""Full-page, local-only PDF extraction; no silent preview truncation."""
from __future__ import annotations
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

VERSION = "full-pdf-v1"
MAX_PAGES = 10000
MAX_TEXT_BYTES = 256 * 1024 * 1024
TIMEOUT = 90

def run(args):
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        subprocess.run(args, stdout=out, stderr=err, timeout=TIMEOUT, check=True,
                       env=__import__("os").environ | {"LC_ALL": "C"})
        out.seek(0,2)
        if out.tell()>MAX_TEXT_BYTES: raise ValueError("추출 명령 출력 한도 초과")
        out.seek(0)
        return out.read().decode("utf-8",errors="strict")

def extract_pdf(path, *, ocr=False, language="kor+eng"):
    if not re.fullmatch(r"[a-zA-Z0-9_]+(?:\+[a-zA-Z0-9_]+)*", language):
        raise ValueError("OCR 언어 형식 오류")
    if shutil.which("pdfinfo") and shutil.which("pdftotext"):
        info = run(["pdfinfo", str(path)])
        count = re.search(r"^Pages:\s+(\d+)\s*$", info, re.M)
        if not count or re.search(r"^Encrypted:\s+yes", info, re.M):
            raise ValueError("페이지 수 확인 실패 또는 암호화 PDF")
        count = int(count.group(1))
        if not 1 <= count <= MAX_PAGES:
            raise ValueError("PDF 페이지 한도 초과")
        engine = "poppler"
        def read_page(n):
            return run(["pdftotext", "-f", str(n), "-l", str(n), "-layout", str(path), "-"]).replace("\f", "")
    else:
        try:
            from pypdf import PdfReader
        except ImportError as e:
            raise ValueError("Poppler 또는 pypdf 설치가 필요합니다.") from e
        try:
            reader=PdfReader(str(path),strict=True)
            if reader.is_encrypted: raise ValueError("암호화 PDF는 허용되지 않습니다.")
            count=len(reader.pages)
        except Exception as error:
            raise ValueError("PDF 구조 파싱 실패 또는 암호화 PDF") from error
        engine = "pypdf"
        def read_page(n):
            try: return reader.pages[n-1].extract_text() or ""
            except Exception as error: raise ValueError("PDF 페이지 파싱 실패") from error
    if not 1 <= count <= MAX_PAGES:
        raise ValueError("PDF 페이지 한도 초과")
    pages = []
    parts = []
    size = 0
    if ocr and (not shutil.which("pdftoppm") or not shutil.which("tesseract")):
        raise ValueError("OCR에는 Poppler와 Tesseract가 필요합니다.")
    if ocr:
        available = set(run(["tesseract", "--list-langs"]).splitlines()[1:])
        if not set(language.split("+")) <= available:
            raise ValueError("요청한 OCR 언어 데이터가 설치되지 않았습니다.")
    with tempfile.TemporaryDirectory(prefix="wiki-pdf-") as tmp:
        started=time.monotonic()
        for n in range(1, count + 1):
            if time.monotonic()-started>1800: raise ValueError("PDF 전체 처리 시간 한도 초과")
            text = read_page(n).strip()
            state = "text"
            # OCR fallback only for pages with no extracted text. A page may contain images
            # alongside selectable text; its image text is not guaranteed to be extracted.
            if not text and ocr:
                base = str(Path(tmp) / "page")
                run(["pdftoppm", "-f", str(n), "-l", str(n), "-r", "200", "-singlefile",
                     "-png", str(path), base])
                text = run(["tesseract", base+".png", "stdout", "-l", language]).strip()
                Path(base+".png").unlink(missing_ok=True)
                state = "ocr" if text else "empty-after-ocr"
            elif not text:
                state = "no-text"
            if not text and shutil.which("pdftoppm"):
                # Certify only a completely white raster; nonwhite or unavailable remains uncertain.
                base=str(Path(tmp)/"blank")
                run(["pdftoppm","-f",str(n),"-l",str(n),"-r","72","-gray","-singlefile",str(path),base])
                pgm=Path(base+".pgm")
                data=pgm.read_bytes()
                pgm.unlink()
                header=re.match(rb"P5\s+(\d+)\s+(\d+)\s+255[\r\n]",data)
                if header and len(data)-header.end()==int(header[1])*int(header[2]) and all(v==255 for v in data[header.end():]):
                    state="blank"
            pages.append({"page": n, "status": state})
            part = f"\n\n<!-- PDF page {n} / {count} | {state} -->\n\n{text}\n"
            size += len(part.encode())
            if size > MAX_TEXT_BYTES:
                raise ValueError("전체 추출 크기 한도 초과; 불완전 자료를 게시하지 않습니다.")
            parts.append(part)
    uncertain = [p["page"] for p in pages if p["status"] in {"no-text", "empty-after-ocr"}]
    # Empty pages may be genuinely blank or image-only/unrecognized. Never claim text completeness.
    result = {"engine": engine, "extractor": VERSION, "pages_total": count,
              "pages_processed": len(pages), "pages": pages, "uncertain_pages": uncertain,
              "status": "needs-page-review" if uncertain else "all-pages-text",
              "ocr": ocr, "ocr_language": language if ocr else None}
    return "".join(parts).lstrip(), result
