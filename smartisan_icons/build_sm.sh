#!/bin/bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
THEME_NAME="Smartisan-Yaru-Blue"
DEST_DIR="$HOME/.icons/$THEME_NAME"
MAPPING_BLOCK_START="# >>> APP_ICON_OVERRIDES START >>>"
MAPPING_BLOCK_END="# <<< APP_ICON_OVERRIDES END <<<"

if [[ "${1:-}" == "--gui" ]]; then
    python3 "$SCRIPT_DIR/icon_editor.py" "$SCRIPT_DIR/build_sm.sh"
    exit 0
fi

# ===================== 配置区 =====================
SRC_DIR="$HOME/Pictures/DT2002C_坚果R2"

declare -A ICON_MAP=(
    ["文件管理器"]="org.gnome.Nautilus"
    ["便签"]="org.gnome.TextEditor"
    ["计算器"]="org.gnome.Calculator"
    ["时钟"]="org.gnome.clocks"
    ["日历"]="org.gnome.Calendar"
    ["设置"]="org.gnome.Settings"
    ["相册"]="org.gnome.Loupe"
    ["音乐"]="org.gnome.Rhythmbox3"
    ["浏览器"]="firefox2"
    ["应用商店"]="snap-store"
    ["垃圾清理"]="desktop-security-center2"
    ["天气"]="org.gnome.Weather"
    ["录音机"]="org.gnome.SoundRecorder"
    ["屏幕录像"]="org.gnome.Screenshot"
    ["远程协助"]="org.remmina.Remmina"
    ["一步"]="one-step"
    ["大爆炸"]="big-bang"
    ["闪念胶囊"]="capsule"
    ["无限屏（Beta）"]="infinite-screen"
    ["Smartisan 更新"]="smartisan-update"
    ["Smartisan 输入法"]="smartisan-input"
    ["写作 Beta"]="org.gnome.Papers"
    ["卡包"]="card-wallet"
    ["指南针"]="compass"
    ["搜索"]="search"
    ["电话"]="phone"
    ["短信"]="messages"
    ["邮件"]="mail"
    ["白板"]="whiteboard"
    ["用户反馈"]="feedback"
    ["手机管理"]="desktop-security-center"
    ["锤子商城"]="smartisan-store"
    ["锤子科技论坛"]="smartisan-forum"
    ["锤子阅读"]="smartisan-reader"
    ["com.tencent.mm.icon"]="wechat"
    ["com.tencent.mobileqq.com.tencent.mobileqq"]="qq"
    ["org.mozilla.firefox.icon"]="firefox"
    ["com.android.camera"]="org.gnome.Snapshot"
    ["com.valvesoftware.android.steam.community.f1805d7db7ff7fce69fc813cf9169894"]="steam"
    ["CloudSyncShare"]="cloud-sync-share"
    ["Desktop"]="show-desktop"
    ["HandShaker"]="handshaker"
)

# >>> APP_ICON_OVERRIDES START >>>
# {
#   "theme_name": "Smartisan-Yaru-Blue",
#   "mappings": [
#     {
#       "app_name": "App Center Updates",
#       "desktop_file": "/var/lib/snapd/desktop/applications/snap-store_show-updates.desktop",
#       "icon_key": "/snap/snap-store/current/bin/data/flutter_assets/assets/app-center.png",
#       "target_name": "snap-store_show-updates",
#       "replacement_stem": "应用商店_7.19.2"
#     },
#     {
#       "app_name": "App Updates",
#       "desktop_file": "/var/lib/snapd/desktop/applications/snapd-desktop-integration_snapd-desktop-integration.desktop",
#       "icon_key": "/snap/snapd-desktop-integration/current/usr/share/icons/hicolor/scalable/apps/app-center.svg",
#       "target_name": "snapd-desktop-integration_snapd-desktop-integration",
#       "replacement_stem": "应用商店_7.19.2"
#     },
#     {
#       "app_name": "Firefox",
#       "desktop_file": "/var/lib/snapd/desktop/applications/firefox_firefox.desktop",
#       "icon_key": "/snap/firefox/current/default256.png",
#       "target_name": "firefox_firefox",
#       "replacement_stem": "org.mozilla.firefox.icon"
#     },
#     {
#       "app_name": "Prompting Client",
#       "desktop_file": "/var/lib/snapd/desktop/applications/prompting-client_daemon.desktop",
#       "icon_key": "/snap/prompting-client/current/meta/gui/prompting-client.png",
#       "target_name": "prompting-client_daemon",
#       "replacement_stem": "手机管理_7.1.0"
#     },
#     {
#       "app_name": "QQ",
#       "desktop_file": "/usr/share/applications/qq.desktop",
#       "icon_key": "/usr/share/icons/hicolor/512x512/apps/qq.png",
#       "target_name": "qq",
#       "replacement_stem": "com.tencent.mobileqq.com.tencent.mobileqq"
#     },
#     {
#       "app_name": "Thunderbird 邮件/新闻",
#       "desktop_file": "/usr/share/applications/thunderbird.desktop",
#       "icon_key": "thunderbird",
#       "target_name": "thunderbird",
#       "replacement_stem": "邮件_8.1.3"
#     },
#     {
#       "app_name": "Thunderbird 邮件/新闻",
#       "desktop_file": "/var/lib/snapd/desktop/applications/thunderbird_thunderbird.desktop",
#       "icon_key": "/snap/thunderbird/current/meta/gui/thunderbird.png",
#       "target_name": "thunderbird_thunderbird",
#       "replacement_stem": "邮件_8.1.3"
#     },
#     {
#       "app_name": "安全中心",
#       "desktop_file": "/var/lib/snapd/desktop/applications/desktop-security-center_desktop-security-center.desktop",
#       "icon_key": "/snap/desktop-security-center/current/meta/gui/desktop-security-center.png",
#       "target_name": "desktop-security-center_desktop-security-center",
#       "replacement_stem": "手机管理_7.1.0"
#     },
#     {
#       "app_name": "应用中心",
#       "desktop_file": "/var/lib/snapd/desktop/applications/snap-store_packagekit-session-installer.desktop",
#       "icon_key": "/snap/snap-store/current/bin/data/flutter_assets/assets/app-center.png",
#       "target_name": "snap-store_packagekit-session-installer",
#       "replacement_stem": "应用商店_7.19.2"
#     },
#     {
#       "app_name": "应用中心",
#       "desktop_file": "/var/lib/snapd/desktop/applications/snap-store_snap-store.desktop",
#       "icon_key": "/snap/snap-store/current/bin/data/flutter_assets/assets/app-center.png",
#       "target_name": "snap-store_snap-store",
#       "replacement_stem": "应用商店_7.19.2"
#     },
#     {
#       "app_name": "微信",
#       "desktop_file": "/usr/share/applications/wechat.desktop",
#       "icon_key": "/usr/share/icons/hicolor/256x256/apps/wechat.png",
#       "target_name": "wechat",
#       "replacement_stem": "com.tencent.mm.icon"
#     },
#     {
#       "app_name": "文本编辑器",
#       "desktop_file": "/usr/share/applications/org.gnome.TextEditor.desktop",
#       "icon_key": "org.gnome.TextEditor",
#       "target_name": "org.gnome.TextEditor",
#       "replacement_stem": "便签_7.2.1"
#     },
#     {
#       "app_name": "时钟",
#       "desktop_file": "/usr/share/applications/org.gnome.clocks.desktop",
#       "icon_key": "org.gnome.clocks",
#       "target_name": "org.gnome.clocks",
#       "replacement_stem": "时钟_7.0.0"
#     },
#     {
#       "app_name": "相机",
#       "desktop_file": "/usr/share/applications/org.gnome.Snapshot.desktop",
#       "icon_key": "org.gnome.Snapshot",
#       "target_name": "org.gnome.Snapshot",
#       "replacement_stem": "com.android.camera"
#     },
#     {
#       "app_name": "视频播放器",
#       "desktop_file": "/usr/share/applications/org.gnome.Showtime.desktop",
#       "icon_key": "org.gnome.Showtime",
#       "target_name": "org.gnome.Showtime",
#       "replacement_stem": "deepin-movie"
#     },
#     {
#       "app_name": "资源",
#       "desktop_file": "/usr/share/applications/net.nokyan.Resources.desktop",
#       "icon_key": "net.nokyan.Resources",
#       "target_name": "net.nokyan.Resources",
#       "replacement_stem": "垃圾清理_8.1.3"
#     }
#   ]
# }
# <<< APP_ICON_OVERRIDES END <<<

SIZES=("16x16" "24x24" "32x32" "48x48" "64x64" "128x128")

find_source_file() {
    local base_name="$1"
    local candidate

    for ext in png svg jpg jpeg; do
        candidate="$SRC_DIR/$base_name.$ext"
        if [[ -f "$candidate" ]]; then
            printf '%s\n' "$candidate"
            return 0
        fi
    done

    return 1
}

load_overrides_from_self() {
    python3 - "$0" <<'PY'
import json
import re
import sys
from pathlib import Path

script_path = Path(sys.argv[1])
content = script_path.read_text(encoding="utf-8")
match = re.search(r"# >>> APP_ICON_OVERRIDES START >>>\n(.*?)\n# <<< APP_ICON_OVERRIDES END <<<", content, re.S)
if not match:
    sys.exit(0)

raw_lines = []
for line in match.group(1).splitlines():
  stripped = line.lstrip()
  if stripped.startswith("#"):
    stripped = stripped[1:]
    if stripped.startswith(" "):
      stripped = stripped[1:]
  raw_lines.append(stripped)

try:
  payload = json.loads("\n".join(raw_lines))
except Exception:
    sys.exit(0)

for entry in payload.get("mappings", []):
    app_name = str(entry.get("app_name", "")).strip()
    target_name = str(entry.get("target_name", "")).strip()
    replacement_stem = str(entry.get("replacement_stem", "")).strip()
    desktop_file = str(entry.get("desktop_file", "")).strip()
    if not app_name or not target_name or not replacement_stem:
        continue
    print(f"{app_name}\t{target_name}\t{replacement_stem}\t{desktop_file}")
PY
}

rewrite_desktop_file() {
    local source_desktop="$1"
    local icon_name="$2"
    local destination_desktop

    if [[ -z "$source_desktop" || -z "$icon_name" ]]; then
        return 0
    fi

    if [[ ! -f "$source_desktop" ]]; then
        echo "WARN: 找不到桌面文件 $source_desktop"
        return 0
    fi

    destination_desktop="$HOME/.local/share/applications/$(basename "$source_desktop")"
    mkdir -p "$HOME/.local/share/applications"

    python3 - "$source_desktop" "$destination_desktop" "$icon_name" <<'PY'
import sys
from pathlib import Path

source_path = Path(sys.argv[1])
destination_path = Path(sys.argv[2])
icon_name = sys.argv[3]

lines = source_path.read_text(encoding="utf-8", errors="replace").splitlines()
output_lines = []
desktop_entry_index = None
icon_replaced = False
in_desktop_entry = False

for line in lines:
    stripped = line.strip()
    if stripped.startswith("[") and stripped.endswith("]"):
        in_desktop_entry = stripped == "[Desktop Entry]"
        if in_desktop_entry:
            desktop_entry_index = len(output_lines)
            icon_replaced = False
        output_lines.append(line)
        continue

    if in_desktop_entry and stripped.startswith("Icon="):
        output_lines.append(f"Icon={icon_name}")
        icon_replaced = True
        continue

    output_lines.append(line)

if desktop_entry_index is not None and not icon_replaced:
    output_lines.insert(desktop_entry_index + 1, f"Icon={icon_name}")

destination_path.write_text("\n".join(output_lines) + "\n", encoding="utf-8")
PY

    echo "OVERRIDE: $(basename "$source_desktop") -> Icon=$icon_name"
}

# ===================== 清理旧主题 =====================
echo "==> 清理旧主题目录: $DEST_DIR"
rm -rf "$DEST_DIR"
mkdir -p "$DEST_DIR"

# ===================== 创建尺寸目录 =====================
for SIZE in "${SIZES[@]}"; do
    mkdir -p "$DEST_DIR/$SIZE/apps"
done

# ===================== 复制并改名（纯英文） =====================
echo "==> 复制并映射图标（自动过滤中文/空格）"
while IFS=$'\t' read -r APP_NAME TARGET_NAME SRC_STEM DESKTOP_FILE; do
    [[ -z "$APP_NAME" || -z "$TARGET_NAME" || -z "$SRC_STEM" ]] && continue

    if SRC_FILE="$(find_source_file "$SRC_STEM")"; then
        SRC_EXT="${SRC_FILE##*.}"
        for SIZE in "${SIZES[@]}"; do
            cp -f "$SRC_FILE" "$DEST_DIR/$SIZE/apps/$TARGET_NAME.$SRC_EXT"
        done
        echo "OVERRIDE: $APP_NAME → $TARGET_NAME <= $SRC_STEM"
    else
        echo "WARN: 找不到 $SRC_STEM"
    fi

    rewrite_desktop_file "$DESKTOP_FILE" "$TARGET_NAME"
done < <(load_overrides_from_self)

for ORIG_NAME in "${!ICON_MAP[@]}"; do
    TARGET_NAME="${ICON_MAP[$ORIG_NAME]}"
    if SRC_FILE="$(find_source_file "$ORIG_NAME")"; then
        SRC_EXT="${SRC_FILE##*.}"
        for SIZE in "${SIZES[@]}"; do
            cp -f "$SRC_FILE" "$DEST_DIR/$SIZE/apps/$TARGET_NAME.$SRC_EXT"
        done
        echo "OK: $ORIG_NAME → $TARGET_NAME"
    else
        echo "WARN: 找不到 $ORIG_NAME"
    fi
done

# ===================== 生成合法 index.theme =====================
echo "==> 生成 index.theme"
cat > "$DEST_DIR/index.theme" <<EOF
[Icon Theme]
Name=$THEME_NAME
Comment=Smartisan Icons for Yaru Blue
Inherits=Yaru,gnome,hicolor
Directories=16x16/apps,24x24/apps,32x32/apps,48x48/apps,64x64/apps,128x128/apps

[16x16/apps]
Size=16
Type=Fixed
Context=Applications

[24x24/apps]
Size=24
Type=Fixed
Context=Applications

[32x32/apps]
Size=32
Type=Fixed
Context=Applications

[48x48/apps]
Size=48
Type=Fixed
Context=Applications

[64x64/apps]
Size=64
Type=Fixed
Context=Applications

[128x128/apps]
Size=128
Type=Fixed
Context=Applications
EOF

# ===================== 清理所有中文/坏文件 =====================
echo "==> 清理中文/空格/版本号文件"
find "$DEST_DIR" -name "*[一-龥]*" -delete
find "$DEST_DIR" -name "* *" -delete
find "$DEST_DIR" -name "*——*" -delete
find "$DEST_DIR" -name "*_7.*" -delete
find "$DEST_DIR" -name "*_8.*" -delete

# ===================== 重建图标缓存（强制） =====================
echo "==> 重建 gtk 图标缓存"
cd "$DEST_DIR"
gtk-update-icon-cache -f -t .

echo "============================================="
echo "✅ 构建完成！"
echo "请执行: Alt+F2 → 输入 r → 回车"
echo "============================================="

