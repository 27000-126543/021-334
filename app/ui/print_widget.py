from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QToolBar, QAction, QLabel,
    QTableWidget, QTableWidgetItem, QHeaderView, QLineEdit, QFormLayout,
    QDialog, QDialogButtonBox, QComboBox, QSpinBox, QMessageBox, QFileDialog,
    QTextEdit, QSplitter, QListWidget, QListWidgetItem, QAbstractItemView,
    QPushButton, QCheckBox, QGroupBox
)
from PySide6.QtCore import Qt, QMarginsF
from PySide6.QtGui import (
    QAction, QIcon, QFont, QTextDocument, QPrinter, QPainter,
    QPageSize, QPageLayout, QColor, QTextCursor
)
from PySide6.QtPrintSupport import QPrintDialog, QPrinter
from typing import List, Optional
import os
from datetime import datetime
from ..models import Project, Volume, VolumeItem, DocumentFile, FileGroup


class ProjectInfoDialog(QDialog):
    def __init__(self, project: Project, parent=None):
        super().__init__(parent)
        self.project = project
        self.setWindowTitle("项目信息")
        self.resize(500, 400)
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)

        form_layout = QFormLayout()

        self.project_name_edit = QLineEdit(self.project.project_name)
        form_layout.addRow("项目名称：", self.project_name_edit)

        self.construction_unit_edit = QLineEdit(self.project.construction_unit)
        form_layout.addRow("施工单位：", self.construction_unit_edit)

        self.supervision_unit_edit = QLineEdit(self.project.supervision_unit)
        form_layout.addRow("监理单位：", self.supervision_unit_edit)

        self.construction_site_edit = QLineEdit(self.project.construction_site)
        form_layout.addRow("工程地点：", self.construction_site_edit)

        self.start_date_edit = QLineEdit(self.project.start_date)
        form_layout.addRow("开工日期：", self.start_date_edit)

        self.end_date_edit = QLineEdit(self.project.end_date)
        form_layout.addRow("竣工日期：", self.end_date_edit)

        layout.addLayout(form_layout)

        button_box = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel
        )
        button_box.accepted.connect(self._on_accept)
        button_box.rejected.connect(self.reject)
        layout.addWidget(button_box)

    def _on_accept(self):
        self.project.project_name = self.project_name_edit.text().strip()
        self.project.construction_unit = self.construction_unit_edit.text().strip()
        self.project.supervision_unit = self.supervision_unit_edit.text().strip()
        self.project.construction_site = self.construction_site_edit.text().strip()
        self.project.start_date = self.start_date_edit.text().strip()
        self.project.end_date = self.end_date_edit.text().strip()
        self.accept()


class PrintWidget(QWidget):
    def __init__(self, project: Project):
        super().__init__()
        self.project = project
        self.selected_volume: Optional[Volume] = None
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)

        toolbar = QToolBar()
        layout.addWidget(toolbar)

        project_info_action = QAction("项目信息", self)
        project_info_action.triggered.connect(self._edit_project_info)
        toolbar.addAction(project_info_action)

        toolbar.addSeparator()

        print_cover_action = QAction("打印封面", self)
        print_cover_action.triggered.connect(self._print_cover)
        toolbar.addAction(print_cover_action)

        print_spine_action = QAction("打印脊背", self)
        print_spine_action.triggered.connect(self._print_spine)
        toolbar.addAction(print_spine_action)

        print_catalog_action = QAction("打印卷内目录", self)
        print_catalog_action.triggered.connect(self._print_catalog)
        toolbar.addAction(print_catalog_action)

        print_all_action = QAction("打印全部", self)
        print_all_action.triggered.connect(self._print_all)
        toolbar.addAction(print_all_action)

        toolbar.addSeparator()

        export_pdf_action = QAction("导出PDF", self)
        export_pdf_action.triggered.connect(self._export_pdf)
        toolbar.addAction(export_pdf_action)

        content_splitter = QSplitter(Qt.Horizontal)
        layout.addWidget(content_splitter, 1)

        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.addWidget(QLabel("选择卷册："))

        self.volume_list = QListWidget()
        self.volume_list.setSelectionMode(QAbstractItemView.SingleSelection)
        self.volume_list.itemClicked.connect(self._on_volume_selected)
        self._populate_volume_list()
        left_layout.addWidget(self.volume_list)

        options_group = QGroupBox("打印选项")
        options_layout = QVBoxLayout(options_group)

        self.include_cover_check = QCheckBox("包含封面")
        self.include_cover_check.setChecked(True)
        options_layout.addWidget(self.include_cover_check)

        self.include_spine_check = QCheckBox("包含脊背标签")
        self.include_spine_check.setChecked(True)
        options_layout.addWidget(self.include_spine_check)

        self.include_catalog_check = QCheckBox("包含卷内目录")
        self.include_catalog_check.setChecked(True)
        options_layout.addWidget(self.include_catalog_check)

        left_layout.addWidget(options_group)

        content_splitter.addWidget(left_panel)

        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.addWidget(QLabel("预览："))

        self.preview = QTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setFont(QFont("SimSun", 10))
        right_layout.addWidget(self.preview)

        content_splitter.addWidget(right_panel)

        content_splitter.setStretchFactor(0, 1)
        content_splitter.setStretchFactor(1, 3)
        content_splitter.setSizes([250, 550])

    def _populate_volume_list(self):
        self.volume_list.clear()
        all_item = QListWidgetItem("全部卷册")
        all_item.setData(Qt.UserRole, None)
        self.volume_list.addItem(all_item)

        for volume in self.project.volumes:
            self._add_volume_item(volume, 0)
        self.volume_list.setCurrentRow(0)

    def _add_volume_item(self, volume: Volume, level: int):
        indent = "　" * level
        item = QListWidgetItem(f"{indent}{volume.volume_name} ({volume.total_pages}页)")
        item.setData(Qt.UserRole, volume)
        self.volume_list.addItem(item)
        for child in volume.children:
            self._add_volume_item(child, level + 1)

    def _on_volume_selected(self, item: QListWidgetItem):
        self.selected_volume = item.data(Qt.UserRole)
        self._update_preview()

    def _edit_project_info(self):
        dialog = ProjectInfoDialog(self.project, self)
        if dialog.exec() == QDialog.Accepted:
            self._update_preview()

    def _update_preview(self):
        html = self._generate_html()
        self.preview.setHtml(html)

    def _generate_html(self) -> str:
        volumes = self.project.volumes if self.selected_volume is None else [self.selected_volume]
        html = """
        <style>
            body { font-family: SimSun, serif; margin: 20px; }
            h1 { text-align: center; font-size: 24pt; margin-bottom: 30px; }
            h2 { text-align: center; font-size: 18pt; margin-top: 40px; margin-bottom: 20px; }
            .cover { text-align: center; padding: 50px; }
            .cover-title { font-size: 36pt; font-weight: bold; margin-bottom: 40px; }
            .cover-subtitle { font-size: 24pt; margin-bottom: 30px; }
            .cover-info { font-size: 18pt; margin-top: 20px; }
            .spine { writing-mode: vertical-rl; font-size: 18pt; padding: 20px; border: 1px solid #000; display: inline-block; }
            table { width: 100%; border-collapse: collapse; margin-top: 20px; }
            th, td { border: 1px solid #000; padding: 8px; text-align: center; }
            th { background-color: #f0f0f0; }
            .group-row { background-color: #e8f4f8; font-weight: bold; }
            .file-name { text-align: left; }
        </style>
        """

        for volume in volumes:
            html += self._generate_volume_html(volume)

        return html

    def _generate_volume_html(self, volume: Volume) -> str:
        html = f'<div style="page-break-after: always;">'

        if self.include_cover_check.isChecked():
            html += self._generate_cover_html(volume)

        if self.include_spine_check.isChecked():
            html += self._generate_spine_html(volume)

        if self.include_catalog_check.isChecked():
            html += self._generate_catalog_html(volume)

        for child in volume.children:
            html += self._generate_volume_html(child)

        html += "</div>"
        return html

    def _generate_cover_html(self, volume: Volume) -> str:
        return f"""
        <div class="cover">
            <div class="cover-title">竣工资料</div>
            <div class="cover-subtitle">{self.project.project_name}</div>
            <div style="height: 60px;"></div>
            <div class="cover-info"><strong>卷册名称：</strong>{volume.volume_name}</div>
            <div class="cover-info"><strong>卷册编号：</strong>{volume.volume_number or '—'}</div>
            <div class="cover-info"><strong>页数：</strong>{volume.total_pages} 页</div>
            <div class="cover-info"><strong>文件数：</strong>{volume.total_files} 件</div>
            <div style="height: 80px;"></div>
            <div class="cover-info"><strong>施工单位：</strong>{self.project.construction_unit or '—'}</div>
            <div class="cover-info"><strong>监理单位：</strong>{self.project.supervision_unit or '—'}</div>
            <div class="cover-info"><strong>工程地点：</strong>{self.project.construction_site or '—'}</div>
            <div style="height: 60px;"></div>
            <div class="cover-info"><strong>编制日期：</strong>{datetime.now().strftime('%Y年%m月')}</div>
        </div>
        <hr style="border: none; border-top: 1px dashed #ccc; margin: 30px 0;">
        """

    def _generate_spine_html(self, volume: Volume) -> str:
        return f"""
        <div style="margin: 30px 0;">
            <h3>脊背标签：</h3>
            <div style="display: flex; gap: 20px;">
                <div class="spine" style="height: 200px;">
                    <div style="transform: rotate(180deg);">
                        {self.project.project_name[:10]}<br>
                        {volume.volume_name[:15]}<br>
                        共{volume.total_pages}页
                    </div>
                </div>
                <div class="spine" style="height: 150px;">
                    <div style="transform: rotate(180deg);">
                        {volume.volume_name[:12]}<br>
                        {volume.total_pages}页
                    </div>
                </div>
                <div class="spine" style="height: 100px;">
                    <div style="transform: rotate(180deg);">
                        {volume.volume_name[:8]}
                    </div>
                </div>
            </div>
        </div>
        <hr style="border: none; border-top: 1px dashed #ccc; margin: 30px 0;">
        """

    def _generate_catalog_html(self, volume: Volume) -> str:
        html = f"""
        <div>
            <h2>卷内目录</h2>
            <div style="margin-bottom: 10px;">
                <strong>卷册名称：</strong>{volume.volume_name}
                <span style="margin-left: 40px;"><strong>共 {volume.total_pages} 页</strong></span>
            </div>
            <table>
                <thead>
                    <tr>
                        <th style="width: 80px;">序号</th>
                        <th style="width: 80px;">页号</th>
                        <th>文件名称</th>
                        <th style="width: 80px;">页数</th>
                        <th style="width: 150px;">备注</th>
                    </tr>
                </thead>
                <tbody>
        """

        for i, item in enumerate(volume.items):
            html += self._generate_catalog_row_html(i + 1, item)

        html += """
                </tbody>
            </table>
        </div>
        """
        return html

    def _generate_catalog_row_html(self, index: int, item: VolumeItem) -> str:
        page_range = f"{item.start_page}-{item.end_page}" if item.page_count > 1 else str(item.start_page)

        if item.is_group:
            html = f"""
            <tr class="group-row">
                <td>{index}</td>
                <td>{page_range}</td>
                <td class="file-name">[组] {item.content.group_name}</td>
                <td>{item.page_count}</td>
                <td>{item.content.notes or ''}</td>
            </tr>
            """
            for j, f in enumerate(item.content.files):
                sub_page_range = self._get_sub_page_range(item, j)
                html += f"""
                <tr>
                    <td>　{j + 1}</td>
                    <td>{sub_page_range}</td>
                    <td class="file-name">　{f.file_name}</td>
                    <td>{f.page_count}</td>
                    <td>{f.notes or ''}</td>
                </tr>
                """
        else:
            html = f"""
            <tr>
                <td>{index}</td>
                <td>{page_range}</td>
                <td class="file-name">{item.content.file_name}</td>
                <td>{item.page_count}</td>
                <td>{item.content.notes or ''}</td>
            </tr>
            """
        return html

    def _get_sub_page_range(self, group_item: VolumeItem, file_index: int) -> str:
        current_page = group_item.start_page
        for j in range(file_index):
            current_page += group_item.content.files[j].page_count
        file = group_item.content.files[file_index]
        if file.page_count > 1:
            return f"{current_page}-{current_page + file.page_count - 1}"
        return str(current_page)

    def _get_printer(self) -> QPrinter:
        printer = QPrinter(QPrinter.HighResolution)
        printer.setPageSize(QPageSize.A4)
        printer.setPageOrientation(QPageLayout.Portrait)
        printer.setPageMargins(QMarginsF(20, 20, 20, 20), QPageLayout.Millimeter)
        printer.setDocName(f"竣工资料-{self.project.project_name}")
        return printer

    def _print_cover(self):
        if not self._check_volume():
            return
        printer = self._get_printer()
        dialog = QPrintDialog(printer, self)
        if dialog.exec() == QDialog.Accepted:
            self._print_html(printer, self._generate_cover_html(self._get_target_volume()))

    def _print_spine(self):
        if not self._check_volume():
            return
        printer = self._get_printer()
        dialog = QPrintDialog(printer, self)
        if dialog.exec() == QDialog.Accepted:
            self._print_html(printer, self._generate_spine_html(self._get_target_volume()))

    def _print_catalog(self):
        if not self._check_volume():
            return
        printer = self._get_printer()
        dialog = QPrintDialog(printer, self)
        if dialog.exec() == QDialog.Accepted:
            self._print_html(printer, self._generate_catalog_html(self._get_target_volume()))

    def _print_all(self):
        if not self._check_volume():
            return
        printer = self._get_printer()
        dialog = QPrintDialog(printer, self)
        if dialog.exec() == QDialog.Accepted:
            volumes = [self._get_target_volume()] if self.selected_volume else self.project.volumes
            html = ""
            for volume in volumes:
                if self.include_cover_check.isChecked():
                    html += self._generate_cover_html(volume)
                if self.include_spine_check.isChecked():
                    html += self._generate_spine_html(volume)
                if self.include_catalog_check.isChecked():
                    html += self._generate_catalog_html(volume)
            self._print_html(printer, html)

    def _export_pdf(self):
        if not self._check_volume():
            return
        default_name = f"竣工资料-{self.project.project_name}.pdf"
        file_path, _ = QFileDialog.getSaveFileName(
            self, "导出PDF", os.path.expanduser(f"~/{default_name}"), "PDF文件 (*.pdf)"
        )
        if not file_path:
            return
        printer = self._get_printer()
        printer.setOutputFormat(QPrinter.PdfFormat)
        printer.setOutputFileName(file_path)
        volumes = [self._get_target_volume()] if self.selected_volume else self.project.volumes
        html = ""
        for volume in volumes:
            if self.include_cover_check.isChecked():
                html += self._generate_cover_html(volume)
            if self.include_spine_check.isChecked():
                html += self._generate_spine_html(volume)
            if self.include_catalog_check.isChecked():
                html += self._generate_catalog_html(volume)
        self._print_html(printer, html)
        QMessageBox.information(self, "完成", f"PDF已导出到：{file_path}")

    def _print_html(self, printer: QPrinter, html: str):
        document = QTextDocument()
        document.setHtml(html)
        document.print(printer)

    def _check_volume(self) -> bool:
        if not self.project.volumes:
            QMessageBox.warning(self, "警告", "请先创建卷册并添加文件")
            return False
        return True

    def _get_target_volume(self) -> Volume:
        return self.selected_volume if self.selected_volume else self.project.volumes[0]

    def refresh(self):
        self._populate_volume_list()
        self._update_preview()
