# 📧 AI 邮件助理

一个基于 Python + LLM 的智能邮件自动回复系统，支持人工审核。

## ✨ 功能

| 流程 | 说明 |
|------|------|
| 📥 邮件拉取 | 通过 IMAP 自动拉取未读邮件 |
| 🧹 预处理 | 格式清洗、去除冗余、提取核心信息 |
| 🤖 AI 分析 | 语义解析、意图识别、优先级判定、合规性检查 |
| ✉️ 回复生成 | 基于分析结果，调用 LLM 生成专业回复草稿 |
| 👤 人工审核 | Web 界面供人工审核、编辑和批准/拒绝 |
| 📤 邮件发送 | 审核通过后自动发送，记录全流程日志 |
| 📊 数据统计 | 仪表盘展示处理统计、操作日志 |

## 🚀 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

### 2. 配置

编辑 `config.py`，填写：
- 邮箱地址和密码（建议使用应用专用密码）
- IMAP / SMTP 服务器地址
- OpenAI API Key（或兼容接口地址）

### 3. 运行

```bash
python main.py
```

启动后，打开浏览器访问 `http://localhost:5000` 进入审核界面。

## 📁 项目结构

```
邮件助理/
├── main.py            # 主入口
├── config.py          # 配置文件
├── database.py        # 数据库模块 (SQLite)
├── email_manager.py   # 邮件收发模块
├── ai_engine.py       # AI 引擎模块
├── workflow.py        # 工作流引擎
├── review_server.py   # Flask 审核界面
├── requirements.txt   # 依赖列表
└── README.md
```

## ⚙️ 邮箱配置示例

| 邮箱 | IMAP 服务器 | SMTP 服务器 |
|------|-----------|-----------|
| Gmail | imap.gmail.com | smtp.gmail.com |
| QQ 邮箱 | imap.qq.com | smtp.qq.com |
| 163 邮箱 | imap.163.com | smtp.163.com |
| Outlook | outlook.office365.com | smtp.office365.com |
