import os
from typing import List, Callable, Optional
from .models import DocumentFile, FileType, FileStatus
from .pdf_utils import (
    get_page_count,
    check_duplicates,
    detect_signature_pages,
    check_missing_signatures,
)

SUPPORTED_EXTENSIONS = {
    ".pdf", ".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".tif",
    ".doc", ".docx", ".xls", ".xlsx"
}


def scan_folder(
    folder_path: str,
    recursive: bool = True,
    progress_callback: Optional[Callable[[int, int, str], None]] = None
) -> List[DocumentFile]:
    if not os.path.exists(folder_path):
        raise FileNotFoundError(f"文件夹不存在: {folder_path}")
    file_paths = []
    if recursive:
        for root, dirs, files in os.walk(folder_path):
            for file in files:
                ext = os.path.splitext(file)[1].lower()
                if ext in SUPPORTED_EXTENSIONS:
                    file_paths.append(os.path.join(root, file))
    else:
        for file in os.listdir(folder_path):
            full_path = os.path.join(folder_path, file)
            if os.path.isfile(full_path):
                ext = os.path.splitext(file)[1].lower()
                if ext in SUPPORTED_EXTENSIONS:
                    file_paths.append(full_path)
    total_files = len(file_paths)
    document_files = []
    for i, file_path in enumerate(file_paths):
        try:
            doc_file = create_document_file(file_path)
            document_files.append(doc_file)
        except Exception as e:
            print(f"处理文件失败 {file_path}: {e}")
        if progress_callback:
            progress_callback(i + 1, total_files, os.path.basename(file_path))
    analyze_files(document_files, progress_callback)
    return document_files


def create_document_file(file_path: str) -> DocumentFile:
    ext = os.path.splitext(file_path)[1].lower()
    file_type = FileType.from_extension(ext)
    page_count = get_page_count(file_path)
    doc_file = DocumentFile(
        file_path=file_path,
        file_name=os.path.basename(file_path),
        file_type=file_type,
        page_count=page_count,
    )
    return doc_file


def analyze_files(
    files: List[DocumentFile],
    progress_callback: Optional[Callable[[int, int, str], None]] = None
) -> None:
    total_files = len(files)
    duplicate_map = check_duplicates(files)
    for i, doc_file in enumerate(files):
        try:
            sig_pages, _ = detect_signature_pages(doc_file.file_path)
            doc_file.signature_pages = sig_pages
            missing_sig = check_missing_signatures(doc_file.file_path, sig_pages)
            doc_file.missing_signature_pages = missing_sig
            if doc_file.file_hash in duplicate_map:
                duplicates = duplicate_map[doc_file.file_hash]
                doc_file.duplicate_with = [d for d in duplicates if d != doc_file.file_path]
                if len(doc_file.duplicate_with) > 0:
                    doc_file.status = FileStatus.DUPLICATE
            if len(doc_file.missing_signature_pages) > 0:
                if doc_file.status == FileStatus.DUPLICATE:
                    pass
                else:
                    doc_file.status = FileStatus.MISSING_SIGNATURE
        except Exception as e:
            print(f"分析文件失败 {doc_file.file_path}: {e}")
        if progress_callback:
            progress_callback(i + 1, total_files, f"分析: {os.path.basename(doc_file.file_path)}")


def refresh_file_analysis(doc_file: DocumentFile) -> None:
    try:
        doc_file.page_count = get_page_count(doc_file.file_path)
        doc_file.file_hash = doc_file._calculate_hash()
        doc_file.file_size = os.path.getsize(doc_file.file_path)
        sig_pages, _ = detect_signature_pages(doc_file.file_path)
        doc_file.signature_pages = sig_pages
        missing_sig = check_missing_signatures(doc_file.file_path, sig_pages)
        doc_file.missing_signature_pages = missing_sig
        if len(doc_file.missing_signature_pages) > 0:
            if doc_file.status != FileStatus.DUPLICATE:
                doc_file.status = FileStatus.MISSING_SIGNATURE
        else:
            if doc_file.status == FileStatus.MISSING_SIGNATURE:
                doc_file.status = FileStatus.NORMAL
    except Exception as e:
        print(f"刷新文件分析失败 {doc_file.file_path}: {e}")


def get_file_size_formatted(size_bytes: int) -> str:
    if size_bytes < 1024:
        return f"{size_bytes} B"
    elif size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} KB"
    elif size_bytes < 1024 * 1024 * 1024:
        return f"{size_bytes / (1024 * 1024):.1f} MB"
    else:
        return f"{size_bytes / (1024 * 1024 * 1024):.1f} GB"
