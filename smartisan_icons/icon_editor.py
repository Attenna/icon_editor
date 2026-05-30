#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio
from PyQt5.QtCore import Qt, QSize
from PyQt5.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PyQt5.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QFileDialog,
    QFrame,
    QGroupBox,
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
    QAbstractItemView,
)


SUPPORTED_EXTENSIONS = {".png", ".svg", ".jpg", ".jpeg", ".webp"}
PREVIEW_SIZE = 88
DEFAULT_THEME_NAME = "Smartisan-Yaru-Blue"
DEFAULT_SOURCE_DIR = Path(__file__).resolve().parent
APP_OVERRIDES_START = "# >>> APP_ICON_OVERRIDES START >>>"
APP_OVERRIDES_END = "# <<< APP_ICON_OVERRIDES END <<<"
IMAGE_MAGICK_BIN = shutil.which("convert") or shutil.which("magick")


@dataclass
class AppEntry:
    desktop_file: str
    app_name: str
    icon_key: str
    target_name: str
    replacement_stem: str = ""


@dataclass
class ReplacementEntry:
    path: Path
    display_label: str


def normalize_text(value: str) -> str:
    normalized = value.lower().strip()
    normalized = normalized.replace("（", "").replace("）", "")
    normalized = normalized.replace(" ", "")
    normalized = normalized.replace("-", "")
    normalized = normalized.replace("_", "")
    normalized = normalized.replace(".", "")
    normalized = re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "", normalized)
    return normalized


def strip_version_suffix(text: str) -> str:
    cleaned = text
    while True:
        next_cleaned = re.sub(r"(?:[_-](?:v|V)?\d+(?:\.\d+)*(?:[_-]\d{4,})?)$", "", cleaned)
        if next_cleaned == cleaned:
            break
        cleaned = next_cleaned
    return cleaned.strip(" _-.")


def source_label_from_stem(stem: str) -> str:
    label = stem.replace(".icon", "")
    return strip_version_suffix(label) or stem


def scan_replacement_files(folder: Path) -> list[ReplacementEntry]:
    if not folder.exists():
        return []

    entries: list[ReplacementEntry] = []
    for path in sorted(folder.iterdir(), key=lambda item: (item.stem.lower(), item.suffix.lower(), item.name.lower())):
        if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS:
            entries.append(ReplacementEntry(path=path, display_label=source_label_from_stem(path.stem)))
    return entries


def render_preview_for_file(path: Path, size: int = PREVIEW_SIZE) -> QPixmap:
    if not path.exists():
        return placeholder_pixmap(path.stem, size)

    if path.suffix.lower() == ".svg":
        cached = Path(tempfile.gettempdir()) / f"icon_editor_{hashlib.sha1(str(path).encode('utf-8')).hexdigest()}.png"
        if IMAGE_MAGICK_BIN and not cached.exists():
            subprocess.run(
                [IMAGE_MAGICK_BIN, str(path), "-background", "none", "-resize", f"{size}x{size}", str(cached)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
        if cached.exists():
            pixmap = QPixmap(str(cached))
        else:
            pixmap = QPixmap()
    else:
        pixmap = QPixmap(str(path))

    if pixmap.isNull():
        return placeholder_pixmap(path.stem, size)
    return pixmap.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)


def render_preview_for_icon(icon_key: str, size: int = PREVIEW_SIZE) -> QPixmap:
    if not icon_key:
        return placeholder_pixmap("无图标", size)

    path = Path(icon_key)
    if path.is_absolute() and path.exists():
        return render_preview_for_file(path, size)

    icon = QIcon.fromTheme(icon_key)
    if icon.isNull():
        return placeholder_pixmap(icon_key, size)
    return icon.pixmap(size, size)


def placeholder_pixmap(label: str, size: int) -> QPixmap:
    pixmap = QPixmap(size, size)
    pixmap.fill(QColor("#2b2f36"))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(QColor("#c5ced9"))
    font = QFont()
    font.setBold(True)
    font.setPointSize(8)
    painter.setFont(font)
    painter.drawText(pixmap.rect().adjusted(6, 6, -6, -6), Qt.AlignCenter | Qt.TextWordWrap, label)
    painter.end()
    return pixmap


def discover_system_apps() -> list[AppEntry]:
    entries_by_target: dict[str, AppEntry] = {}
    try:
        apps = Gio.AppInfo.get_all()
    except Exception:
        apps = []

    for app in apps:
        try:
            filename = app.get_filename()
            if not filename or not filename.endswith(".desktop"):
                continue

            app_name = app.get_display_name() or app.get_name() or Path(filename).stem
            icon = app.get_icon()
            icon_key = icon.to_string() if icon else ""
            target_name = icon_key if icon_key and not Path(icon_key).is_absolute() else Path(filename).stem
            if target_name in entries_by_target:
                continue

            entries_by_target[target_name] = AppEntry(
                desktop_file=filename,
                app_name=app_name,
                icon_key=icon_key,
                target_name=target_name,
            )
        except Exception:
            continue

    return sorted(entries_by_target.values(), key=lambda item: (item.app_name.lower(), item.target_name.lower()))


def load_overrides_from_build_script(build_script_path: Path) -> dict[str, dict[str, str]]:
    if not build_script_path.exists():
        return {}

    try:
        content = build_script_path.read_text(encoding="utf-8")
    except Exception:
        return {}

    match = re.search(
        rf"{re.escape(APP_OVERRIDES_START)}\n(.*?)\n{re.escape(APP_OVERRIDES_END)}",
        content,
        flags=re.S,
    )
    if not match:
        return {}

    try:
        raw_lines = []
        for line in match.group(1).splitlines():
            stripped = line.lstrip()
            if stripped.startswith("#"):
                stripped = stripped[1:]
                if stripped.startswith(" "):
                    stripped = stripped[1:]
            raw_lines.append(stripped)
        payload = json.loads("\n".join(raw_lines))
    except Exception:
        return {}

    result: dict[str, dict[str, str]] = {}
    for item in payload.get("mappings", []):
        target_name = str(item.get("target_name", "")).strip()
        if not target_name:
            continue
        result[target_name] = {
            "app_name": str(item.get("app_name", "")).strip(),
            "desktop_file": str(item.get("desktop_file", "")).strip(),
            "icon_key": str(item.get("icon_key", "")).strip(),
            "replacement_stem": str(item.get("replacement_stem", "")).strip(),
        }
    return result


def render_override_block(entries: list[dict[str, str]]) -> str:
    payload = {
        "theme_name": DEFAULT_THEME_NAME,
        "mappings": entries,
    }
    lines = [APP_OVERRIDES_START]
    for line in json.dumps(payload, ensure_ascii=False, indent=2).splitlines():
        lines.append(f"# {line}")
    lines.append(APP_OVERRIDES_END)
    return "\n".join(lines)


def build_preview_match_map(replacements: list[ReplacementEntry]) -> dict[str, ReplacementEntry]:
    return {normalize_text(item.display_label): item for item in replacements}


def is_offscreen_mode() -> bool:
    instance = QApplication.instance()
    return bool(instance and instance.platformName() == "offscreen")


def safe_backup_file(source_path: Path) -> None:
    backup_path = source_path.with_suffix(source_path.suffix + ".bak")
    try:
        shutil.copy2(source_path, backup_path)
    except Exception:
        pass


@dataclass
class SystemIconInfo:
    name: str
    path: Path
    theme: str
    size: str
    format: str


@dataclass
class IconMappingEntry:
    source_icon: Path
    target_name: str
    matched: bool
    source_name: str = ""


def get_current_icon_theme() -> str:
    """Get the current system's icon theme name via gsettings."""
    try:
        result = subprocess.run(
            ["gsettings", "get", "org.gnome.desktop.interface", "icon-theme"],
            capture_output=True,
            text=True,
            timeout=5
        )
        if result.returncode == 0:
            theme = result.stdout.strip().strip("'\"")
            return theme
    except Exception:
        pass
    return "Yaru"


def find_icons_in_theme(theme_name: str, icon_dirs: list[Path] = None) -> list[SystemIconInfo]:
    """Find all icons in a theme's apps directory."""
    icons = []
    
    if icon_dirs is None:
        icon_dirs = [
            Path("/usr/share/icons"),
            Path.home() / ".local/share/icons",
        ]
    
    for base_dir in icon_dirs:
        theme_dir = base_dir / theme_name
        if not theme_dir.exists():
            continue
        
        for size_dir in ["48x48/apps", "64x64/apps", "scalable/apps", "apps"]:
            apps_dir = theme_dir / size_dir
            if not apps_dir.exists():
                continue
            
            for icon_path in apps_dir.iterdir():
                if not icon_path.is_file():
                    continue
                
                suffix = icon_path.suffix.lower()
                if suffix not in SUPPORTED_EXTENSIONS:
                    continue
                
                icons.append(SystemIconInfo(
                    name=icon_path.stem,
                    path=icon_path,
                    theme=theme_name,
                    size=size_dir.split("/")[0] if "/" in size_dir else size_dir,
                    format=suffix[1:]
                ))
        
        break
    
    return icons


def match_icons_by_name(source_dir: Path, target_names: set[str]) -> dict[str, IconMappingEntry]:
    """Match icons from source directory to target names based on normalized names."""
    mappings = {}
    
    source_files = list(source_dir.iterdir()) if source_dir.exists() else []
    for source_path in source_files:
        if not source_path.is_file() or source_path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            continue
        
        source_stem = source_path.stem
        normalized_source = normalize_text(source_stem)
        
        for target_name in target_names:
            normalized_target = normalize_text(target_name)
            
            if normalized_source == normalized_target or normalized_source in normalized_target or normalized_target in normalized_source:
                mappings[target_name] = IconMappingEntry(
                    source_icon=source_path,
                    target_name=target_name,
                    matched=True,
                    source_name=source_stem
                )
                break
    
    return mappings


def build_icon_theme_package(
    source_dir: Path,
    output_dir: Path,
    theme_name: str = "CustomIconTheme",
    inherit_themes: list[str] = None
) -> tuple[int, int]:
    """Build an icon theme package from source icons.
    
    Returns (matched_count, total_count)
    """
    if inherit_themes is None:
        inherit_themes = [get_current_icon_theme(), "hicolor"]
    
    theme_root = output_dir / theme_name
    theme_root.mkdir(parents=True, exist_ok=True)
    
    (theme_root / "48x48" / "apps").mkdir(parents=True, exist_ok=True)
    (theme_root / "64x64" / "apps").mkdir(parents=True, exist_ok=True)
    (theme_root / "scalable" / "apps").mkdir(parents=True, exist_ok=True)
    
    current_theme = get_current_icon_theme()
    theme_icons = find_icons_in_theme(current_theme)
    
    target_names = {icon.name for icon in theme_icons}
    
    mappings = match_icons_by_name(source_dir, target_names)
    
    matched_count = 0
    total_count = len(mappings)
    
    for target_name, mapping in mappings.items():
        if not mapping.matched:
            continue
        
        source_ext = mapping.source_icon.suffix.lower()
        
        if source_ext == ".svg":
            target_path = theme_root / "scalable" / "apps" / f"{target_name}.svg"
        else:
            target_path = theme_root / "48x48" / "apps" / f"{target_name}.png"
        
        try:
            shutil.copy2(mapping.source_icon, target_path)
            matched_count += 1
        except Exception:
            pass
    
    index_content = f"""[Icon Theme]
Name={theme_name}
Comment=Custom icon theme generated from {source_dir.name}
Inherits={','.join(inherit_themes)}
Directories=48x48/apps,64x64/apps,scalable/apps

[48x48/apps]
Size=48
Type=Fixed
Context=Applications

[64x64/apps]
Size=64
Type=Fixed
Context=Applications

[scalable/apps]
Size=48
MinSize=16
MaxSize=512
Type=Scalable
Context=Applications
"""
    (theme_root / "index.theme").write_text(index_content, encoding="utf-8")
    
    return (matched_count, total_count)


def create_tarball(source_dir: Path, output_path: Path, theme_name: str = "icon-theme") -> bool:
    """Create a tarball archive of the icon theme."""
    import tarfile
    
    try:
        with tarfile.open(output_path, "w:gz") as tar:
            tar.add(source_dir, arcname=theme_name)
        return True
    except Exception:
        return False


class IconEditor(QMainWindow):
    def __init__(self, build_script_path: Path):
        super().__init__()
        self.build_script_path = build_script_path
        self.workspace_dir = build_script_path.parent
        self.source_dir = self.workspace_dir
        self.apps: list[AppEntry] = []
        self.filtered_indexes: list[int] = []
        self.replacements: list[ReplacementEntry] = []
        self.current_app_index: int | None = None
        self.current_replacement_index: int | None = None

        self.setWindowTitle("系统应用图标映射编辑器")
        self.resize(1500, 900)

        self.source_path_edit = QLineEdit(str(self.source_dir))
        self.build_path_edit = QLineEdit(str(self.build_script_path))
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("搜索应用名称、图标名或桌面文件")

        self.app_list = QListWidget()
        self.app_list.setIconSize(QSize(PREVIEW_SIZE, PREVIEW_SIZE))
        self.app_list.setSelectionMode(QAbstractItemView.SingleSelection)

        self.replacement_list = QListWidget()
        self.replacement_list.setIconSize(QSize(PREVIEW_SIZE, PREVIEW_SIZE))
        self.replacement_list.setSelectionMode(QAbstractItemView.SingleSelection)

        self.app_preview = QLabel("选择一个系统应用")
        self.app_preview.setAlignment(Qt.AlignCenter)
        self.app_preview.setMinimumHeight(240)
        self.app_preview.setStyleSheet("background:#1f232a;border:1px solid #3a4049;border-radius:10px;")

        self.replacement_preview = QLabel("选择一个替换图标")
        self.replacement_preview.setAlignment(Qt.AlignCenter)
        self.replacement_preview.setMinimumHeight(240)
        self.replacement_preview.setStyleSheet("background:#1f232a;border:1px solid #3a4049;border-radius:10px;")

        self.app_info = QLabel("未加载")
        self.app_info.setWordWrap(True)

        self.replacement_info = QLabel("未加载")
        self.replacement_info.setWordWrap(True)

        self.replace_selected_button = QPushButton("替换当前应用")
        self.replace_selected_button.clicked.connect(self.assign_current_replacement)
        self.replace_selected_button.setEnabled(False)

        self.clear_selected_button = QPushButton("清除映射")
        self.clear_selected_button.clicked.connect(self.clear_current_mapping)
        self.clear_selected_button.setEnabled(False)

        self.status_label = QLabel("")
        self.selection_hint = QLabel("先在左侧选应用，再在右侧选替换图标。")
        self.selection_hint.setStyleSheet("color:#9fa8b7;")
        self.selection_hint.setWordWrap(True)

        self._build_ui()
        self.reload_all()

    def _build_ui(self) -> None:
        central = QWidget()
        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(14, 14, 14, 14)
        root_layout.setSpacing(12)

        header = QFrame()
        header.setStyleSheet("QFrame{background:#171a1f;border:1px solid #2d333b;border-radius:12px;}")
        header_layout = QVBoxLayout(header)

        def add_row(label_text: str, line_edit: QLineEdit, handler) -> None:
            row = QHBoxLayout()
            label = QLabel(label_text)
            label.setMinimumWidth(120)
            button = QPushButton("选择")
            button.clicked.connect(handler)
            row.addWidget(label)
            row.addWidget(line_edit, 1)
            row.addWidget(button)
            header_layout.addLayout(row)

        add_row("替换图标目录", self.source_path_edit, self.browse_source_dir)
        add_row("build 脚本", self.build_path_edit, self.browse_build_script)
        header_layout.addWidget(self.search_edit)

        action_row = QHBoxLayout()
        self.reload_button = QPushButton("重新扫描")
        self.auto_match_button = QPushButton("自动匹配")
        self.assign_button = QPushButton("使用当前替换图标")
        self.save_button = QPushButton("保存到图标包")
        self.package_button = QPushButton("打包图标包")
        self.reload_button.clicked.connect(self.reload_all)
        self.auto_match_button.clicked.connect(self.auto_match)
        self.assign_button.clicked.connect(self.assign_current_replacement)
        self.save_button.clicked.connect(self.save_manifest)
        self.package_button.clicked.connect(self.open_package_dialog)
        action_row.addWidget(self.reload_button)
        action_row.addWidget(self.auto_match_button)
        action_row.addWidget(self.assign_button)
        action_row.addWidget(self.save_button)
        action_row.addWidget(self.package_button)
        action_row.addStretch(1)
        header_layout.addLayout(action_row)
        root_layout.addWidget(header)

        splitter = QSplitter(Qt.Horizontal)
        splitter.setChildrenCollapsible(False)

        left_panel = QFrame()
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.addWidget(QLabel("系统应用"))
        left_layout.addWidget(self.app_list, 1)
        splitter.addWidget(left_panel)

        middle_panel = QFrame()
        middle_layout = QVBoxLayout(middle_panel)
        middle_layout.setContentsMargins(0, 0, 0, 0)
        middle_layout.addWidget(self.app_preview)
        middle_layout.addWidget(self.app_info)
        middle_layout.addWidget(QLabel("当前选中的替换图标"))
        middle_layout.addWidget(self.replacement_preview)
        middle_layout.addWidget(self.replacement_info)
        button_row = QHBoxLayout()
        button_row.addWidget(self.replace_selected_button)
        button_row.addWidget(self.clear_selected_button)
        middle_layout.addLayout(button_row)
        middle_layout.addWidget(self.selection_hint)
        splitter.addWidget(middle_panel)

        right_panel = QFrame()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.addWidget(QLabel("替换图标"))
        right_layout.addWidget(self.replacement_list, 1)
        splitter.addWidget(right_panel)

        splitter.setSizes([560, 520, 420])
        root_layout.addWidget(splitter, 1)

        footer = QFrame()
        footer_layout = QHBoxLayout(footer)
        footer_layout.setContentsMargins(0, 0, 0, 0)
        footer_layout.addWidget(self.status_label, 1)
        root_layout.addWidget(footer)

        self.search_edit.textChanged.connect(self.refresh_app_list)
        self.app_list.currentRowChanged.connect(self.on_app_selected)
        self.replacement_list.itemSelectionChanged.connect(self.on_replacement_selected)
        self.replacement_list.itemDoubleClicked.connect(lambda _: self.assign_current_replacement())

        self.setCentralWidget(central)

    def browse_source_dir(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "选择替换图标目录", str(self.source_dir))
        if folder:
            self.source_dir = Path(folder).expanduser()
            self.source_path_edit.setText(str(self.source_dir))
            self.reload_replacements()

    def browse_build_script(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "选择 build 脚本",
            str(self.build_script_path),
            "Shell Script (*.sh);;All Files (*)",
        )
        if file_path:
            self.build_script_path = Path(file_path).expanduser()
            self.build_path_edit.setText(str(self.build_script_path))
            self.load_manifest_into_apps()

    def reload_all(self) -> None:
        self.source_dir = Path(self.source_path_edit.text()).expanduser()
        self.apps = discover_system_apps()
        self.reload_replacements()
        self.load_manifest_into_apps()
        self.refresh_app_list()

    def reload_replacements(self) -> None:
        self.replacements = scan_replacement_files(self.source_dir)
        self.replacement_list.clear()
        for index, entry in enumerate(self.replacements):
            item = QListWidgetItem()
            item.setData(Qt.UserRole, index)
            item.setIcon(QIcon(render_preview_for_file(entry.path)))
            item.setText(f"{entry.display_label}\n{entry.path.name}")
            self.replacement_list.addItem(item)
        self.status_label.setText(f"系统应用：{len(self.apps)} 个 | 替换图标：{len(self.replacements)} 个")

    def load_manifest_into_apps(self) -> None:
        manifest = load_overrides_from_build_script(self.build_script_path)
        for app in self.apps:
            existing = manifest.get(app.target_name)
            app.replacement_stem = existing.get("replacement_stem", "") if existing else ""

    def refresh_app_list(self) -> None:
        search_text = normalize_text(self.search_edit.text())
        previous_app_index = self.current_app_index
        self.app_list.blockSignals(True)
        self.app_list.clear()
        self.filtered_indexes = []

        for index, app in enumerate(self.apps):
            haystack = normalize_text(f"{app.app_name} {app.icon_key} {app.desktop_file} {app.target_name}")
            if search_text and search_text not in haystack:
                continue

            item = QListWidgetItem()
            item.setData(Qt.UserRole, index)
            item.setIcon(QIcon(render_preview_for_icon(app.icon_key)))
            replacement = app.replacement_stem or "未映射"
            item.setText(f"{app.app_name}\n{app.target_name} -> {replacement}")
            self.app_list.addItem(item)
            self.filtered_indexes.append(index)

        self.app_list.blockSignals(False)
        restored_row = None
        if previous_app_index is not None:
            for row, index in enumerate(self.filtered_indexes):
                if index == previous_app_index:
                    restored_row = row
                    break

        if restored_row is not None:
            self.app_list.setCurrentRow(restored_row)
        elif self.filtered_indexes:
            self.app_list.setCurrentRow(0)
        else:
            self.current_app_index = None
            self.app_info.setText("没有匹配的系统应用")
            self.app_preview.setText("没有匹配的系统应用")
        self.status_label.setText(f"系统应用：{len(self.apps)} 个 | 显示：{len(self.filtered_indexes)} 个 | 替换图标：{len(self.replacements)} 个")

    def current_app(self) -> AppEntry | None:
        if self.current_app_index is None:
            return None
        if self.current_app_index < 0 or self.current_app_index >= len(self.apps):
            return None
        return self.apps[self.current_app_index]

    def on_app_selected(self, row: int) -> None:
        if row < 0 or row >= self.app_list.count():
            self.current_app_index = None
            return

        item = self.app_list.item(row)
        if item is None:
            self.current_app_index = None
            return

        index = item.data(Qt.UserRole)
        if index is None:
            self.current_app_index = None
            return

        self.current_app_index = int(index)
        app = self.apps[self.current_app_index]
        self.app_preview.setPixmap(render_preview_for_icon(app.icon_key, size=180))
        self.app_info.setText(
            f"应用名称：{app.app_name}\n"
            f"图标键：{app.icon_key or '无'}\n"
            f"目标名：{app.target_name}\n"
            f"桌面文件：{Path(app.desktop_file).name}\n"
            f"当前替换：{app.replacement_stem or '未映射'}"
        )
        self.selection_hint.setText(f"当前应用：{app.app_name}。再选一个替换图标后点击替换按钮。")
        self.highlight_replacement(app.replacement_stem)
        self.update_replace_button_state()

    def highlight_replacement(self, replacement_stem: str) -> None:
        if not replacement_stem:
            self.replacement_preview.setText("选择一个替换图标")
            self.replacement_info.setText("未选择替换图标")
            self.current_replacement_index = None
            self.replacement_list.blockSignals(True)
            self.replacement_list.clearSelection()
            self.replacement_list.blockSignals(False)
            self.update_replace_button_state()
            return

        for row, entry in enumerate(self.replacements):
            if entry.path.stem == replacement_stem:
                self.current_replacement_index = row
                self.replacement_list.blockSignals(True)
                self.replacement_list.setCurrentRow(row)
                self.replacement_list.blockSignals(False)
                self.replacement_preview.setPixmap(render_preview_for_file(entry.path, size=180))
                self.replacement_info.setText(
                    f"替换名称：{entry.display_label}\n"
                    f"文件名：{entry.path.name}\n"
                    f"已绑定到当前系统应用"
                )
                self.selection_hint.setText(f"当前替换：{entry.path.stem}。点击替换按钮即可写入当前应用。")
                self.update_replace_button_state()
                return

        self.current_replacement_index = None
        self.replacement_preview.setText("当前绑定的替换图标不在目录中")
        self.replacement_info.setText(f"已绑定：{replacement_stem}\n但在当前替换目录里没找到")
        self.selection_hint.setText("当前映射已失效，可能是替换文件改名或移除。")
        self.update_replace_button_state()

    def on_replacement_selected(self) -> None:
        item = self.replacement_list.currentItem()
        if item is None:
            self.current_replacement_index = None
            self.update_replace_button_state()
            return

        index = item.data(Qt.UserRole)
        if index is None:
            self.current_replacement_index = None
            self.update_replace_button_state()
            return

        entry = self.replacements[int(index)]
        self.current_replacement_index = int(index)
        self.replacement_preview.setPixmap(render_preview_for_file(entry.path, size=180))
        self.replacement_info.setText(
            f"替换名称：{entry.display_label}\n"
            f"文件名：{entry.path.name}\n"
            f"点一下替换按钮即可绑定到左侧选中的应用"
        )
        self.selection_hint.setText(f"已选替换图标：{entry.path.stem}")
        self.update_replace_button_state()

    def update_replace_button_state(self) -> None:
        has_app = self.current_app() is not None
        has_replacement = self.current_replacement_index is not None and 0 <= self.current_replacement_index < len(self.replacements)
        self.replace_selected_button.setEnabled(has_app and has_replacement)
        self.clear_selected_button.setEnabled(has_app)

    def assign_current_replacement(self) -> None:
        app = self.current_app()
        if app is None:
            QMessageBox.information(self, "提示", "先选择一个系统应用。")
            return

        if self.current_replacement_index is None:
            QMessageBox.information(self, "提示", "先选择一个替换图标。")
            return

        if self.current_replacement_index < 0 or self.current_replacement_index >= len(self.replacements):
            QMessageBox.warning(self, "提示", "当前替换图标已失效，请重新选择。")
            self.current_replacement_index = None
            self.update_replace_button_state()
            return

        replacement = self.replacements[self.current_replacement_index]
        app.replacement_stem = replacement.path.stem
        selected_app_index = self.current_app_index
        selected_replacement_index = self.current_replacement_index
        self.refresh_app_list()
        if selected_app_index is not None:
            self.restore_app_selection(selected_app_index)
        if selected_replacement_index is not None:
            self.replacement_list.setCurrentRow(selected_replacement_index)
        self.status_label.setText(f"{app.app_name} 已绑定到 {replacement.path.stem}")

    def clear_current_mapping(self) -> None:
        app = self.current_app()
        if app is None:
            QMessageBox.information(self, "提示", "先选择一个系统应用。")
            return

        app.replacement_stem = ""
        selected_app_index = self.current_app_index
        self.refresh_app_list()
        if selected_app_index is not None:
            self.restore_app_selection(selected_app_index)
        self.current_replacement_index = None
        self.update_replace_button_state()
        self.status_label.setText(f"{app.app_name} 的映射已清除。")

    def restore_app_selection(self, app_index: int) -> None:
        for row, filtered_index in enumerate(self.filtered_indexes):
            if filtered_index == app_index:
                self.app_list.setCurrentRow(row)
                return

    def auto_match(self) -> None:
        if not self.replacements:
            QMessageBox.warning(self, "提示", "当前没有可用的替换图标。")
            return

        lookup = build_preview_match_map(self.replacements)
        updated = 0
        for app in self.apps:
            candidates = [
                normalize_text(app.app_name),
                normalize_text(app.target_name),
                normalize_text(Path(app.desktop_file).stem),
                normalize_text(app.icon_key),
            ]
            for candidate in candidates:
                if candidate in lookup:
                    app.replacement_stem = lookup[candidate].path.stem
                    updated += 1
                    break

        self.refresh_app_list()
        self.status_label.setText(f"自动匹配完成，更新 {updated} 个映射。")

    def save_manifest(self) -> None:
        if not self.build_script_path.exists():
            QMessageBox.critical(self, "保存失败", f"找不到 build 脚本：\n{self.build_script_path}")
            return

        payload = {
            "theme_name": DEFAULT_THEME_NAME,
            "source_dir": str(self.source_dir),
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "mappings": [],
        }

        for app in self.apps:
            if not app.replacement_stem:
                continue

            payload["mappings"].append(
                {
                    "app_name": app.app_name,
                    "desktop_file": app.desktop_file,
                    "icon_key": app.icon_key,
                    "target_name": app.target_name,
                    "replacement_stem": app.replacement_stem,
                }
            )

        safe_backup_file(self.build_script_path)
        content = self.build_script_path.read_text(encoding="utf-8")
        block = render_override_block(payload["mappings"])
        if re.search(rf"{re.escape(APP_OVERRIDES_START)}\n.*?\n{re.escape(APP_OVERRIDES_END)}", content, flags=re.S):
            updated = re.sub(
                rf"{re.escape(APP_OVERRIDES_START)}\n.*?\n{re.escape(APP_OVERRIDES_END)}",
                block,
                content,
                count=1,
                flags=re.S,
            )
        else:
            updated = content.rstrip() + "\n\n" + block + "\n"

        self.build_script_path.write_text(updated, encoding="utf-8")
        if not is_offscreen_mode():
            QMessageBox.information(self, "已保存", f"映射已写入 build 脚本：\n{self.build_script_path}")
        self.status_label.setText(f"已保存 {len(payload['mappings'])} 条映射到 build 脚本。")
        self.refresh_app_list()

    def open_package_dialog(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("打包图标包")
        dialog.resize(800, 600)
        layout = QVBoxLayout(dialog)

        current_theme = get_current_icon_theme()
        theme_label = QLabel(f"当前系统图标主题: {current_theme}")
        theme_label.setStyleSheet("font-weight: bold; color: #4a9eff;")
        layout.addWidget(theme_label)

        source_layout = QHBoxLayout()
        source_layout.addWidget(QLabel("源图标目录:"))
        source_dir_edit = QLineEdit(str(self.source_dir))
        source_browse_btn = QPushButton("浏览...")
        def browse_source():
            path = QFileDialog.getExistingDirectory(dialog, "选择源图标目录")
            if path:
                source_dir_edit.setText(path)
        source_browse_btn.clicked.connect(browse_source)
        source_layout.addWidget(source_dir_edit, 1)
        source_layout.addWidget(source_browse_btn)
        layout.addLayout(source_layout)

        theme_name_layout = QHBoxLayout()
        theme_name_layout.addWidget(QLabel("主题名称:"))
        theme_name_edit = QLineEdit("SmartisanIcons")
        theme_name_layout.addWidget(theme_name_edit, 1)
        layout.addLayout(theme_name_layout)

        output_layout = QHBoxLayout()
        output_layout.addWidget(QLabel("输出目录:"))
        output_dir_edit = QLineEdit(str(self.workspace_dir))
        output_browse_btn = QPushButton("浏览...")
        def browse_output():
            path = QFileDialog.getExistingDirectory(dialog, "选择输出目录")
            if path:
                output_dir_edit.setText(path)
        output_browse_btn.clicked.connect(browse_output)
        output_layout.addWidget(output_dir_edit, 1)
        output_layout.addWidget(output_browse_btn)
        layout.addLayout(output_layout)

        create_tarball_check = QCheckBox("同时创建 tarball 压缩包")
        create_tarball_check.setChecked(True)
        layout.addWidget(create_tarball_check)

        preview_group = QGroupBox("匹配预览")
        preview_layout = QVBoxLayout(preview_group)
        
        preview_list = QListWidget()
        preview_list.setIconSize(QSize(48, 48))
        preview_layout.addWidget(preview_list)
        
        preview_stats = QLabel("")
        preview_layout.addWidget(preview_stats)
        layout.addWidget(preview_group)

        def update_preview():
            preview_list.clear()
            source_dir = Path(source_dir_edit.text())
            theme_icons = find_icons_in_theme(current_theme)
            target_names = {icon.name for icon in theme_icons}
            mappings = match_icons_by_name(source_dir, target_names)
            
            matched = 0
            for target_name, mapping in sorted(mappings.items()):
                if mapping.matched:
                    matched += 1
                    item = QListWidgetItem(f"✓ {target_name} ← {mapping.source_name}")
                    pixmap = render_preview_for_file(mapping.source_icon, 48)
                    if not pixmap.isNull():
                        item.setIcon(QIcon(pixmap))
                    preview_list.addItem(item)
            
            preview_stats.setText(f"匹配成功: {matched}/{len(mappings)} 个图标")
        
        source_dir_edit.textChanged.connect(update_preview)
        update_preview()

        button_row = QHBoxLayout()
        build_button = QPushButton("打包")
        cancel_button = QPushButton("取消")
        
        def do_build():
            source_dir = Path(source_dir_edit.text())
            output_dir = Path(output_dir_edit.text())
            theme_name = theme_name_edit.text().strip()
            
            if not source_dir.exists():
                QMessageBox.warning(dialog, "错误", "源图标目录不存在")
                return
            
            if not theme_name:
                QMessageBox.warning(dialog, "错误", "请输入主题名称")
                return
            
            matched, total = build_icon_theme_package(
                source_dir=source_dir,
                output_dir=output_dir,
                theme_name=theme_name,
                inherit_themes=[current_theme, "hicolor"]
            )
            
            if create_tarball_check.isChecked():
                tarball_path = output_dir / f"{theme_name}.tar.gz"
                create_tarball(output_dir / theme_name, tarball_path, theme_name)
                QMessageBox.information(
                    dialog, "完成",
                    f"图标包已生成!\n\n"
                    f"主题目录: {output_dir / theme_name}\n"
                    f"匹配图标: {matched}/{total}\n"
                    f"压缩包: {tarball_path}\n\n"
                    f"如需安装，请运行:\n"
                    f"cp -r {output_dir / theme_name} ~/.local/share/icons/"
                )
            else:
                QMessageBox.information(
                    dialog, "完成",
                    f"图标包已生成!\n\n"
                    f"主题目录: {output_dir / theme_name}\n"
                    f"匹配图标: {matched}/{total}\n\n"
                    f"如需安装，请运行:\n"
                    f"cp -r {output_dir / theme_name} ~/.local/share/icons/"
                )
            
            dialog.accept()
        
        build_button.clicked.connect(do_build)
        cancel_button.clicked.connect(dialog.reject)
        button_row.addWidget(build_button)
        button_row.addWidget(cancel_button)
        layout.addLayout(button_row)

        dialog.exec_()


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("系统应用图标映射编辑器")
    app.setStyleSheet(
        """
        QWidget { background: #111419; color: #e8edf2; font-size: 13px; }
        QLineEdit, QListWidget {
            background: #171b21;
            border: 1px solid #2e3640;
            border-radius: 8px;
            padding: 8px;
        }
        QPushButton {
            background: #2f7cf6;
            color: white;
            border: none;
            border-radius: 8px;
            padding: 8px 14px;
        }
        QPushButton:hover { background: #3d8af7; }
        QPushButton:pressed { background: #2767cc; }
        QLabel { color: #e8edf2; }
        QListWidget::item { padding: 6px; margin: 4px; border-radius: 8px; }
        QListWidget::item:selected { background: #244c88; }
        """
    )

    build_script_path = Path(sys.argv[1]).expanduser() if len(sys.argv) > 1 else Path(__file__).with_name("build_sm.sh")
    window = IconEditor(build_script_path)
    window.show()
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())