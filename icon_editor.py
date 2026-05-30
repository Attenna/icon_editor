#!/usr/bin/env python3
from __future__ import annotations

import argparse
import configparser
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from core import (
    ReplacementAsset,
    ThemeIconEntry,
    auto_match_replacements,
    export_icon_theme_package,
    load_theme_metadata,
    normalize_text,
    sanitize_theme_name,
    scan_replacement_files,
    scan_theme_icons,
    summary_for_theme,
)

PREVIEW_SIZE = 120
DEFAULT_OUTPUT_ROOT = Path.home() / ".local" / "share" / "icons"
IMAGE_MAGICK_BIN = shutil.which("convert") or shutil.which("magick")
SUPPORTED_DIRECT_PREVIEW_EXTENSIONS = {".png", ".gif", ".ppm", ".pgm", ".xpm"}
SUPPORTED_MAGICK_PREVIEW_EXTENSIONS = {".jpg", ".jpeg", ".webp", ".svg"}
SYSTEM_ICON_ROOTS = [
    Path.home() / ".local" / "share" / "icons",
    Path.home() / ".icons",
    Path("/usr/local/share/icons"),
    Path("/usr/share/icons"),
]
COMMON_REPLACEMENT_DIRS = [
    Path.home() / "Pictures",
    Path.home() / "Downloads",
]
DESKTOP_ENTRY_DIRS = [
    Path("/usr/share/applications"),
    Path.home() / ".local" / "share" / "applications",
    Path("/var/lib/snapd/desktop/applications"),
]
KNOWN_ICON_CATEGORIES = [
    "actions",
    "animations",
    "apps",
    "categories",
    "devices",
    "emblems",
    "emotes",
    "mimetypes",
    "places",
    "preferences",
    "status",
    "panel",
]


@dataclass(frozen=True)
class VisibleItem:
    index: int
    label: str


@dataclass(frozen=True)
class ThemeCandidate:
    display_name: str
    path: Path


@dataclass(frozen=True)
class ReplacementDirCandidate:
    display_name: str
    path: Path


@dataclass(frozen=True)
class ExternalAppEntry:
    app_name: str
    icon_name: str
    icon_stem: str
    source: str


def discover_system_icon_themes() -> list[ThemeCandidate]:
    candidates: dict[str, Path] = {}
    for root in SYSTEM_ICON_ROOTS:
        if not root.exists() or not root.is_dir():
            continue
        for child in root.iterdir():
            if not child.is_dir():
                continue
            if not (child / "index.theme").exists():
                continue
            try:
                metadata = load_theme_metadata(child)
                title = metadata.name.strip() if metadata.name.strip() else child.name
            except Exception:
                title = child.name
            display_name = f"{title} [{child.name}]"
            candidates.setdefault(display_name, child)
    return [ThemeCandidate(display_name=name, path=path) for name, path in sorted(candidates.items(), key=lambda item: item[0].lower())]


def _has_image_file(folder: Path) -> bool:
    if not folder.exists() or not folder.is_dir():
        return False
    allowed = SUPPORTED_DIRECT_PREVIEW_EXTENSIONS | SUPPORTED_MAGICK_PREVIEW_EXTENSIONS
    try:
        for item in folder.rglob("*"):
            if item.is_file() and item.suffix.lower() in allowed:
                return True
    except (PermissionError, OSError):
        return False
    return False


def discover_replacement_dirs(project_root: Path) -> list[ReplacementDirCandidate]:
    candidates: dict[str, Path] = {}

    def add_candidate(path: Path, label: str) -> None:
        if path.exists() and path.is_dir() and _has_image_file(path):
            candidates.setdefault(label, path)

    for common in COMMON_REPLACEMENT_DIRS:
        add_candidate(common, f"{common.name} ({common})")

    for folder in [
        project_root / "assets",
        project_root / "images",
        project_root / "icons",
        project_root / "resources",
        project_root / "smartisan_icons",
    ]:
        add_candidate(folder, f"项目目录 {folder.name} ({folder})")

    for child in project_root.iterdir():
        if not child.is_dir() or child.name.startswith("."):
            continue
        if _has_image_file(child):
            add_candidate(child, f"项目子目录 {child.name} ({child})")

    return [ReplacementDirCandidate(display_name=name, path=path) for name, path in sorted(candidates.items(), key=lambda item: item[0].lower())]


def infer_icon_category(entry: ThemeIconEntry) -> str:
    parts = entry.relative_path.as_posix().split("/")
    for segment in parts:
        normalized = normalize_text(segment)
        if normalized in KNOWN_ICON_CATEGORIES:
            return segment.lower()
    if len(parts) >= 2:
        return parts[-2].lower()
    return "other"


def _read_desktop_entry(path: Path) -> tuple[str, str] | None:
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    parser.optionxform = str
    try:
        parser.read(path, encoding="utf-8")
    except Exception:
        return None

    if not parser.has_section("Desktop Entry"):
        return None

    section = parser["Desktop Entry"]
    if section.get("Type", "").strip() != "Application":
        return None
    if section.get("NoDisplay", "").strip().lower() == "true":
        return None
    if section.get("Hidden", "").strip().lower() == "true":
        return None

    name = section.get("Name", "").strip()
    icon = section.get("Icon", "").strip()
    if not name or not icon:
        return None
    return name, icon


def _stem_from_icon_name(icon_name: str) -> str:
    icon_path = Path(icon_name)
    if icon_path.is_absolute():
        return icon_path.stem
    return Path(icon_name).stem


def discover_installed_apps() -> list[ExternalAppEntry]:
    apps: list[ExternalAppEntry] = []
    seen: set[tuple[str, str]] = set()

    for directory in DESKTOP_ENTRY_DIRS:
        if not directory.exists() or not directory.is_dir():
            continue

        source = "snap" if "snapd" in directory.as_posix() else "apt"
        for desktop_file in sorted(directory.glob("*.desktop"), key=lambda item: item.name.lower()):
            parsed = _read_desktop_entry(desktop_file)
            if parsed is None:
                continue
            app_name, icon_name = parsed
            icon_stem = _stem_from_icon_name(icon_name)
            if not icon_stem:
                continue
            dedupe_key = (app_name.lower(), icon_stem.lower())
            if dedupe_key in seen:
                continue
            seen.add(dedupe_key)
            apps.append(
                ExternalAppEntry(
                    app_name=app_name,
                    icon_name=icon_name,
                    icon_stem=icon_stem,
                    source=source,
                )
            )

    return sorted(apps, key=lambda item: (item.app_name.lower(), item.icon_stem.lower()))


class IconThemeBuilderWindow(QMainWindow):
    def __init__(
        self,
        base_theme: str | None = None,
        replacements: str | None = None,
        output_root: str | None = None,
        output_name: str | None = None,
    ) -> None:
        super().__init__()
        self.setWindowTitle("图标主题构建器")
        self.resize(1500, 940)
        self.setMinimumSize(1220, 780)

        self.base_theme_dir: Path | None = None
        self.replacement_dir: Path | None = None
        self.output_root_dir: Path = Path(output_root).expanduser() if output_root else DEFAULT_OUTPUT_ROOT
        self.output_theme_name: str = output_name or "MyCustomTheme"
        self.theme_icons: list[ThemeIconEntry] = []
        self.replacements: list[ReplacementAsset] = []
        self.external_apps: list[ExternalAppEntry] = []
        self.mapping: dict[str, Path] = {}
        self.visible_base_items: list[VisibleItem] = []
        self.visible_replacement_items: list[VisibleItem] = []
        self.system_themes: list[ThemeCandidate] = []
        self.system_theme_lookup: dict[str, Path] = {}
        self.replacement_dir_candidates: list[ReplacementDirCandidate] = []
        self.replacement_dir_lookup: dict[str, Path] = {}
        self.project_root = Path(__file__).resolve().parent
        self.category_counts: dict[str, int] = {}

        self.base_theme_text = base_theme or ""
        self.replacement_dir_text = replacements or ""
        self.output_root_text = str(self.output_root_dir)
        self.output_name_text = self.output_theme_name

        self.preview_cache: dict[str, QPixmap] = {}
        self.base_list_restore_scroll = 0
        self.base_list_restore_stem: str | None = None
        self.replacement_list_restore_scroll = 0
        self.replacement_list_restore_stem: str | None = None
        self.external_apps_restore_scroll = 0
        self.external_apps_restore_stem: str | None = None

        self._build_ui()
        self._wire_signals()
        self.refresh_system_theme_list(select_first_if_empty=True)
        self.refresh_replacement_dir_list(select_first_if_empty=True)
        self.scan_installed_apps()
        self.scan_all()

    def _build_ui(self) -> None:
        central = QWidget(self)
        self.setCentralWidget(central)

        root = QVBoxLayout(central)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(10)

        self.header = QLabel("图标主题构建器")
        self.header.setObjectName("headerTitle")
        self.status_label = QLabel("正在自动搜索系统图标主题与替换目录...")
        self.status_label.setWordWrap(True)

        head_frame = QFrame()
        head_layout = QVBoxLayout(head_frame)
        head_layout.addWidget(self.header)
        head_layout.addWidget(self.status_label)
        root.addWidget(head_frame)

        settings_frame = QFrame()
        settings = QGridLayout(settings_frame)
        settings.setContentsMargins(10, 10, 10, 10)
        settings.setHorizontalSpacing(10)
        settings.setVerticalSpacing(8)

        self.system_theme_combo = QComboBox()
        self.system_theme_combo.addItem("未发现主题")
        self.system_theme_refresh = QPushButton("自动搜索")

        self.replacement_dir_combo = QComboBox()
        self.replacement_dir_combo.addItem("未发现目录")
        self.replacement_dir_refresh = QPushButton("自动搜索")

        self.base_theme_edit = QLineEdit(self.base_theme_text)
        self.base_theme_pick = QPushButton("选择")
        self.replacement_edit = QLineEdit(self.replacement_dir_text)
        self.replacement_pick = QPushButton("选择")
        self.output_root_edit = QLineEdit(self.output_root_text)
        self.output_root_pick = QPushButton("选择")
        self.output_name_edit = QLineEdit(self.output_name_text)

        self._row(settings, 0, "系统图标主题", self.system_theme_combo, self.system_theme_refresh)
        self._row(settings, 1, "常用替换目录", self.replacement_dir_combo, self.replacement_dir_refresh)
        self._row(settings, 2, "基底图标包目录", self.base_theme_edit, self.base_theme_pick)
        self._row(settings, 3, "替换图标目录", self.replacement_edit, self.replacement_pick)
        self._row(settings, 4, "输出目录", self.output_root_edit, self.output_root_pick)
        self._row(settings, 5, "输出主题名称", self.output_name_edit, None)

        root.addWidget(settings_frame)

        button_bar = QHBoxLayout()
        self.scan_button = QPushButton("重新扫描")
        self.scan_apps_button = QPushButton("扫描系统应用")
        self.auto_match_button = QPushButton("自动匹配")
        self.assign_button = QPushButton("应用替换")
        self.clear_button = QPushButton("移除替换")
        self.export_button = QPushButton("保存新图标包")
        for w in [self.scan_button, self.scan_apps_button, self.auto_match_button, self.assign_button, self.clear_button, self.export_button]:
            button_bar.addWidget(w)
        button_bar.addStretch(1)
        root.addLayout(button_bar)

        splitter = QSplitter(Qt.Horizontal)
        left = QFrame()
        center = QFrame()
        right = QFrame()
        splitter.addWidget(left)
        splitter.addWidget(center)
        splitter.addWidget(right)
        splitter.setSizes([560, 380, 560])
        root.addWidget(splitter, 1)

        left_layout = QVBoxLayout(left)
        left_layout.addWidget(QLabel("基底图标"))
        filter_row = QHBoxLayout()
        self.base_category_combo = QComboBox()
        self.base_category_combo.addItem("全部分类")
        self.only_unreplaced_check = QCheckBox("仅看未替换")
        self.base_search_edit = QLineEdit()
        self.base_search_edit.setPlaceholderText("搜索基底图标")
        filter_row.addWidget(self.base_category_combo, 1)
        filter_row.addWidget(self.only_unreplaced_check)
        filter_row.addWidget(self.base_search_edit, 2)
        left_layout.addLayout(filter_row)
        self.base_list = QListWidget()
        self.base_list.setIconSize(QSize(48, 48))
        left_layout.addWidget(self.base_list, 1)

        left_layout.addWidget(QLabel("扩展应用（Snap/Apt）"))
        self.external_app_search_edit = QLineEdit()
        self.external_app_search_edit.setPlaceholderText("搜索系统应用")
        left_layout.addWidget(self.external_app_search_edit)
        self.external_app_list = QListWidget()
        self.external_app_list.setIconSize(QSize(32, 32))
        self.external_app_list.setMinimumHeight(180)
        left_layout.addWidget(self.external_app_list)

        center_layout = QVBoxLayout(center)
        center_layout.addWidget(QLabel("预览与映射"))
        self.base_preview = QLabel("选择一个基底图标")
        self.base_preview.setAlignment(Qt.AlignCenter)
        self.base_preview.setMinimumHeight(220)
        center_layout.addWidget(self.base_preview)
        self.base_info = QLabel("未选择")
        self.base_info.setWordWrap(True)
        center_layout.addWidget(self.base_info)

        self.replacement_preview = QLabel("选择一个替换图标")
        self.replacement_preview.setAlignment(Qt.AlignCenter)
        self.replacement_preview.setMinimumHeight(220)
        center_layout.addWidget(self.replacement_preview)
        self.replacement_info = QLabel("未选择")
        self.replacement_info.setWordWrap(True)
        center_layout.addWidget(self.replacement_info)

        right_layout = QVBoxLayout(right)
        right_layout.addWidget(QLabel("替换素材"))
        self.replacement_search_edit = QLineEdit()
        self.replacement_search_edit.setPlaceholderText("搜索替换素材")
        right_layout.addWidget(self.replacement_search_edit)
        self.replacement_list = QListWidget()
        self.replacement_list.setIconSize(QSize(48, 48))
        right_layout.addWidget(self.replacement_list, 1)

        self.setStyleSheet(
            """
            QWidget { background: #101419; color: #e8edf2; font-size: 13px; }
            QFrame { background: #171c23; border: 1px solid #29313d; border-radius: 10px; }
            QLabel#headerTitle { font-size: 24px; font-weight: 700; }
            QLineEdit, QListWidget, QComboBox {
                background: #121720;
                border: 1px solid #2d3745;
                border-radius: 8px;
                padding: 6px;
            }
            QPushButton {
                background: #2f7cf6;
                border: none;
                border-radius: 8px;
                padding: 7px 12px;
                color: white;
            }
            QPushButton:hover { background: #3d8af7; }
            QPushButton:disabled { background: #3a4658; color: #96a2b2; }
            QListWidget::item:selected { background: #244c88; }
            """
        )

    def _row(self, layout: QGridLayout, row: int, label: str, editor: QWidget, button: QWidget | None) -> None:
        layout.addWidget(QLabel(label), row, 0)
        layout.addWidget(editor, row, 1)
        if button is not None:
            layout.addWidget(button, row, 2)
        layout.setColumnStretch(1, 1)

    def _wire_signals(self) -> None:
        self.system_theme_refresh.clicked.connect(lambda: self.refresh_system_theme_list(False))
        self.replacement_dir_refresh.clicked.connect(lambda: self.refresh_replacement_dir_list(False))
        self.system_theme_combo.currentTextChanged.connect(self.on_system_theme_selected)
        self.replacement_dir_combo.currentTextChanged.connect(self.on_replacement_dir_selected)

        self.base_theme_pick.clicked.connect(self.choose_base_theme)
        self.replacement_pick.clicked.connect(self.choose_replacement_dir)
        self.output_root_pick.clicked.connect(self.choose_output_root)

        self.scan_button.clicked.connect(self.scan_all)
        self.scan_apps_button.clicked.connect(self.scan_installed_apps)
        self.auto_match_button.clicked.connect(self.auto_match)
        self.assign_button.clicked.connect(self.assign_selected)
        self.clear_button.clicked.connect(self.clear_selected)
        self.export_button.clicked.connect(self.export_theme)

        self.base_search_edit.textChanged.connect(self.refresh_base_list)
        self.base_category_combo.currentTextChanged.connect(self.refresh_base_list)
        self.only_unreplaced_check.toggled.connect(self.refresh_base_list)
        self.replacement_search_edit.textChanged.connect(self.refresh_replacement_list)
        self.external_app_search_edit.textChanged.connect(self.refresh_external_app_list)

        self.base_list.currentRowChanged.connect(self.on_base_selected)
        self.replacement_list.currentRowChanged.connect(self.on_replacement_selected)
        self.replacement_list.itemDoubleClicked.connect(lambda *_: self.assign_selected())
        self.external_app_list.currentRowChanged.connect(self.on_external_app_selected)

    def refresh_system_theme_list(self, select_first_if_empty: bool = False) -> None:
        self.system_themes = discover_system_icon_themes()
        self.system_theme_lookup = {item.display_name: item.path for item in self.system_themes}

        self.system_theme_combo.blockSignals(True)
        self.system_theme_combo.clear()
        if not self.system_themes:
            self.system_theme_combo.addItem("未发现主题")
            self.system_theme_combo.blockSignals(False)
            return

        for item in self.system_themes:
            self.system_theme_combo.addItem(item.display_name)
        self.system_theme_combo.blockSignals(False)

        if select_first_if_empty and not self.base_theme_edit.text().strip():
            self.base_theme_edit.setText(str(self.system_themes[0].path))

    def refresh_replacement_dir_list(self, select_first_if_empty: bool = False) -> None:
        self.replacement_dir_candidates = discover_replacement_dirs(self.project_root)
        self.replacement_dir_lookup = {item.display_name: item.path for item in self.replacement_dir_candidates}

        self.replacement_dir_combo.blockSignals(True)
        self.replacement_dir_combo.clear()
        if not self.replacement_dir_candidates:
            self.replacement_dir_combo.addItem("未发现目录")
            self.replacement_dir_combo.blockSignals(False)
            return

        for item in self.replacement_dir_candidates:
            self.replacement_dir_combo.addItem(item.display_name)
        self.replacement_dir_combo.blockSignals(False)

        if select_first_if_empty and not self.replacement_edit.text().strip():
            self.replacement_edit.setText(str(self.replacement_dir_candidates[0].path))

    def on_system_theme_selected(self, selected: str) -> None:
        path = self.system_theme_lookup.get(selected)
        if path is None:
            return
        self.base_theme_edit.setText(str(path))
        self.scan_all()

    def on_replacement_dir_selected(self, selected: str) -> None:
        path = self.replacement_dir_lookup.get(selected)
        if path is None:
            return
        self.replacement_edit.setText(str(path))
        self.scan_all()

    def choose_base_theme(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "选择基底图标包", self.base_theme_edit.text() or str(Path.home()))
        if folder:
            self.base_theme_edit.setText(folder)
            self.scan_all()

    def choose_replacement_dir(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "选择替换图标目录", self.replacement_edit.text() or str(Path.home()))
        if folder:
            self.replacement_edit.setText(folder)
            self.scan_all()

    def choose_output_root(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "选择输出目录", self.output_root_edit.text() or str(DEFAULT_OUTPUT_ROOT))
        if folder:
            self.output_root_edit.setText(folder)
            self.output_root_dir = Path(folder)

    def scan_installed_apps(self) -> None:
        self.external_apps = discover_installed_apps()
        self.refresh_external_app_list()
        self.update_status()
        self.update_buttons()

    def refresh_external_app_list(self) -> None:
        self.external_apps_restore_scroll = self.external_app_list.verticalScrollBar().value()
        previous = self.current_external_app_entry()
        self.external_apps_restore_stem = previous.icon_stem if previous is not None else None

        search = normalize_text(self.external_app_search_edit.text())
        self.external_app_list.blockSignals(True)
        self.external_app_list.clear()

        for index, app in enumerate(self.external_apps):
            haystack = normalize_text(f"{app.app_name} {app.icon_name} {app.icon_stem} {app.source}")
            if search and search not in haystack:
                continue
            label = f"{app.app_name} [{app.source}] -> {app.icon_stem}\n{app.icon_name}"
            item = QListWidgetItem(label)
            item.setData(Qt.UserRole, index)
            self.external_app_list.addItem(item)

        if self.external_apps_restore_stem is not None:
            for row in range(self.external_app_list.count()):
                item = self.external_app_list.item(row)
                if item is None:
                    continue
                index = item.data(Qt.UserRole)
                if isinstance(index, int) and 0 <= index < len(self.external_apps):
                    if self.external_apps[index].icon_stem == self.external_apps_restore_stem:
                        self.external_app_list.setCurrentRow(row)
                        break

        self.external_app_list.verticalScrollBar().setValue(self.external_apps_restore_scroll)
        self.external_app_list.blockSignals(False)

    def current_external_app_entry(self) -> ExternalAppEntry | None:
        item = self.external_app_list.currentItem()
        if item is None:
            return None
        index = item.data(Qt.UserRole)
        if isinstance(index, int) and 0 <= index < len(self.external_apps):
            return self.external_apps[index]
        return None

    def on_external_app_selected(self, _: int) -> None:
        app = self.current_external_app_entry()
        if app is None:
            self.update_buttons()
            return

        # Keep one active target source to avoid ambiguous replace actions.
        self.base_list.blockSignals(True)
        self.base_list.clearSelection()
        self.base_list.blockSignals(False)

        self.base_info.setText(
            f"扩展应用：{app.app_name}\n来源：{app.source}\n图标键：{app.icon_name}\n目标 stem：{app.icon_stem}\n当前替换：{self.mapping.get(app.icon_stem).name if app.icon_stem in self.mapping else '未替换'}"
        )
        self.base_preview.setPixmap(QPixmap())
        self.base_preview.setText(f"第三方应用\n{app.app_name}")
        self.update_buttons()

    def scan_all(self) -> None:
        self.output_theme_text = self.output_name_edit.text().strip() or "MyCustomTheme"

        base_theme = Path(self.base_theme_edit.text()).expanduser() if self.base_theme_edit.text().strip() else None
        replacement_dir = Path(self.replacement_edit.text()).expanduser() if self.replacement_edit.text().strip() else None

        self.base_theme_dir = base_theme if base_theme and base_theme.exists() else None
        self.replacement_dir = replacement_dir if replacement_dir and replacement_dir.exists() else None

        self.theme_icons = scan_theme_icons(self.base_theme_dir) if self.base_theme_dir else []
        self.replacements = scan_replacement_files(self.replacement_dir) if self.replacement_dir else []

        self.refresh_category_combo()
        self.refresh_base_list()
        self.refresh_replacement_list()
        self.update_status()
        self.update_buttons()

    def _category_combo_key(self) -> str | None:
        return self.base_category_combo.currentData()

    def _category_label(self, category: str, count: int) -> str:
        return f"{category} ({count})"

    def _remember_base_list_state(self) -> None:
        self.base_list_restore_scroll = self.base_list.verticalScrollBar().value()
        current = self.current_base_entry()
        self.base_list_restore_stem = current.stem if current is not None else None

    def _restore_base_list_state(self) -> None:
        if self.base_list_restore_stem is not None:
            for row in range(self.base_list.count()):
                item = self.base_list.item(row)
                if item is None:
                    continue
                index = item.data(Qt.UserRole)
                if isinstance(index, int) and 0 <= index < len(self.theme_icons):
                    if self.theme_icons[index].stem == self.base_list_restore_stem:
                        self.base_list.setCurrentRow(row)
                        break
        self.base_list.verticalScrollBar().setValue(self.base_list_restore_scroll)

    def _remember_replacement_list_state(self) -> None:
        self.replacement_list_restore_scroll = self.replacement_list.verticalScrollBar().value()
        current = self.current_replacement()
        self.replacement_list_restore_stem = current.label if current is not None else None

    def _restore_replacement_list_state(self) -> None:
        if self.replacement_list_restore_stem is not None:
            for row in range(self.replacement_list.count()):
                item = self.replacement_list.item(row)
                if item is None:
                    continue
                index = item.data(Qt.UserRole)
                if isinstance(index, int) and 0 <= index < len(self.replacements):
                    if self.replacements[index].label == self.replacement_list_restore_stem:
                        self.replacement_list.setCurrentRow(row)
                        break
        self.replacement_list.verticalScrollBar().setValue(self.replacement_list_restore_scroll)

    def _sync_replacement_selection(self, replacement_path: Path | None) -> None:
        if replacement_path is None:
            return
        for row in range(self.replacement_list.count()):
            item = self.replacement_list.item(row)
            if item is None:
                continue
            index = item.data(Qt.UserRole)
            if isinstance(index, int) and 0 <= index < len(self.replacements):
                if self.replacements[index].path == replacement_path:
                    self.replacement_list.setCurrentRow(row)
                    self.replacement_list.scrollToItem(item, QListWidget.PositionAtCenter)
                    break

    def refresh_category_combo(self) -> None:
        current_key = self._category_combo_key()
        counts: dict[str, int] = {}
        for entry in self.theme_icons:
            category = infer_icon_category(entry)
            counts[category] = counts.get(category, 0) + 1

        self.category_counts = counts
        categories = sorted(counts.items(), key=lambda item: (-item[1], item[0].lower()))
        self.base_category_combo.blockSignals(True)
        self.base_category_combo.clear()
        self.base_category_combo.addItem(f"全部分类 ({len(self.theme_icons)})", "")
        for category, count in categories:
            self.base_category_combo.addItem(self._category_label(category, count), category)
        if current_key is not None:
            index = self.base_category_combo.findData(current_key)
            if index >= 0:
                self.base_category_combo.setCurrentIndex(index)
        self.base_category_combo.blockSignals(False)

    def _load_pixmap(self, path: Path, size: int = PREVIEW_SIZE) -> QPixmap:
        cache_key = f"{path}:{size}"
        if cache_key in self.preview_cache:
            return self.preview_cache[cache_key]

        pixmap = QPixmap(str(path))
        if pixmap.isNull() and path.suffix.lower() in SUPPORTED_MAGICK_PREVIEW_EXTENSIONS and IMAGE_MAGICK_BIN:
            temp_file = Path(tempfile.gettempdir()) / f"icon_editor_{abs(hash(cache_key))}.png"
            if not temp_file.exists():
                subprocess.run(
                    [IMAGE_MAGICK_BIN, str(path), "-background", "none", "-resize", f"{size}x{size}", str(temp_file)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                )
            pixmap = QPixmap(str(temp_file)) if temp_file.exists() else QPixmap()

        if pixmap.isNull():
            pixmap = QPixmap(size, size)
            pixmap.fill(Qt.darkGray)

        pixmap = pixmap.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.preview_cache[cache_key] = pixmap
        return pixmap

    def refresh_base_list(self) -> None:
        self._remember_base_list_state()
        search = normalize_text(self.base_search_edit.text())
        selected_category = self._category_combo_key() or ""
        unreplaced_only = self.only_unreplaced_check.isChecked()

        self.visible_base_items = []
        self.base_list.blockSignals(True)
        self.base_list.clear()

        previous_scroll = self.base_list_restore_scroll

        for index, entry in enumerate(self.theme_icons):
            category = infer_icon_category(entry)
            if selected_category and category != selected_category:
                continue

            haystack = normalize_text(f"{entry.stem} {entry.relative_path.as_posix()} {category}")
            if search and search not in haystack:
                continue

            mapped = self.mapping.get(entry.stem)
            if unreplaced_only and mapped is not None:
                continue

            mapped_name = mapped.name if mapped else "未替换"
            label = f"[{category}] {entry.stem} -> {mapped_name}\n{entry.relative_path.as_posix()}"
            self.visible_base_items.append(VisibleItem(index=index, label=label))

            item = QListWidgetItem(label)
            item.setData(Qt.UserRole, index)
            item.setIcon(QIcon(self._load_pixmap(entry.absolute_path, 48)))
            self.base_list.addItem(item)

        if self.base_list.count() == 0:
            self.base_preview.setText("选择一个基底图标")
            self.base_preview.setPixmap(QPixmap())
            self.base_info.setText("未选择")

        self.base_list.verticalScrollBar().setValue(previous_scroll)
        self._restore_base_list_state()
        self.base_list.blockSignals(False)
        self.on_base_selected(self.base_list.currentRow())

    def refresh_replacement_list(self) -> None:
        self._remember_replacement_list_state()
        search = normalize_text(self.replacement_search_edit.text())
        self.visible_replacement_items = []
        self.replacement_list.blockSignals(True)
        self.replacement_list.clear()

        for index, entry in enumerate(self.replacements):
            haystack = normalize_text(f"{entry.label} {entry.path.stem} {entry.path.name}")
            if search and search not in haystack:
                continue

            label = f"{entry.label}\n{entry.path.name}"
            self.visible_replacement_items.append(VisibleItem(index=index, label=label))

            item = QListWidgetItem(label)
            item.setData(Qt.UserRole, index)
            item.setIcon(QIcon(self._load_pixmap(entry.path, 48)))
            self.replacement_list.addItem(item)

        if self.replacement_list.count() == 0:
            self.replacement_preview.setText("选择一个替换图标")
            self.replacement_preview.setPixmap(QPixmap())
            self.replacement_info.setText("未选择")

        self._restore_replacement_list_state()
        self.replacement_list.blockSignals(False)
        self.on_replacement_selected(self.replacement_list.currentRow())

    def current_base_entry(self) -> ThemeIconEntry | None:
        item = self.base_list.currentItem()
        if item is None:
            return None
        index = item.data(Qt.UserRole)
        if isinstance(index, int) and 0 <= index < len(self.theme_icons):
            return self.theme_icons[index]
        return None

    def current_replacement(self) -> ReplacementAsset | None:
        item = self.replacement_list.currentItem()
        if item is None:
            return None
        index = item.data(Qt.UserRole)
        if isinstance(index, int) and 0 <= index < len(self.replacements):
            return self.replacements[index]
        return None

    def on_base_selected(self, _: int) -> None:
        entry = self.current_base_entry()
        if entry is None:
            self.base_preview.setText("选择一个基底图标")
            self.base_preview.setPixmap(QPixmap())
            self.base_info.setText("未选择")
            self.update_buttons()
            return

        self.external_app_list.blockSignals(True)
        self.external_app_list.clearSelection()
        self.external_app_list.blockSignals(False)

        pix = self._load_pixmap(entry.absolute_path, 180)
        self.base_preview.setPixmap(pix)
        self.base_preview.setText("")

        mapped = self.mapping.get(entry.stem)
        category = infer_icon_category(entry)
        self.base_info.setText(
            f"分类：{category}\n图标名称：{entry.stem}\n相对路径：{entry.relative_path.as_posix()}\n当前替换：{mapped.name if mapped else '未替换'}"
        )
        self._sync_replacement_selection(mapped)
        self.update_buttons()

    def _current_target_stem(self) -> str | None:
        external = self.current_external_app_entry()
        if external is not None:
            return external.icon_stem
        base = self.current_base_entry()
        if base is not None:
            return base.stem
        return None

    def on_replacement_selected(self, _: int) -> None:
        entry = self.current_replacement()
        if entry is None:
            self.replacement_preview.setText("选择一个替换图标")
            self.replacement_preview.setPixmap(QPixmap())
            self.replacement_info.setText("未选择")
            self.update_buttons()
            return

        pix = self._load_pixmap(entry.path, 180)
        self.replacement_preview.setPixmap(pix)
        self.replacement_preview.setText("")
        self.replacement_info.setText(f"替换名称：{entry.label}\n文件名：{entry.path.name}")
        self.update_buttons()

    def update_buttons(self) -> None:
        target_stem = self._current_target_stem()
        has_target = target_stem is not None
        has_replacement = self.current_replacement() is not None
        self.assign_button.setEnabled(has_target and has_replacement)
        if target_stem is not None and target_stem in self.mapping:
            self.assign_button.setText("更新替换")
            self.clear_button.setEnabled(True)
        else:
            self.assign_button.setText("应用替换")
            self.clear_button.setEnabled(False)
        self.auto_match_button.setEnabled(bool(self.theme_icons and self.replacements))
        self.export_button.setEnabled(bool(self.base_theme_dir and self.output_name_edit.text().strip()))

    def assign_selected(self) -> None:
        target_stem = self._current_target_stem()
        replacement = self.current_replacement()
        if target_stem is None or replacement is None:
            QMessageBox.information(self, "提示", "先选择一个目标图标（主题图标或扩展应用）和一个替换图标。")
            return

        self.mapping[target_stem] = replacement.path
        self.refresh_base_list()
        self.refresh_replacement_list()
        self.refresh_external_app_list()
        self.update_status()

    def clear_selected(self) -> None:
        target_stem = self._current_target_stem()
        if target_stem is None:
            return
        self.mapping.pop(target_stem, None)
        self.refresh_base_list()
        self.refresh_replacement_list()
        self.refresh_external_app_list()
        self.update_status()

    def auto_match(self) -> None:
        if not self.theme_icons or not self.replacements:
            QMessageBox.information(self, "提示", "请先扫描基底图标包和替换目录。")
            return

        auto = auto_match_replacements(self.theme_icons, self.replacements)
        self.mapping.update(auto)
        self.refresh_base_list()
        self.refresh_replacement_list()
        self.update_status()
        QMessageBox.information(self, "自动匹配", f"已自动匹配 {len(auto)} 个图标。")

    def export_theme(self) -> None:
        if self.base_theme_dir is None:
            QMessageBox.warning(self, "提示", "请先选择基底图标包。")
            return

        theme_name = self.output_name_edit.text().strip()
        if not theme_name:
            QMessageBox.warning(self, "提示", "请输入输出主题名称。")
            return

        output_root = Path(self.output_root_edit.text()).expanduser()
        if not output_root.exists():
            QMessageBox.warning(self, "提示", "输出目录不存在。")
            return

        target_dir = output_root / sanitize_theme_name(theme_name)
        overwrite = False
        if target_dir.exists():
            reply = QMessageBox.question(self, "覆盖确认", f"输出主题已存在:\n{target_dir}\n\n是否覆盖？")
            if reply != QMessageBox.Yes:
                return
            overwrite = True

        try:
            exported = export_icon_theme_package(
                base_theme_dir=self.base_theme_dir,
                output_root=output_root,
                theme_name=theme_name,
                replacements=self.mapping,
                theme_comment=f"Generated from {self.base_theme_dir.name}",
                overwrite=overwrite,
            )
        except Exception as exc:
            QMessageBox.critical(self, "保存失败", str(exc))
            return

        QMessageBox.information(self, "完成", f"图标包已导出到:\n{exported}")
        self.update_status()

    def update_status(self) -> None:
        if self.base_theme_dir is None:
            self.status_label.setText(
                f"已自动发现 {len(self.system_themes)} 个系统图标主题，{len(self.replacement_dir_candidates)} 个常用替换目录，{len(self.external_apps)} 个第三方应用图标。"
            )
            return

        self.status_label.setText(
            f"{summary_for_theme(self.base_theme_dir)} | 已替换 {len(self.mapping)} 个图标 | 扩展应用 {len(self.external_apps)} 项 | 输出主题: {self.output_name_edit.text().strip() or '未命名'} | 当前：{self._current_target_stem() or '未选择目标'}"
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="icon-editor", description="Build a new Linux icon theme from an existing base theme.")
    parser.add_argument("--base-theme", help="Path to the base icon theme directory")
    parser.add_argument("--replacements", help="Directory with replacement icon assets")
    parser.add_argument("--output-root", default=str(DEFAULT_OUTPUT_ROOT), help="Destination root directory for the new theme")
    parser.add_argument("--output-name", default="MyCustomTheme", help="Name of the generated icon theme")
    args = parser.parse_args(argv)

    app = QApplication(sys.argv)
    window = IconThemeBuilderWindow(
        base_theme=args.base_theme,
        replacements=args.replacements,
        output_root=args.output_root,
        output_name=args.output_name,
    )
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
