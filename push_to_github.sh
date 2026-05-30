#!/bin/bash

# 创建 GitHub 仓库并推送
REPO_NAME="icon_editor"
USERNAME="Attenna"

echo "🚀 创建仓库并推送..."

# 初始化
git init
git add .
git commit -m "Initial commit"

# 创建远程仓库（使用 GitHub CLI）
gh repo create $REPO_NAME --public --source=. --remote=origin --push

echo "✅ 完成！https://github.com/$USERNAME/$REPO_NAME"
