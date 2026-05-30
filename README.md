<div align="center">
  
# 🎨 Icon Editor

### 从现有 Linux 图标主题生成新图标包的桌面工具

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.8+](https://img.shields.io/badge/python-3.8+-blue.svg)](https://www.python.org/downloads/)
[![Qt](https://img.shields.io/badge/Qt-PySide6-green.svg)](https://doc.qt.io/qtforpython/)
[![Linux](https://img.shields.io/badge/platform-Linux-orange.svg)](https://www.linux.org/)

</div>

---

## ✨ 特性

- 🎯 **智能继承** - 仅保存替换的图标，通过 `index.theme` 继承基底主题
- 🔍 **自动发现** - 自动扫描系统图标主题和常用素材目录
- 📂 **分类浏览** - 按 `apps`、`emblems`、`status` 等类别快速定位
- 🖼️ **实时预览** - 支持 SVG、PNG、JPG、WebP 等格式预览
- 🤖 **自动匹配** - 智能匹配图标名称，一键批量替换
- 📦 **扩展应用** - 支持 Snap/Apt 安装的应用图标管理
- 🔎 **搜索过滤** - 快速筛选图标，支持"仅看未替换"模式

## 📸 界面预览

> 基于 PySide6 的现代化桌面界面，操作直观流畅

## 🚀 快速开始

### 安装依赖

```bash
# 安装 PySide6
pip install PySide6

# 可选：更好的图像预览支持
sudo apt install imagemagick
```

### 运行

```bash
python icon_editor.py
```

### 命令行参数

```bash
python icon_editor.py \
  --base-theme /path/to/theme \
  --replacements /path/to/assets \
  --output-root ~/.local/share/icons \
  --output-name MyTheme
```

## 📖 使用流程

| 步骤 | 操作 |
|:---:|:---|
| 1️⃣ | 选择系统图标主题 |
| 2️⃣ | 选择替换素材目录 |
| 3️⃣ | 浏览并替换图标 |
| 4️⃣ | 导出新图标包 |

### 详细说明

1. **选择基底主题** - 从下拉框选择自动发现的系统主题
2. **选择素材目录** - 自动扫描常用目录，也可手动指定
3. **替换图标** - 左侧分类浏览基底图标，右侧预览替换素材
4. **导出主题** - 输入主题名称，生成轻量级图标包

### 扩展应用模式

- 点击"扫描系统应用"读取 Snap/Apt 安装的应用
- 选中应用图标，选择素材进行替换
- 导出时与主题图标一起打包

## 📁 项目结构

```
icon_editor/
├── icon_editor.py      # 主程序入口
├── core.py             # 核心逻辑
├── smartisan_icons/    # 示例素材目录
└── README.md           # 项目文档
```

## 🛠️ 技术栈

- **前端界面** - PySide6 (Qt for Python)
- **图像处理** - PIL/Pillow + ImageMagick
- **主题解析** - Desktop Entry Specification
- **图标规范** - Freedesktop Icon Theme

## 📦 输出说明

导出的主题包结构：
```
MyTheme/
├── index.theme          # 继承基底主题配置
├── apps/                # 仅包含被替换的应用图标
├── emblems/             # 仅包含被替换的标志图标
└── status/              # 仅包含被替换的状态图标
```

系统会自动回退到基底主题获取未替换的图标。

## 🔧 系统要求

- **操作系统** - Linux
- **Python** - 3.8 或更高版本
- **依赖** - PySide6, PIL/Pillow

## 📝 许可证

MIT © [Attenna](https://github.com/Attenna)

## 🤝 贡献

欢迎提交 Issue 和 Pull Request！

---

<div align="center">
  
**⭐ 如果这个项目对你有帮助，请给个 Star！**

</div>
```

保存为 `README.md`，然后重新推送：

```bash
git add README.md
git commit -m "Add beautiful README"
git push
```
