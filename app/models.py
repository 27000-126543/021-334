from dataclasses import dataclass, field
from typing import List, Optional
from enum import Enum
import os
import hashlib


class FileStatus(Enum):
    NORMAL = "normal"
    DUPLICATE = "duplicate"
    MISSING_SIGNATURE = "missing_signature"
    UNKNOWN = "unknown"


class FileType(Enum):
    PDF = "pdf"
    IMAGE = "image"
    WORD = "word"
    EXCEL = "excel"
    OTHER = "other"

    @classmethod
    def from_extension(cls, ext: str) -> "FileType":
        ext = ext.lower().lstrip(".")
        if ext == "pdf":
            return cls.PDF
        elif ext in ["jpg", "jpeg", "png", "bmp", "tiff", "tif"]:
            return cls.IMAGE
        elif ext in ["doc", "docx"]:
            return cls.WORD
        elif ext in ["xls", "xlsx"]:
            return cls.EXCEL
        else:
            return cls.OTHER


@dataclass
class DocumentFile:
    file_path: str
    file_name: str = ""
    file_type: FileType = FileType.OTHER
    page_count: int = 0
    file_size: int = 0
    file_hash: str = ""
    status: FileStatus = FileStatus.NORMAL
    duplicate_with: List[str] = field(default_factory=list)
    signature_pages: List[int] = field(default_factory=list)
    missing_signature_pages: List[int] = field(default_factory=list)
    notes: str = ""

    def __post_init__(self):
        if not self.file_name:
            self.file_name = os.path.basename(self.file_path)
        if self.file_type == FileType.OTHER:
            ext = os.path.splitext(self.file_path)[1].lower()
            self.file_type = FileType.from_extension(ext)
        if not self.file_hash and os.path.exists(self.file_path):
            self.file_hash = self._calculate_hash()
        if self.file_size == 0 and os.path.exists(self.file_path):
            self.file_size = os.path.getsize(self.file_path)

    def _calculate_hash(self) -> str:
        hasher = hashlib.md5()
        with open(self.file_path, "rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                hasher.update(chunk)
        return hasher.hexdigest()

    @property
    def extension(self) -> str:
        return os.path.splitext(self.file_name)[1].lstrip(".").lower()

    @property
    def display_name(self) -> str:
        status_text = ""
        if self.status == FileStatus.DUPLICATE:
            status_text = " [重复]"
        elif self.status == FileStatus.MISSING_SIGNATURE:
            status_text = " [缺签字]"
        return f"{self.file_name}{status_text}"

    def to_dict(self) -> dict:
        return {
            "file_path": self.file_path,
            "file_name": self.file_name,
            "file_type": self.file_type.value,
            "page_count": self.page_count,
            "file_size": self.file_size,
            "file_hash": self.file_hash,
            "status": self.status.value,
            "duplicate_with": self.duplicate_with,
            "signature_pages": self.signature_pages,
            "missing_signature_pages": self.missing_signature_pages,
            "notes": self.notes,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "DocumentFile":
        return cls(
            file_path=data["file_path"],
            file_name=data["file_name"],
            file_type=FileType(data["file_type"]),
            page_count=data.get("page_count", 0),
            file_size=data.get("file_size", 0),
            file_hash=data.get("file_hash", ""),
            status=FileStatus(data.get("status", "normal")),
            duplicate_with=data.get("duplicate_with", []),
            signature_pages=data.get("signature_pages", []),
            missing_signature_pages=data.get("missing_signature_pages", []),
            notes=data.get("notes", ""),
        )


@dataclass
class FileGroup:
    group_id: str
    group_name: str = ""
    files: List[DocumentFile] = field(default_factory=list)
    notes: str = ""

    @property
    def total_pages(self) -> int:
        return sum(f.page_count for f in self.files)

    @property
    def display_name(self) -> str:
        if self.group_name:
            return f"[组] {self.group_name} ({len(self.files)}个文件, {self.total_pages}页)"
        return f"[组] 未命名组 ({len(self.files)}个文件, {self.total_pages}页)"

    def to_dict(self) -> dict:
        return {
            "group_id": self.group_id,
            "group_name": self.group_name,
            "files": [f.to_dict() for f in self.files],
            "notes": self.notes,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "FileGroup":
        return cls(
            group_id=data["group_id"],
            group_name=data.get("group_name", ""),
            files=[DocumentFile.from_dict(f) for f in data.get("files", [])],
            notes=data.get("notes", ""),
        )


@dataclass
class VolumeItem:
    item_id: str
    content: DocumentFile | FileGroup
    start_page: int = 0
    end_page: int = 0
    notes: str = ""

    @property
    def is_group(self) -> bool:
        return isinstance(self.content, FileGroup)

    @property
    def page_count(self) -> int:
        return self.end_page - self.start_page + 1 if self.end_page >= self.start_page else 0

    @property
    def display_name(self) -> str:
        return self.content.display_name

    def to_dict(self) -> dict:
        return {
            "item_id": self.item_id,
            "content_type": "group" if self.is_group else "file",
            "content": self.content.to_dict() if self.is_group else {"file_path": self.content.file_path},
            "start_page": self.start_page,
            "end_page": self.end_page,
            "notes": self.notes,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "VolumeItem":
        content_data = data["content"]
        if data["content_type"] == "group":
            content = FileGroup.from_dict(content_data)
        else:
            content = DocumentFile.from_dict(content_data)
        return cls(
            item_id=data["item_id"],
            content=content,
            start_page=data.get("start_page", 0),
            end_page=data.get("end_page", 0),
            notes=data.get("notes", ""),
        )

    @classmethod
    def _from_dict_resolved(cls, data: dict, project: "Project") -> "VolumeItem":
        content_data = data["content"]
        if data["content_type"] == "group":
            group = FileGroup.from_dict(content_data)
            resolved_files = []
            for f in group.files:
                existing = project.find_file_by_path(f.file_path)
                if existing:
                    resolved_files.append(existing)
                else:
                    project.imported_files.append(f)
                    resolved_files.append(f)
            group.files = resolved_files
            content = group
        else:
            file_path = content_data.get("file_path", "") if isinstance(content_data, dict) else content_data["file_path"]
            existing = project.find_file_by_path(file_path)
            if existing:
                content = existing
            else:
                content = DocumentFile.from_dict(content_data)
                project.imported_files.append(content)
        return cls(
            item_id=data["item_id"],
            content=content,
            start_page=data.get("start_page", 0),
            end_page=data.get("end_page", 0),
            notes=data.get("notes", ""),
        )


@dataclass
class Volume:
    volume_id: str
    volume_name: str
    volume_number: str = ""
    items: List[VolumeItem] = field(default_factory=list)
    parent_id: Optional[str] = None
    children: List["Volume"] = field(default_factory=list)
    notes: str = ""

    @property
    def total_pages(self) -> int:
        total = sum(item.page_count for item in self.items)
        for child in self.children:
            total += child.total_pages
        return total

    @property
    def total_files(self) -> int:
        count = 0
        for item in self.items:
            if item.is_group:
                count += len(item.content.files)
            else:
                count += 1
        for child in self.children:
            count += child.total_files
        return count

    def recalculate_page_numbers(self, start_page: int = 1) -> int:
        current_page = start_page
        for item in self.items:
            if item.is_group:
                pages = item.content.total_pages
            else:
                pages = item.content.page_count
            item.start_page = current_page
            item.end_page = current_page + pages - 1 if pages > 0 else current_page
            current_page += pages if pages > 0 else 1
        for child in self.children:
            current_page = child.recalculate_page_numbers(current_page)
        return current_page

    def to_dict(self) -> dict:
        return {
            "volume_id": self.volume_id,
            "volume_name": self.volume_name,
            "volume_number": self.volume_number,
            "items": [item.to_dict() for item in self.items],
            "parent_id": self.parent_id,
            "children": [child.to_dict() for child in self.children],
            "notes": self.notes,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Volume":
        volume = cls(
            volume_id=data["volume_id"],
            volume_name=data["volume_name"],
            volume_number=data.get("volume_number", ""),
            parent_id=data.get("parent_id"),
            notes=data.get("notes", ""),
        )
        volume.items = [VolumeItem.from_dict(item) for item in data.get("items", [])]
        volume.children = [Volume.from_dict(child) for child in data.get("children", [])]
        return volume

    @classmethod
    def _from_dict_resolved(cls, data: dict, project: "Project") -> "Volume":
        volume = cls(
            volume_id=data["volume_id"],
            volume_name=data["volume_name"],
            volume_number=data.get("volume_number", ""),
            parent_id=data.get("parent_id"),
            notes=data.get("notes", ""),
        )
        volume.items = [VolumeItem._from_dict_resolved(item, project) for item in data.get("items", [])]
        volume.children = [Volume._from_dict_resolved(child, project) for child in data.get("children", [])]
        return volume


@dataclass
class Project:
    project_id: str
    project_name: str
    construction_unit: str = ""
    supervision_unit: str = ""
    construction_site: str = ""
    start_date: str = ""
    end_date: str = ""
    volumes: List[Volume] = field(default_factory=list)
    imported_files: List[DocumentFile] = field(default_factory=list)
    unassigned_files: List[DocumentFile] = field(default_factory=list)

    def recalculate_all_page_numbers(self):
        current_page = 1
        for volume in self.volumes:
            current_page = volume.recalculate_page_numbers(current_page)

    def get_all_files(self) -> List[DocumentFile]:
        files = list(self.imported_files)
        return files

    def find_file_by_path(self, file_path: str) -> Optional[DocumentFile]:
        for f in self.imported_files:
            if f.file_path == file_path:
                return f
        return None

    def find_volume_by_id(self, volume_id: str) -> Optional[Volume]:
        for v in self.volumes:
            result = self._find_volume_recursive(v, volume_id)
            if result:
                return result
        return None

    def _find_volume_recursive(self, volume: Volume, volume_id: str) -> Optional[Volume]:
        if volume.volume_id == volume_id:
            return volume
        for child in volume.children:
            result = self._find_volume_recursive(child, volume_id)
            if result:
                return result
        return None

    def to_dict(self) -> dict:
        return {
            "project_id": self.project_id,
            "project_name": self.project_name,
            "construction_unit": self.construction_unit,
            "supervision_unit": self.supervision_unit,
            "construction_site": self.construction_site,
            "start_date": self.start_date,
            "end_date": self.end_date,
            "volumes": [v.to_dict() for v in self.volumes],
            "imported_files": [f.to_dict() for f in self.imported_files],
            "unassigned_files": [f.to_dict() for f in self.unassigned_files],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Project":
        project = cls(
            project_id=data["project_id"],
            project_name=data["project_name"],
            construction_unit=data.get("construction_unit", ""),
            supervision_unit=data.get("supervision_unit", ""),
            construction_site=data.get("construction_site", ""),
            start_date=data.get("start_date", ""),
            end_date=data.get("end_date", ""),
        )
        project.imported_files = [DocumentFile.from_dict(f) for f in data.get("imported_files", [])]
        project.unassigned_files = []
        for f_data in data.get("unassigned_files", []):
            fp = f_data.get("file_path", "")
            existing = project.find_file_by_path(fp)
            if existing:
                project.unassigned_files.append(existing)
            else:
                new_file = DocumentFile.from_dict(f_data)
                project.imported_files.append(new_file)
                project.unassigned_files.append(new_file)
        project.volumes = []
        for v_data in data.get("volumes", []):
            volume = Volume._from_dict_resolved(v_data, project)
            project.volumes.append(volume)
        return project
