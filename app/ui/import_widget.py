from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QTableWidget, QTableWidgetItem,
    QHeaderView, QFileDialog, QProgressBar, QLabel, QMessageBox, QAbstractItemView,
    QMenu, QToolBar, QStatusBar
)
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QAction, QColor, QIcon
import os
from typing import List
from ..models import DocumentFile, FileStatus, FileType, Project
from ..scanner import scan_folder, get_file_size_formatted


class ScanWorker(QThread):
    progress_signal = Signal(int, int, str)
    finished_signal = Signal(list)
    error_signal = Signal(str)

    def __init__(self, folder_path: str, recursive: bool = True):
        super().__init__()
        self.folder_path = folder_path
        self.recursive = recursive

    def run(self):
        try:
            files = scan_folder(
                self.folder_path,
                self.recursive,
                lambda c, t, m: self.progress_signal.emit(c, t, m)
            )
            self.finished_signal.emit(files)
        except Exception as e:
            self.error_signal.emit(str(e))


class ImportWidget(QWidget):
    files_imported = Signal(list)

    def __init__(self, project: Project):
        super().__init__()
        self.project = project
        self.scan_worker = None
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)

        toolbar = QToolBar()
        layout.addWidget(toolbar)

        import_action = QAction("导入文件夹", self)
        import_action.triggered.connect(self._import_folder)
        toolbar.addAction(import_action)

        refresh_action = QAction("刷新", self)
        refresh_action.triggered.connect(self._refresh_table)
        toolbar.addAction(refresh_action)

        clear_action = QAction("清空列表", self)
        clear_action.triggered.connect(self._clear_table)
        toolbar.addAction(clear_action)

        toolbar.addSeparator()

        self.recursive_check = QPushButton("包含子文件夹")
        self.recursive_check.setCheckable(True)
        self.recursive_check.setChecked(True)
        self.recursive_check.setStyleSheet("""
            QPushButton:checked {
                background-color: #4CAF50;
                color: white;
            }
        """)
        toolbar.addWidget(self.recursive_check)

        toolbar.addSeparator()

        self.filter_label = QLabel("筛选:")
        toolbar.addWidget(self.filter_label)

        self.filter_all_btn = QPushButton("全部")
        self.filter_all_btn.setCheckable(True)
        self.filter_all_btn.setChecked(True)
        self.filter_all_btn.clicked.connect(lambda: self._filter_files("all"))
        toolbar.addWidget(self.filter_all_btn)

        self.filter_dup_btn = QPushButton("重复文件")
        self.filter_dup_btn.setCheckable(True)
        self.filter_dup_btn.clicked.connect(lambda: self._filter_files("duplicate"))
        toolbar.addWidget(self.filter_dup_btn)

        self.filter_sig_btn = QPushButton("缺签字")
        self.filter_sig_btn.setCheckable(True)
        self.filter_sig_btn.clicked.connect(lambda: self._filter_files("missing_sig"))
        toolbar.addWidget(self.filter_sig_btn)

        self.table = QTableWidget()
        self.table.setColumnCount(6)
        self.table.setHorizontalHeaderLabels(["文件名", "页数", "格式", "大小", "状态", "文件路径"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._show_context_menu)
        self.table.setAlternatingRowColors(True)
        self.table.setStyleSheet("""
            QTableWidget {
                alternate-background-color: #f5f5f5;
            }
            QHeaderView::section {
                background-color: #e0e0e0;
                padding: 5px;
                border: none;
                border-bottom: 1px solid #ccc;
            }
        """)
        layout.addWidget(self.table, 1)

        bottom_layout = QHBoxLayout()
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        bottom_layout.addWidget(self.progress_bar, 1)

        self.status_label = QLabel("就绪")
        bottom_layout.addWidget(self.status_label)

        layout.addLayout(bottom_layout)

    def _import_folder(self):
        folder_path = QFileDialog.getExistingDirectory(
            self, "选择要导入的文件夹", os.path.expanduser("~")
        )
        if not folder_path:
            return
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        self.status_label.setText("正在扫描...")

        self.scan_worker = ScanWorker(folder_path, self.recursive_check.isChecked())
        self.scan_worker.progress_signal.connect(self._on_progress)
        self.scan_worker.finished_signal.connect(self._on_scan_finished)
        self.scan_worker.error_signal.connect(self._on_scan_error)
        self.scan_worker.start()

    def _on_progress(self, current: int, total: int, message: str):
        if total > 0:
            self.progress_bar.setMaximum(total)
            self.progress_bar.setValue(current)
        self.status_label.setText(f"{message} ({current}/{total})")

    def _on_scan_finished(self, files: List[DocumentFile]):
        self.progress_bar.setVisible(False)
        self.status_label.setText(f"导入完成，共 {len(files)} 个文件")

        for new_file in files:
            exists = False
            for existing in self.project.imported_files:
                if existing.file_path == new_file.file_path:
                    exists = True
                    break
            if not exists:
                self.project.imported_files.append(new_file)

        self._refresh_table()
        self.files_imported.emit(self.project.imported_files)

    def _on_scan_error(self, error_msg: str):
        self.progress_bar.setVisible(False)
        self.status_label.setText("扫描失败")
        QMessageBox.critical(self, "错误", f"扫描文件夹失败: {error_msg}")

    def _refresh_table(self):
        self.table.setRowCount(0)
        current_filter = self._get_current_filter()

        for doc_file in self.project.imported_files:
            if current_filter == "duplicate" and doc_file.status != FileStatus.DUPLICATE:
                continue
            if current_filter == "missing_sig" and doc_file.status != FileStatus.MISSING_SIGNATURE:
                continue

            row = self.table.rowCount()
            self.table.insertRow(row)

            name_item = QTableWidgetItem(doc_file.display_name)
            name_item.setData(Qt.UserRole, doc_file)

            pages_item = QTableWidgetItem(str(doc_file.page_count))
            pages_item.setTextAlignment(Qt.AlignCenter)

            format_item = QTableWidgetItem(doc_file.extension.upper())
            format_item.setTextAlignment(Qt.AlignCenter)

            size_item = QTableWidgetItem(get_file_size_formatted(doc_file.file_size))
            size_item.setTextAlignment(Qt.AlignCenter)

            status_text, status_color = self._get_status_info(doc_file)
            status_item = QTableWidgetItem(status_text)
            status_item.setTextAlignment(Qt.AlignCenter)
            if status_color:
                status_item.setForeground(QColor(status_color))

            path_item = QTableWidgetItem(doc_file.file_path)
            path_item.setToolTip(doc_file.file_path)

            self.table.setItem(row, 0, name_item)
            self.table.setItem(row, 1, pages_item)
            self.table.setItem(row, 2, format_item)
            self.table.setItem(row, 3, size_item)
            self.table.setItem(row, 4, status_item)
            self.table.setItem(row, 5, path_item)

        self.status_label.setText(f"共 {self.table.rowCount()} 个文件")

    def _get_status_info(self, doc_file: DocumentFile):
        if doc_file.status == FileStatus.DUPLICATE:
            dup_count = len(doc_file.duplicate_with)
            return f"重复 ({dup_count}个)", "#e74c3c"
        elif doc_file.status == FileStatus.MISSING_SIGNATURE:
            pages = ",".join(str(p) for p in doc_file.missing_signature_pages)
            return f"缺签字 (第{pages}页)", "#f39c12"
        return "正常", "#27ae60"

    def _get_current_filter(self) -> str:
        if self.filter_dup_btn.isChecked():
            return "duplicate"
        elif self.filter_sig_btn.isChecked():
            return "missing_sig"
        return "all"

    def _filter_files(self, filter_type: str):
        self.filter_all_btn.setChecked(filter_type == "all")
        self.filter_dup_btn.setChecked(filter_type == "duplicate")
        self.filter_sig_btn.setChecked(filter_type == "missing_sig")
        self._refresh_table()

    def _show_context_menu(self, position):
        index = self.table.indexAt(position)
        if not index.isValid():
            return

        item = self.table.item(index.row(), 0)
        doc_file = item.data(Qt.UserRole)
        if not doc_file:
            return

        menu = QMenu(self)

        open_action = QAction("打开文件", self)
        open_action.triggered.connect(lambda: self._open_file(doc_file))
        menu.addAction(open_action)

        open_folder_action = QAction("打开所在文件夹", self)
        open_folder_action.triggered.connect(lambda: self._open_folder(doc_file))
        menu.addAction(open_folder_action)

        menu.addSeparator()

        if doc_file.status == FileStatus.DUPLICATE:
            keep_action = QAction("标记为保留", self)
            keep_action.triggered.connect(lambda: self._mark_as_keep(doc_file))
            menu.addAction(keep_action)

        if doc_file.status == FileStatus.MISSING_SIGNATURE:
            ignore_action = QAction("忽略缺少签字", self)
            ignore_action.triggered.connect(lambda: self._ignore_signature(doc_file))
            menu.addAction(ignore_action)

        menu.addSeparator()

        delete_action = QAction("从列表移除", self)
        delete_action.triggered.connect(lambda: self._remove_file(doc_file))
        menu.addAction(delete_action)

        menu.exec(self.table.viewport().mapToGlobal(position))

    def _open_file(self, doc_file: DocumentFile):
        try:
            if os.name == "nt":
                os.startfile(doc_file.file_path)
            elif os.name == "posix":
                os.system(f'open "{doc_file.file_path}"')
        except Exception as e:
            QMessageBox.warning(self, "警告", f"无法打开文件: {e}")

    def _open_folder(self, doc_file: DocumentFile):
        try:
            folder_path = os.path.dirname(doc_file.file_path)
            if os.name == "nt":
                os.startfile(folder_path)
            elif os.name == "posix":
                os.system(f'open "{folder_path}"')
        except Exception as e:
            QMessageBox.warning(self, "警告", f"无法打开文件夹: {e}")

    def _mark_as_keep(self, doc_file: DocumentFile):
        doc_file.status = FileStatus.NORMAL
        for other_path in doc_file.duplicate_with:
            other = self.project.find_file_by_path(other_path)
            if other:
                other.duplicate_with = [d for d in other.duplicate_with if d != doc_file.file_path]
        doc_file.duplicate_with = []
        self._refresh_table()

    def _ignore_signature(self, doc_file: DocumentFile):
        doc_file.status = FileStatus.NORMAL
        doc_file.missing_signature_pages = []
        self._refresh_table()

    def _remove_file(self, doc_file: DocumentFile):
        reply = QMessageBox.question(
            self, "确认", f"确定要从列表中移除 '{doc_file.file_name}' 吗？",
            QMessageBox.Yes | QMessageBox.No
        )
        if reply == QMessageBox.Yes:
            if doc_file in self.project.imported_files:
                self.project.imported_files.remove(doc_file)
            self._refresh_table()

    def _clear_table(self):
        if not self.project.imported_files:
            return
        reply = QMessageBox.question(
            self, "确认", "确定要清空所有已导入的文件吗？",
            QMessageBox.Yes | QMessageBox.No
        )
        if reply == QMessageBox.Yes:
            self.project.imported_files.clear()
            self._refresh_table()
