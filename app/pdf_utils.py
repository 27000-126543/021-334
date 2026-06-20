import os
import fitz
from typing import List, Tuple, Optional
from PIL import Image
import io
import hashlib
from collections import defaultdict

SIGNATURE_KEYWORDS = [
    "签字", "签名", "盖章", "公章", "签名栏", "签字栏", "负责人",
    "项目经理", "总监理工程师", "专业监理工程师", "施工单位",
    "监理单位", "建设单位", "设计单位", "勘察单位"
]


def get_pdf_page_count(file_path: str) -> int:
    try:
        doc = fitz.open(file_path)
        page_count = doc.page_count
        doc.close()
        return page_count
    except Exception:
        return 0


def get_image_page_count(file_path: str) -> int:
    try:
        img = Image.open(file_path)
        return getattr(img, "n_frames", 1) if img else 0
    except Exception:
        return 1


def get_page_count(file_path: str) -> int:
    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".pdf":
        return get_pdf_page_count(file_path)
    elif ext in [".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".tif"]:
        return get_image_page_count(file_path)
    elif ext in [".doc", ".docx"]:
        try:
            from docx import Document
            doc = Document(file_path)
            return max(1, len(doc.paragraphs) // 50 + 1)
        except Exception:
            return 1
    elif ext in [".xls", ".xlsx"]:
        try:
            import openpyxl
            wb = openpyxl.load_workbook(file_path, read_only=True)
            return len(wb.sheetnames)
        except Exception:
            return 1
    return 1


def check_duplicates(files) -> dict:
    hash_map = defaultdict(list)
    for f in files:
        if f.file_hash:
            hash_map[f.file_hash].append(f.file_path)
    return {h: paths for h, paths in hash_map.items() if len(paths) > 1}


def detect_signature_pages(file_path: str) -> Tuple[List[int], List[int]]:
    signature_pages = []
    missing_pages = []
    ext = os.path.splitext(file_path)[1].lower()
    if ext != ".pdf":
        return signature_pages, missing_pages
    try:
        doc = fitz.open(file_path)
        for page_num in range(doc.page_count):
            page = doc[page_num]
            text = page.get_text()
            has_signature_keyword = any(kw in text for kw in SIGNATURE_KEYWORDS)
            if has_signature_keyword:
                signature_pages.append(page_num + 1)
        doc.close()
    except Exception:
        pass
    return signature_pages, missing_pages


def check_missing_signatures(file_path: str, signature_pages: List[int]) -> List[int]:
    ext = os.path.splitext(file_path)[1].lower()
    if ext != ".pdf":
        return []
    try:
        doc = fitz.open(file_path)
        total_pages = doc.page_count
        doc.close()
        missing = []
        filename = os.path.basename(file_path).lower()
        likely_needs_signature = any(
            kw in filename for kw in [
                "报审", "报验", "验收", "报验", "报审", "记录", "签证"
            ]
        )
        if likely_needs_signature and total_pages > 0:
            last_page = total_pages
            if last_page not in signature_pages:
                missing.append(last_page)
        return missing
    except Exception:
        return []


def get_page_image(file_path: str, page_number: int, zoom: float = 1.0) -> Optional[bytes]:
    ext = os.path.splitext(file_path)[1].lower()
    try:
        if ext == ".pdf":
            doc = fitz.open(file_path)
            if 0 <= page_number < doc.page_count:
                page = doc[page_number]
                mat = fitz.Matrix(zoom, zoom)
                pix = page.get_pixmap(matrix=mat)
                img_data = pix.tobytes("png")
                doc.close()
                return img_data
            doc.close()
        elif ext in [".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".tif"]:
            with open(file_path, "rb") as f:
                return f.read()
    except Exception:
        pass
    return None


def analyze_pdf_content(file_path: str) -> dict:
    result = {
        "page_count": 0,
        "signature_pages": [],
        "missing_signature_pages": [],
        "text_pages": [],
    }
    ext = os.path.splitext(file_path)[1].lower()
    if ext != ".pdf":
        return result
    try:
        doc = fitz.open(file_path)
        result["page_count"] = doc.page_count
        for page_num in range(doc.page_count):
            page = doc[page_num]
            text = page.get_text()
            result["text_pages"].append(text[:500])
            has_signature = any(kw in text for kw in SIGNATURE_KEYWORDS)
            if has_signature:
                result["signature_pages"].append(page_num + 1)
        doc.close()
        result["missing_signature_pages"] = check_missing_signatures(
            file_path, result["signature_pages"]
        )
    except Exception:
        pass
    return result
