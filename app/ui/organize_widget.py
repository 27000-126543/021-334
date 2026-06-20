from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QSplitter, QTreeWidget, QTreeWidgetItem,
    QListWidget, QListWidgetItem, QPushButton, QInputDialog, QMessageBox,
    QMenu, QToolBar, QLabel, QAbstractItemView, QLineEdit, QDialog, QFormLayout
)
from PySide6.QtCore import Qt, Signal, QMimeData
from PySide6.QtGui import QAction, QColor, QIcon, QDrag
import uuid
from typing import List, Optional
from ..models import Project, Volume, VolumeItem, DocumentFile, FileGroup, FileStatus


class VolumeTreeWidget(QTreeWidget):
    volume_changed = Signal()

    def __init__(self, project: Project):
        super().__init__()
        self.project = project
        self.setHeaderLabels(["卷册名称", "页数", "文件数"])
        self.setColumnWidth(0, 300)
        self.setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.InternalMove)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_context_menu)
        self.itemDoubleClicked.connect(self._rename_volume)
        self.itemClicked.connect(self._on_volume_clicked)
        self._populate_tree()

    def _populate_tree(self):
        self.clear()
        for volume in self.project.volumes:
            self._add_volume_item(volume, None)
        self.expandAll()

    def _add_volume_item(self, volume: Volume, parent: Optional[QTreeWidgetItem]):
        item = QTreeWidgetItem(parent)
        item.setText(0, volume.volume_name)
        item.setText(1, str(volume.total_pages))
        item.setText(2, str(volume.total_files))
        item.setData(0, Qt.UserRole, volume)
        item.setFlags(item.flags() | Qt.ItemIsDropEnabled)
        for child in volume.children:
            self._add_volume_item(child, item)
        return item

    def _show_context_menu(self, position):
        item = self.itemAt(position)
        menu = QMenu(self)

        add_root_action = QAction("新增卷册", self)
        add_root_action.triggered.connect(lambda: self._add_volume(None))
        menu.addAction(add_root_action)

        if item:
            volume = item.data(0, Qt.UserRole)
            add_child_action = QAction("新增子卷册", self)
            add_child_action.triggered.connect(lambda: self._add_volume(volume))
            menu.addAction(add_child_action)

            rename_action = QAction("重命名", self)
            rename_action.triggered.connect(lambda: self._rename_volume(item, 0))
            menu.addAction(rename_action)

            delete_action = QAction("删除卷册", self)
            delete_action.triggered.connect(lambda: self._delete_volume(volume, item))
            menu.addAction(delete_action)

        menu.exec(self.viewport().mapToGlobal(position))

    def _add_volume(self, parent_volume: Optional[Volume]):
        name, ok = QInputDialog.getText(self, "新增卷册", "请输入卷册名称:")
        if ok and name.strip():
            volume = Volume(
                volume_id=str(uuid.uuid4()),
                volume_name=name.strip(),
                parent_id=parent_volume.volume_id if parent_volume else None
            )
            if parent_volume:
                parent_volume.children.append(volume)
            else:
                self.project.volumes.append(volume)
            self._populate_tree()
            self.volume_changed.emit()

    def _rename_volume(self, item: QTreeWidgetItem, column: int):
        volume = item.data(0, Qt.UserRole)
        if not volume:
            return
        name, ok = QInputDialog.getText(
            self, "重命名", "请输入新名称:", text=volume.volume_name
        )
        if ok and name.strip():
            volume.volume_name = name.strip()
            item.setText(0, name.strip())
            self.volume_changed.emit()

    def _delete_volume(self, volume: Volume, item: QTreeWidgetItem):
        reply = QMessageBox.question(
            self, "确认删除",
            f"确定要删除卷册 '{volume.volume_name}' 吗？\n卷册中的文件将移回未分配列表。",
            QMessageBox.Yes | QMessageBox.No
        )
        if reply == QMessageBox.Yes:
            self._move_files_to_unassigned(volume)
            if volume.parent_id:
                parent = self.project.find_volume_by_id(volume.parent_id)
                if parent:
                    parent.children.remove(volume)
            else:
                self.project.volumes.remove(volume)
            self._populate_tree()
            self.volume_changed.emit()

    def _move_files_to_unassigned(self, volume: Volume):
        for item in volume.items:
            if item.is_group:
                for f in item.content.files:
                    if f not in self.project.unassigned_files:
                        self.project.unassigned_files.append(f)
            else:
                if item.content not in self.project.unassigned_files:
                    self.project.unassigned_files.append(item.content)
        for child in volume.children:
            self._move_files_to_unassigned(child)

    def _on_volume_clicked(self, item: QTreeWidgetItem, column: int):
        volume = item.data(0, Qt.UserRole)
        if volume:
            organize_widget = self._find_organize_widget()
            if organize_widget:
                organize_widget.show_volume_items(volume)

    def _find_organize_widget(self):
        widget = self.parent()
        while widget:
            if isinstance(widget, OrganizeWidget):
                return widget
            widget = widget.parent()
        return None

    def refresh(self):
        self._populate_tree()

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat("application/x-documentfile") or \
           event.mimeData().hasFormat("application/x-volumeitem"):
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if event.mimeData().hasFormat("application/x-documentfile") or \
           event.mimeData().hasFormat("application/x-volumeitem"):
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event):
        item = self.itemAt(event.position().toPoint())
        if not item:
            event.ignore()
            return

        volume = item.data(0, Qt.UserRole)
        if not volume:
            event.ignore()
            return

        mime_data = event.mimeData()

        if mime_data.hasFormat("application/x-documentfile"):
            file_path = bytes(mime_data.data("application/x-documentfile")).decode()
            doc_file = self.project.find_file_by_path(file_path)
            if doc_file:
                self._add_file_to_volume(doc_file, volume)
                event.acceptProposedAction()
                self.volume_changed.emit()
                return

        elif mime_data.hasFormat("application/x-volumeitem"):
            item_data = bytes(mime_data.data("application/x-volumeitem")).decode()
            source_volume_id, item_id = item_data.split("|")
            source_volume = self.project.find_volume_by_id(source_volume_id)
            if source_volume:
                source_item = None
                for vi in source_volume.items:
                    if vi.item_id == item_id:
                        source_item = vi
                        break
                if source_item and source_volume.volume_id != volume.volume_id:
                    source_volume.items.remove(source_item)
                    volume.items.append(source_item)
                    self.project.recalculate_all_page_numbers()
                    event.acceptProposedAction()
                    self._populate_tree()
                    self.volume_changed.emit()
                    return

        super().dropEvent(event)

    def _add_file_to_volume(self, doc_file: DocumentFile, volume: Volume):
        if doc_file in self.project.unassigned_files:
            self.project.unassigned_files.remove(doc_file)
        volume_item = VolumeItem(
            item_id=str(uuid.uuid4()),
            content=doc_file
        )
        volume.items.append(volume_item)
        self.project.recalculate_all_page_numbers()
        self._populate_tree()


class UnassignedListWidget(QListWidget):
    files_moved = Signal()

    def __init__(self, project: Project):
        super().__init__()
        self.project = project
        self.setDragEnabled(True)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_context_menu)
        self.itemDoubleClicked.connect(self._open_file)
        self.refresh()

    def refresh(self):
        self.clear()
        for doc_file in self.project.unassigned_files:
            item = QListWidgetItem(self._get_item_text(doc_file))
            item.setData(Qt.UserRole, doc_file)
            if doc_file.status == FileStatus.DUPLICATE:
                item.setForeground(QColor("#e74c3c"))
            elif doc_file.status == FileStatus.MISSING_SIGNATURE:
                item.setForeground(QColor("#f39c12"))
            self.addItem(item)

    def _get_item_text(self, doc_file: DocumentFile) -> str:
        status = ""
        if doc_file.status == FileStatus.DUPLICATE:
            status = " [重复]"
        elif doc_file.status == FileStatus.MISSING_SIGNATURE:
            status = " [缺签字]"
        return f"{doc_file.file_name} ({doc_file.page_count}页){status}"

    def _show_context_menu(self, position):
        item = self.itemAt(position)
        if not item:
            return
        doc_file = item.data(Qt.UserRole)
        menu = QMenu(self)

        open_action = QAction("打开文件", self)
        open_action.triggered.connect(lambda: self._open_file(item))
        menu.addAction(open_action)

        if len(self.selectedItems()) >= 2:
            group_action = QAction("合并为组", self)
            group_action.triggered.connect(self._create_group_from_selected)
            menu.addAction(group_action)

        menu.exec(self.viewport().mapToGlobal(position))

    def _open_file(self, item: QListWidgetItem):
        import os
        doc_file = item.data(Qt.UserRole)
        try:
            if os.name == "nt":
                os.startfile(doc_file.file_path)
        except Exception as e:
            QMessageBox.warning(self, "警告", f"无法打开文件: {e}")

    def _create_group_from_selected(self):
        items = self.selectedItems()
        if len(items) < 2:
            return
        files = []
        for item in items:
            doc_file = item.data(Qt.UserRole)
            if doc_file:
                files.append(doc_file)
        if not files:
            return
        name, ok = QInputDialog.getText(self, "创建组", "请输入组名称:")
        if ok:
            group = FileGroup(
                group_id=str(uuid.uuid4()),
                group_name=name.strip() or "未命名组",
                files=files
            )
            for f in files:
                if f in self.project.unassigned_files:
                    self.project.unassigned_files.remove(f)
            volume_item = VolumeItem(
                item_id=str(uuid.uuid4()),
                content=group
            )
            volume_dialog = SelectVolumeDialog(self.project, self)
            if volume_dialog.exec() == QDialog.Accepted:
                target_volume = volume_dialog.get_selected_volume()
                if target_volume:
                    target_volume.items.append(volume_item)
                    self.project.recalculate_all_page_numbers()
                    self.refresh()
                    self.files_moved.emit()

    def startDrag(self, supportedActions):
        items = self.selectedItems()
        if not items:
            return
        item = items[0]
        doc_file = item.data(Qt.UserRole)
        if not doc_file:
            return
        drag = QDrag(self)
        mime_data = QMimeData()
        mime_data.setData("application/x-documentfile", doc_file.file_path.encode())
        mime_data.setText(doc_file.file_name)
        drag.setMimeData(mime_data)
        drag.exec(Qt.MoveAction)
        self.refresh()


class VolumeItemsListWidget(QListWidget):
    items_changed = Signal()

    def __init__(self, project: Project):
        super().__init__()
        self.project = project
        self.current_volume: Optional[Volume] = None
        self.setAcceptDrops(True)
        self.setDragEnabled(True)
        self.setDragDropMode(QAbstractItemView.InternalMove)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_context_menu)
        self.itemDoubleClicked.connect(self._open_item)

    def set_volume(self, volume: Volume):
        self.current_volume = volume
        self.refresh()

    def refresh(self):
        self.clear()
        if not self.current_volume:
            return
        for i, volume_item in enumerate(self.current_volume.items):
            text = self._get_item_text(i + 1, volume_item)
            item = QListWidgetItem(text)
            item.setData(Qt.UserRole, volume_item)
            if volume_item.is_group:
                item.setBackground(QColor("#e8f4f8"))
            self.addItem(item)

    def _get_item_text(self, index: int, volume_item: VolumeItem) -> str:
        page_info = f"第{volume_item.start_page}-{volume_item.end_page}页" if volume_item.page_count > 1 else f"第{volume_item.start_page}页"
        if volume_item.is_group:
            return f"{index}. [组] {volume_item.content.group_name} ({len(volume_item.content.files)}个文件, {volume_item.page_count}页) - {page_info}"
        else:
            return f"{index}. {volume_item.content.file_name} ({volume_item.page_count}页) - {page_info}"

    def _show_context_menu(self, position):
        item = self.itemAt(position)
        if not item or not self.current_volume:
            return
        volume_item = item.data(Qt.UserRole)
        menu = QMenu(self)

        open_action = QAction("打开", self)
        open_action.triggered.connect(lambda: self._open_item(item))
        menu.addAction(open_action)

        if not volume_item.is_group:
            group_with_action = QAction("与其他文件合并成组", self)
            group_with_action.triggered.connect(lambda: self._group_with(item))
            menu.addAction(group_with_action)
        else:
            ungroup_action = QAction("拆分组", self)
            ungroup_action.triggered.connect(lambda: self._ungroup(volume_item))
            menu.addAction(ungroup_action)

            rename_group_action = QAction("重命名组", self)
            rename_group_action.triggered.connect(lambda: self._rename_group(volume_item))
            menu.addAction(rename_group_action)

        menu.addSeparator()

        move_up_action = QAction("上移", self)
        move_up_action.triggered.connect(lambda: self._move_item(item, -1))
        menu.addAction(move_up_action)

        move_down_action = QAction("下移", self)
        move_down_action.triggered.connect(lambda: self._move_item(item, 1))
        menu.addAction(move_down_action)

        menu.addSeparator()

        remove_action = QAction("移出卷册", self)
        remove_action.triggered.connect(lambda: self._remove_item(volume_item))
        menu.addAction(remove_action)

        menu.exec(self.viewport().mapToGlobal(position))

    def _open_item(self, item: QListWidgetItem):
        import os
        volume_item = item.data(Qt.UserRole)
        if volume_item.is_group:
            files = volume_item.content.files
        else:
            files = [volume_item.content]
        for f in files:
            try:
                if os.name == "nt":
                    os.startfile(f.file_path)
            except Exception as e:
                QMessageBox.warning(self, "警告", f"无法打开文件: {e}")

    def _group_with(self, item: QListWidgetItem):
        if not self.current_volume:
            return
        selected_items = self.selectedItems()
        if len(selected_items) < 2:
            QMessageBox.information(self, "提示", "请选择至少2个文件进行分组")
            return
        files = []
        for si in selected_items:
            vi = si.data(Qt.UserRole)
            if not vi.is_group:
                files.append(vi.content)
        if len(files) < 2:
            QMessageBox.information(self, "提示", "请选择至少2个文件进行分组")
            return
        name, ok = QInputDialog.getText(self, "创建组", "请输入组名称:")
        if ok:
            group = FileGroup(
                group_id=str(uuid.uuid4()),
                group_name=name.strip() or "未命名组",
                files=files
            )
            new_volume_item = VolumeItem(
                item_id=str(uuid.uuid4()),
                content=group
            )
            first_index = self.current_volume.items.index(selected_items[0].data(Qt.UserRole))
            for si in selected_items:
                vi = si.data(Qt.UserRole)
                if vi in self.current_volume.items:
                    self.current_volume.items.remove(vi)
            self.current_volume.items.insert(first_index, new_volume_item)
            self.project.recalculate_all_page_numbers()
            self.refresh()
            self.items_changed.emit()

    def _ungroup(self, volume_item: VolumeItem):
        if not volume_item.is_group or not self.current_volume:
            return
        reply = QMessageBox.question(
            self, "确认", "确定要拆分组吗？组内文件将恢复为独立文件。",
            QMessageBox.Yes | QMessageBox.No
        )
        if reply == QMessageBox.Yes:
            index = self.current_volume.items.index(volume_item)
            self.current_volume.items.remove(volume_item)
            for i, f in enumerate(volume_item.content.files):
                vi = VolumeItem(
                    item_id=str(uuid.uuid4()),
                    content=f
                )
                self.current_volume.items.insert(index + i, vi)
            self.project.recalculate_all_page_numbers()
            self.refresh()
            self.items_changed.emit()

    def _rename_group(self, volume_item: VolumeItem):
        if not volume_item.is_group:
            return
        name, ok = QInputDialog.getText(
            self, "重命名组", "请输入新名称:", text=volume_item.content.group_name
        )
        if ok and name.strip():
            volume_item.content.group_name = name.strip()
            self.refresh()
            self.items_changed.emit()

    def _move_item(self, item: QListWidgetItem, direction: int):
        if not self.current_volume:
            return
        volume_item = item.data(Qt.UserRole)
        index = self.current_volume.items.index(volume_item)
        new_index = index + direction
        if 0 <= new_index < len(self.current_volume.items):
            self.current_volume.items.pop(index)
            self.current_volume.items.insert(new_index, volume_item)
            self.project.recalculate_all_page_numbers()
            self.refresh()
            self.setCurrentRow(new_index)
            self.items_changed.emit()

    def _remove_item(self, volume_item: VolumeItem):
        if not self.current_volume:
            return
        reply = QMessageBox.question(
            self, "确认", "确定要将此文件/组移出卷册吗？",
            QMessageBox.Yes | QMessageBox.No
        )
        if reply == QMessageBox.Yes:
            if volume_item in self.current_volume.items:
                self.current_volume.items.remove(volume_item)
            if volume_item.is_group:
                for f in volume_item.content.files:
                    if f not in self.project.unassigned_files:
                        self.project.unassigned_files.append(f)
            else:
                if volume_item.content not in self.project.unassigned_files:
                    self.project.unassigned_files.append(volume_item.content)
            self.project.recalculate_all_page_numbers()
            self.refresh()
            self.items_changed.emit()

    def dropEvent(self, event):
        if not self.current_volume:
            event.ignore()
            return

        mime_data = event.mimeData()

        if mime_data.hasFormat("application/x-documentfile"):
            file_path = bytes(mime_data.data("application/x-documentfile")).decode()
            doc_file = self.project.find_file_by_path(file_path)
            if doc_file:
                if doc_file in self.project.unassigned_files:
                    self.project.unassigned_files.remove(doc_file)
                volume_item = VolumeItem(
                    item_id=str(uuid.uuid4()),
                    content=doc_file
                )
                self.current_volume.items.append(volume_item)
                self.project.recalculate_all_page_numbers()
                self.refresh()
                self.items_changed.emit()
                event.acceptProposedAction()
                return

        super().dropEvent(event)


class SelectVolumeDialog(QDialog):
    def __init__(self, project: Project, parent=None):
        super().__init__(parent)
        self.project = project
        self.selected_volume = None
        self.setWindowTitle("选择目标卷册")
        self.resize(400, 500)
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabel("卷册")
        for volume in self.project.volumes:
            self._add_volume_item(volume, None)
        self.tree.expandAll()
        self.tree.itemDoubleClicked.connect(self._on_item_double_clicked)
        layout.addWidget(self.tree)

        btn_layout = QHBoxLayout()
        ok_btn = QPushButton("确定")
        ok_btn.clicked.connect(self._on_ok)
        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addStretch()
        btn_layout.addWidget(ok_btn)
        btn_layout.addWidget(cancel_btn)
        layout.addLayout(btn_layout)

    def _add_volume_item(self, volume: Volume, parent: Optional[QTreeWidgetItem]):
        item = QTreeWidgetItem(parent)
        item.setText(0, volume.volume_name)
        item.setData(0, Qt.UserRole, volume)
        for child in volume.children:
            self._add_volume_item(child, item)

    def _on_item_double_clicked(self, item: QTreeWidgetItem, column: int):
        self._on_ok()

    def _on_ok(self):
        item = self.tree.currentItem()
        if item:
            self.selected_volume = item.data(0, Qt.UserRole)
            self.accept()
        else:
            QMessageBox.warning(self, "警告", "请选择一个卷册")

    def get_selected_volume(self) -> Optional[Volume]:
        return self.selected_volume


class OrganizeWidget(QWidget):
    data_changed = Signal()

    def __init__(self, project: Project):
        super().__init__()
        self.project = project
        self._init_ui()
        self._refresh_unassigned()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)

        toolbar = QToolBar()
        layout.addWidget(toolbar)

        add_volume_action = QAction("新增卷册", self)
        add_volume_action.triggered.connect(self._add_root_volume)
        toolbar.addAction(add_volume_action)

        recalc_action = QAction("重新计算页码", self)
        recalc_action.triggered.connect(self._recalculate_pages)
        toolbar.addAction(recalc_action)

        info_label = QLabel("提示：从左侧拖拽文件到中间卷册，右侧显示卷内文件顺序")
        info_label.setStyleSheet("color: #666; padding: 5px;")
        toolbar.addWidget(info_label)

        splitter = QSplitter(Qt.Horizontal)
        layout.addWidget(splitter, 1)

        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.addWidget(QLabel("未分配文件："))
        self.unassigned_list = UnassignedListWidget(self.project)
        self.unassigned_list.files_moved.connect(self._on_files_moved)
        left_layout.addWidget(self.unassigned_list)
        splitter.addWidget(left_widget)

        middle_widget = QWidget()
        middle_layout = QVBoxLayout(middle_widget)
        middle_layout.setContentsMargins(0, 0, 0, 0)
        middle_layout.addWidget(QLabel("卷册结构："))
        self.volume_tree = VolumeTreeWidget(self.project)
        self.volume_tree.volume_changed.connect(self._on_volume_changed)
        middle_layout.addWidget(self.volume_tree)
        splitter.addWidget(middle_widget)

        right_widget = QWidget()
        right_layout = QVBoxLayout(right_widget)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.addWidget(QLabel("卷内文件："))
        self.volume_items_list = VolumeItemsListWidget(self.project)
        self.volume_items_list.items_changed.connect(self._on_items_changed)
        right_layout.addWidget(self.volume_items_list)
        splitter.addWidget(right_widget)

        splitter.setStretchFactor(0, 2)
        splitter.setStretchFactor(1, 3)
        splitter.setStretchFactor(2, 4)
        splitter.setSizes([200, 250, 350])

    def _add_root_volume(self):
        name, ok = QInputDialog.getText(self, "新增卷册", "请输入卷册名称:")
        if ok and name.strip():
            volume = Volume(
                volume_id=str(uuid.uuid4()),
                volume_name=name.strip()
            )
            self.project.volumes.append(volume)
            self.volume_tree.refresh()
            self.data_changed.emit()

    def _recalculate_pages(self):
        self.project.recalculate_all_page_numbers()
        self.volume_tree.refresh()
        self.volume_items_list.refresh()
        QMessageBox.information(self, "完成", "页码已重新计算")

    def show_volume_items(self, volume: Volume):
        self.volume_items_list.set_volume(volume)

    def _refresh_unassigned(self):
        assigned_paths = set()
        for volume in self.project.volumes:
            self._collect_assigned_paths(volume, assigned_paths)
        for f in self.project.imported_files:
            if f.file_path not in assigned_paths and f not in self.project.unassigned_files:
                self.project.unassigned_files.append(f)
        to_remove = []
        for f in self.project.unassigned_files:
            if f.file_path in assigned_paths:
                to_remove.append(f)
        for f in to_remove:
            self.project.unassigned_files.remove(f)
        self.unassigned_list.refresh()

    def _collect_assigned_paths(self, volume: Volume, paths: set):
        for item in volume.items:
            if item.is_group:
                for f in item.content.files:
                    paths.add(f.file_path)
            else:
                paths.add(item.content.file_path)
        for child in volume.children:
            self._collect_assigned_paths(child, paths)

    def _on_files_moved(self):
        self.volume_tree.refresh()
        self.volume_items_list.refresh()
        self._refresh_unassigned()
        self.data_changed.emit()

    def _on_volume_changed(self):
        self._refresh_unassigned()
        self.volume_items_list.refresh()
        self.data_changed.emit()

    def _on_items_changed(self):
        self.volume_tree.refresh()
        self.data_changed.emit()

    def refresh(self):
        self._refresh_unassigned()
        self.volume_tree.refresh()
        self.volume_items_list.refresh()
