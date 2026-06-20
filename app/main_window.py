from PySide6.QtWidgets import (
    QMainWindow, QWidget, QTabWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QToolBar, QMessageBox, QStatusBar, QFileDialog
)
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QAction, QIcon, QKeySequence
import uuid
import json
import os
from typing import Optional
from .models import Project
from .ui.import_widget import ImportWidget
from .ui.organize_widget import OrganizeWidget
from .ui.print_widget import PrintWidget


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.project: Project = None
        self._current_file_path: Optional[str] = None
        self._init_project()
        self._init_ui()

    def _init_project(self):
        self.project = Project(
            project_id=str(uuid.uuid4()),
            project_name="未命名项目"
        )
        self._current_file_path = None

    def _init_ui(self):
        self.setWindowTitle("竣工资料组卷助手")
        self.resize(1200, 800)
        self.setMinimumSize(900, 600)

        self._create_menu()
        self._create_toolbar()
        self._create_central_widget()
        self._create_statusbar()

        self.setStyleSheet("""
            QMainWindow {
                background-color: #f0f0f0;
            }
            QTabWidget::pane {
                border: 1px solid #ccc;
                background: white;
            }
            QTabBar::tab {
                background: #e0e0e0;
                padding: 10px 25px;
                border: 1px solid #ccc;
                border-bottom: none;
                margin-right: 2px;
                font-size: 14px;
            }
            QTabBar::tab:selected {
                background: white;
                border-bottom: 2px solid #2196F3;
                color: #2196F3;
            }
            QToolBar {
                background: #f5f5f5;
                border-bottom: 1px solid #ccc;
                padding: 5px;
            }
            QToolButton {
                padding: 6px 12px;
                border-radius: 4px;
            }
            QToolButton:hover {
                background: #e0e0e0;
            }
            QStatusBar {
                background: #f5f5f5;
                border-top: 1px solid #ccc;
            }
        """)

    def _create_menu(self):
        menu_bar = self.menuBar()

        file_menu = menu_bar.addMenu("文件")

        new_action = QAction("新建项目", self)
        new_action.setShortcut(QKeySequence.New)
        new_action.triggered.connect(self._new_project)
        file_menu.addAction(new_action)

        open_action = QAction("打开项目", self)
        open_action.setShortcut(QKeySequence.Open)
        open_action.triggered.connect(self._open_project)
        file_menu.addAction(open_action)

        save_action = QAction("保存项目", self)
        save_action.setShortcut(QKeySequence.Save)
        save_action.triggered.connect(self._save_project)
        file_menu.addAction(save_action)

        save_as_action = QAction("另存为", self)
        save_as_action.setShortcut(QKeySequence.SaveAs)
        save_as_action.triggered.connect(self._save_project_as)
        file_menu.addAction(save_as_action)

        file_menu.addSeparator()

        exit_action = QAction("退出", self)
        exit_action.setShortcut(QKeySequence.Quit)
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)

        help_menu = menu_bar.addMenu("帮助")

        about_action = QAction("关于", self)
        about_action.triggered.connect(self._show_about)
        help_menu.addAction(about_action)

    def _create_toolbar(self):
        toolbar = QToolBar("主工具栏")
        toolbar.setMovable(False)
        self.addToolBar(toolbar)

        new_action = QAction("新建", self)
        new_action.triggered.connect(self._new_project)
        toolbar.addAction(new_action)

        open_action = QAction("打开", self)
        open_action.triggered.connect(self._open_project)
        toolbar.addAction(open_action)

        save_action = QAction("保存", self)
        save_action.triggered.connect(self._save_project)
        toolbar.addAction(save_action)

        toolbar.addSeparator()

        project_name_label = QLabel(f"  项目: {self.project.project_name}  ")
        project_name_label.setStyleSheet("font-weight: bold; color: #333;")
        self.project_name_label = project_name_label
        toolbar.addWidget(project_name_label)

        toolbar.addSeparator()

        stats_label = QLabel()
        self.stats_label = stats_label
        toolbar.addWidget(stats_label)
        self._update_stats()

    def _create_central_widget(self):
        central_widget = QWidget()
        layout = QVBoxLayout(central_widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.tab_widget = QTabWidget()
        self.tab_widget.setTabPosition(QTabWidget.North)
        self.tab_widget.setIconSize(QSize(24, 24))

        self.import_widget = ImportWidget(self.project)
        self.import_widget.files_imported.connect(self._on_files_imported)
        self.tab_widget.addTab(self.import_widget, "📁 导入文件夹")

        self.organize_widget = OrganizeWidget(self.project)
        self.organize_widget.data_changed.connect(self._on_data_changed)
        self.tab_widget.addTab(self.organize_widget, "📚 整理卷册")

        self.print_widget = PrintWidget(self.project)
        self.tab_widget.addTab(self.print_widget, "🖨️ 打印目录")

        self.tab_widget.currentChanged.connect(self._on_tab_changed)

        layout.addWidget(self.tab_widget)
        self.setCentralWidget(central_widget)

    def _create_statusbar(self):
        status_bar = QStatusBar()
        self.setStatusBar(status_bar)
        self.status_label = QLabel("就绪")
        status_bar.addWidget(self.status_label)

    def _on_files_imported(self, files):
        self._update_stats()
        total = len(self.project.imported_files)
        self.status_label.setText(f"已导入 {total} 个文件")

    def _on_data_changed(self):
        self._update_stats()
        self.print_widget.refresh()

    def _on_tab_changed(self, index: int):
        if index == 1:
            self.organize_widget.refresh()
        elif index == 2:
            self.print_widget.refresh()

    def _update_stats(self):
        total_files = len(self.project.imported_files)
        total_pages = sum(v.total_pages for v in self.project.volumes)
        assigned_files = sum(v.total_files for v in self.project.volumes)
        unassigned = len(self.project.unassigned_files)
        text = f" | 总文件: {total_files} | 已分配: {assigned_files} | 未分配: {unassigned} | 总页数: {total_pages} "
        self.stats_label.setText(text)

    def _new_project(self):
        reply = QMessageBox.question(
            self, "新建项目",
            "当前项目未保存的更改将会丢失，确定要新建项目吗？",
            QMessageBox.Yes | QMessageBox.No
        )
        if reply == QMessageBox.Yes:
            self._init_project()
            self._reload_widgets()
            self.project_name_label.setText(f"  项目: {self.project.project_name}  ")
            self._update_stats()
            self.status_label.setText("已创建新项目")

    def _open_project(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self, "打开项目", os.path.expanduser("~"),
            "竣工资料项目 (*.gzjson)"
        )
        if not file_path:
            return
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.project = Project.from_dict(data)
            self._current_file_path = file_path
            self._reload_widgets()
            self.project_name_label.setText(f"  项目: {self.project.project_name}  ")
            self._update_stats()
            self.status_label.setText(f"已打开项目: {os.path.basename(file_path)}")
        except Exception as e:
            QMessageBox.critical(self, "错误", f"打开项目失败: {e}")

    def _save_project(self):
        if not self._current_file_path:
            self._save_project_as()
            return
        try:
            data = self.project.to_dict()
            with open(self._current_file_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            self.status_label.setText(f"项目已保存到: {os.path.basename(self._current_file_path)}")
        except Exception as e:
            QMessageBox.critical(self, "错误", f"保存项目失败: {e}")

    def _save_project_as(self):
        default_name = f"{self.project.project_name}.gzjson"
        file_path, _ = QFileDialog.getSaveFileName(
            self, "保存项目", os.path.expanduser(f"~/{default_name}"),
            "竣工资料项目 (*.gzjson)"
        )
        if not file_path:
            return
        if not file_path.endswith(".gzjson"):
            file_path += ".gzjson"
        try:
            self._current_file_path = file_path
            data = self.project.to_dict()
            with open(file_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            self.status_label.setText(f"项目已保存到: {os.path.basename(file_path)}")
        except Exception as e:
            QMessageBox.critical(self, "错误", f"保存项目失败: {e}")

    def _reload_widgets(self):
        current_index = self.tab_widget.currentIndex()

        while self.tab_widget.count() > 0:
            self.tab_widget.removeTab(0)

        self.import_widget = ImportWidget(self.project)
        self.import_widget.files_imported.connect(self._on_files_imported)
        self.tab_widget.insertTab(0, self.import_widget, "📁 导入文件夹")

        self.organize_widget = OrganizeWidget(self.project)
        self.organize_widget.data_changed.connect(self._on_data_changed)
        self.tab_widget.insertTab(1, self.organize_widget, "📚 整理卷册")

        self.print_widget = PrintWidget(self.project)
        self.tab_widget.insertTab(2, self.print_widget, "🖨️ 打印目录")

        if current_index < self.tab_widget.count():
            self.tab_widget.setCurrentIndex(current_index)

    def _show_about(self):
        QMessageBox.about(
            self, "关于",
            "<h3>竣工资料组卷助手</h3>"
            "<p>版本 1.0.0</p>"
            "<p>专为小型工程项目资料员设计的本地离线组卷工具</p>"
            "<p>功能：</p>"
            "<ul>"
            "<li>📁 智能扫描文件夹，自动检测重复文件和缺少签字页</li>"
            "<li>📚 拖拽式卷册管理，支持文件分组</li>"
            "<li>🖨️ 一键生成封面、脊背标签和卷内目录</li>"
            "</ul>"
        )

    def closeEvent(self, event):
        reply = QMessageBox.question(
            self, "退出",
            "确定要退出吗？未保存的更改将会丢失。",
            QMessageBox.Yes | QMessageBox.No
        )
        if reply == QMessageBox.Yes:
            event.accept()
        else:
            event.ignore()
