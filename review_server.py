# -*- coding: utf-8 -*-
"""
AI 邮件助理 - 审核界面（Flask Web App）
提供人工审核、编辑、批准/拒绝回复草稿的 Web 界面。
"""

import json
import logging
from flask import Flask, render_template_string, request, redirect, url_for, flash, jsonify

import config
import database as db
import workflow

logger = logging.getLogger(__name__)

app = Flask(__name__)
app.secret_key = config.FLASK_SECRET_KEY

# ═══════════════════════════════════════════════
#  HTML 模板
# ═══════════════════════════════════════════════

BASE_TEMPLATE = """
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>AI 邮件助理 - 审核中心</title>
    <style>
        :root {
            --bg-primary: #f0f2f5;
            --bg-secondary: #ffffff;
            --bg-card: #ffffff;
            --bg-hover: #eef1f6;
            --text-primary: #1a1a2e;
            --text-secondary: #5a607f;
            --accent-blue: #5b5ea6;
            --accent-cyan: #0078d4;
            --accent-green: #0fa958;
            --accent-red: #e53935;
            --accent-orange: #f57c00;
            --accent-purple: #7c4dff;
            --border: rgba(0, 0, 0, 0.08);
            --shadow: 0 4px 24px rgba(0,0,0,0.06);
            --glass: rgba(255, 255, 255, 0.85);
        }

        * { margin: 0; padding: 0; box-sizing: border-box; }

        body {
            font-family: 'Segoe UI', 'Microsoft YaHei', sans-serif;
            background: var(--bg-primary);
            color: var(--text-primary);
            min-height: 100vh;
            background-image: linear-gradient(135deg, #f5f7fa 0%, #e8ecf1 100%);
        }

        /* ── 顶部导航 ── */
        .navbar {
            background: rgba(255, 255, 255, 0.92);
            border-bottom: 1px solid var(--border);
            padding: 1rem 2rem;
            display: flex;
            justify-content: space-between;
            align-items: center;
            backdrop-filter: blur(12px);
            position: sticky;
            top: 0;
            z-index: 100;
            box-shadow: 0 1px 8px rgba(0,0,0,0.04);
        }
        .navbar h1 {
            font-size: 1.4rem;
            background: linear-gradient(135deg, var(--accent-blue), var(--accent-purple));
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            display: flex;
            align-items: center;
            gap: 0.5rem;
        }
        .navbar-links { display: flex; gap: 1.5rem; }
        .navbar-links a {
            color: var(--text-secondary);
            text-decoration: none;
            font-size: 0.95rem;
            padding: 0.4rem 0.8rem;
            border-radius: 8px;
            transition: all 0.3s ease;
        }
        .navbar-links a:hover,
        .navbar-links a.active {
            color: var(--accent-blue);
            background: rgba(91, 94, 166, 0.1);
        }

        /* ── 主区域 ── */
        .container { max-width: 1200px; margin: 2rem auto; padding: 0 1.5rem; }

        /* ── 统计卡片 ── */
        .stats-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
            gap: 1rem;
            margin-bottom: 2rem;
        }
        .stat-card {
            background: var(--bg-card);
            border: 1px solid var(--border);
            border-radius: 16px;
            padding: 1.2rem;
            text-align: center;
            transition: transform 0.3s ease;
            box-shadow: var(--shadow);
        }
        .stat-card:hover { transform: translateY(-3px); }
        .stat-card .number {
            font-size: 2rem;
            font-weight: 700;
            background: linear-gradient(135deg, var(--accent-blue), var(--accent-purple));
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
        }
        .stat-card .label { font-size: 0.85rem; color: var(--text-secondary); margin-top: 0.3rem; }

        /* ── Flash 消息 ── */
        .flash {
            padding: 0.8rem 1.2rem;
            border-radius: 10px;
            margin-bottom: 1rem;
            font-size: 0.9rem;
            animation: slideIn 0.3s ease;
        }
        .flash-success { background: rgba(15, 169, 88, 0.08); border: 1px solid var(--accent-green); color: #0a7a3e; }
        .flash-error { background: rgba(229, 57, 53, 0.08); border: 1px solid var(--accent-red); color: #c62828; }
        .flash-info { background: rgba(0, 120, 212, 0.08); border: 1px solid var(--accent-cyan); color: #005a9e; }

        /* ── 邮件列表 ── */
        .email-list { display: flex; flex-direction: column; gap: 1rem; }
        .email-card {
            background: var(--bg-card);
            border: 1px solid var(--border);
            border-radius: 16px;
            padding: 1.5rem;
            transition: all 0.3s ease;
            cursor: pointer;
            box-shadow: var(--shadow);
        }
        .email-card:hover {
            border-color: var(--accent-blue);
            box-shadow: 0 6px 24px rgba(91, 94, 166, 0.12);
            transform: translateY(-2px);
        }
        .email-header {
            display: flex;
            justify-content: space-between;
            align-items: flex-start;
            margin-bottom: 0.8rem;
        }
        .email-subject {
            font-size: 1.1rem;
            font-weight: 600;
            color: var(--text-primary);
        }
        .email-meta {
            font-size: 0.85rem;
            color: var(--text-secondary);
            margin-top: 0.3rem;
        }
        .email-preview {
            font-size: 0.9rem;
            color: var(--text-secondary);
            line-height: 1.5;
            max-height: 3em;
            overflow: hidden;
            text-overflow: ellipsis;
        }

        /* ── 状态标签 ── */
        .badge {
            display: inline-block;
            padding: 0.25rem 0.7rem;
            border-radius: 20px;
            font-size: 0.75rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.5px;
            white-space: nowrap;
        }
        .badge-pending { background: rgba(245, 124, 0, 0.1); color: #e65100; border: 1px solid rgba(245, 124, 0, 0.25); }
        .badge-sent { background: rgba(15, 169, 88, 0.1); color: #0a7a3e; border: 1px solid rgba(15, 169, 88, 0.25); }
        .badge-rejected { background: rgba(229, 57, 53, 0.1); color: #c62828; border: 1px solid rgba(229, 57, 53, 0.25); }
        .badge-skipped { background: rgba(90, 96, 127, 0.1); color: var(--text-secondary); border: 1px solid rgba(90, 96, 127, 0.2); }
        .badge-high { background: rgba(229, 57, 53, 0.1); color: #c62828; }
        .badge-normal { background: rgba(0, 120, 212, 0.1); color: #005a9e; }
        .badge-low { background: rgba(90, 96, 127, 0.1); color: var(--text-secondary); }

        /* ── 详情页 ── */
        .detail-section {
            background: var(--bg-card);
            border: 1px solid var(--border);
            border-radius: 16px;
            padding: 1.5rem;
            margin-bottom: 1.5rem;
            box-shadow: var(--shadow);
        }
        .detail-section h3 {
            font-size: 1rem;
            color: var(--accent-blue);
            margin-bottom: 1rem;
            display: flex;
            align-items: center;
            gap: 0.5rem;
        }
        .detail-body {
            background: #f5f7fa;
            border-radius: 10px;
            padding: 1.2rem;
            font-size: 0.9rem;
            line-height: 1.7;
            white-space: pre-wrap;
            word-wrap: break-word;
            color: var(--text-secondary);
        }
        .analysis-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 1rem;
        }
        .analysis-item {
            background: #f5f7fa;
            border-radius: 10px;
            padding: 0.8rem;
        }
        .analysis-item .label { font-size: 0.8rem; color: var(--text-secondary); margin-bottom: 0.3rem; }
        .analysis-item .value { font-size: 0.95rem; color: var(--text-primary); font-weight: 500; }

        /* ── 表单 ── */
        textarea {
            width: 100%;
            min-height: 200px;
            background: #f5f7fa;
            border: 1px solid var(--border);
            border-radius: 10px;
            padding: 1rem;
            color: var(--text-primary);
            font-family: inherit;
            font-size: 0.9rem;
            line-height: 1.6;
            resize: vertical;
            transition: border-color 0.3s ease;
        }
        textarea:focus {
            outline: none;
            border-color: var(--accent-blue);
            box-shadow: 0 0 0 3px rgba(91, 94, 166, 0.12);
        }

        /* ── 按钮 ── */
        .btn-group { display: flex; gap: 0.8rem; margin-top: 1rem; flex-wrap: wrap; }
        .btn {
            padding: 0.7rem 1.5rem;
            border: none;
            border-radius: 10px;
            font-size: 0.9rem;
            font-weight: 600;
            cursor: pointer;
            transition: all 0.3s ease;
            display: inline-flex;
            align-items: center;
            gap: 0.4rem;
        }
        .btn-approve {
            background: linear-gradient(135deg, #0fa958, #12c765);
            color: #fff;
        }
        .btn-approve:hover { box-shadow: 0 4px 15px rgba(15, 169, 88, 0.35); transform: translateY(-2px); }
        .btn-reject {
            background: linear-gradient(135deg, #e53935, #ef5350);
            color: #fff;
        }
        .btn-reject:hover { box-shadow: 0 4px 15px rgba(229, 57, 53, 0.35); transform: translateY(-2px); }
        .btn-secondary {
            background: var(--bg-hover);
            color: var(--text-primary);
            border: 1px solid var(--border);
        }
        .btn-secondary:hover { border-color: var(--accent-blue); }

        .btn-fetch {
            background: linear-gradient(135deg, var(--accent-blue), var(--accent-purple));
            color: #fff;
        }
        .btn-fetch:hover { box-shadow: 0 4px 15px rgba(91, 94, 166, 0.35); transform: translateY(-2px); }

        /* ── 日志表格 ── */
        table {
            width: 100%;
            border-collapse: collapse;
        }
        th, td {
            padding: 0.7rem 1rem;
            text-align: left;
            border-bottom: 1px solid var(--border);
            font-size: 0.85rem;
        }
        th {
            color: var(--accent-blue);
            font-weight: 600;
            font-size: 0.8rem;
            text-transform: uppercase;
            letter-spacing: 0.5px;
        }
        tr:hover { background: rgba(91, 94, 166, 0.04); }

        /* ── 空状态 ── */
        .empty-state {
            text-align: center;
            padding: 3rem;
            color: var(--text-secondary);
        }
        .empty-state .icon { font-size: 3rem; margin-bottom: 1rem; }

        /* ── 筛选器 ── */
        .filter-bar {
            display: flex;
            gap: 0.5rem;
            margin-bottom: 1.5rem;
            flex-wrap: wrap;
            align-items: center;
        }
        .filter-btn {
            padding: 0.4rem 1rem;
            border: 1px solid var(--border);
            border-radius: 20px;
            background: transparent;
            color: var(--text-secondary);
            cursor: pointer;
            font-size: 0.85rem;
            transition: all 0.3s ease;
        }
        .filter-btn:hover,
        .filter-btn.active {
            background: rgba(91, 94, 166, 0.1);
            border-color: var(--accent-blue);
            color: var(--accent-blue);
        }

        @keyframes slideIn {
            from { transform: translateY(-10px); opacity: 0; }
            to { transform: translateY(0); opacity: 1; }
        }
    </style>
</head>
<body>
    <nav class="navbar">
        <h1>📧 AI 邮件助理</h1>
        <div class="navbar-links">
            <a href="/" class="{{ 'active' if active_page == 'dashboard' }}">📊 仪表盘</a>
            <a href="/review" class="{{ 'active' if active_page == 'review' }}">📝 待审核</a>
            <a href="/all" class="{{ 'active' if active_page == 'all' }}">📋 全部邮件</a>
            <a href="/logs" class="{{ 'active' if active_page == 'logs' }}">📜 操作日志</a>
        </div>
    </nav>
    <div class="container">
        {% with messages = get_flashed_messages(with_categories=true) %}
            {% for category, message in messages %}
                <div class="flash flash-{{ category }}">{{ message }}</div>
            {% endfor %}
        {% endwith %}
        {% block content %}{% endblock %}
    </div>
</body>
</html>
"""

# ─── 仪表盘 ────────────────────────────────

DASHBOARD_TEMPLATE = """
{% extends "base" %}
{% block content %}
<div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 1.5rem;">
    <h2 style="font-size: 1.3rem;">📊 处理统计</h2>
    <form action="/fetch" method="POST" style="display:inline;">
        <button type="submit" class="btn btn-fetch">🔄 立即拉取新邮件</button>
    </form>
</div>

<div class="stats-grid">
    <div class="stat-card">
        <div class="number">{{ stats.total }}</div>
        <div class="label">总邮件数</div>
    </div>
    <div class="stat-card">
        <div class="number">{{ stats.today }}</div>
        <div class="label">今日处理</div>
    </div>
    <div class="stat-card">
        <div class="number">{{ stats.by_status.get('PENDING_REVIEW', 0) }}</div>
        <div class="label">待审核</div>
    </div>
    <div class="stat-card">
        <div class="number">{{ stats.by_status.get('SENT', 0) }}</div>
        <div class="label">已发送</div>
    </div>
    <div class="stat-card">
        <div class="number">{{ stats.by_status.get('REJECTED', 0) }}</div>
        <div class="label">已拒绝</div>
    </div>
    <div class="stat-card">
        <div class="number">{{ stats.by_status.get('SKIPPED', 0) }}</div>
        <div class="label">已跳过</div>
    </div>
</div>

<h3 style="margin-bottom: 1rem; color: var(--accent-blue);">🕒 最近处理的邮件</h3>
<div class="email-list">
    {% for e in recent_emails %}
    <a href="/email/{{ e.id }}" style="text-decoration: none; color: inherit;">
    <div class="email-card">
        <div class="email-header">
            <div>
                <div class="email-subject">{{ e.subject or '(无主题)' }}</div>
                <div class="email-meta">{{ e.sender_name }} &lt;{{ e.sender }}&gt; · {{ e.received_at }}</div>
            </div>
            <span class="badge badge-{{ 'pending' if e.status == 'PENDING_REVIEW' else 'sent' if e.status == 'SENT' else 'rejected' if e.status == 'REJECTED' else 'skipped' }}">{{ e.status }}</span>
        </div>
        <div class="email-preview">{{ (e.body_clean or e.body_raw or '')[:150] }}</div>
    </div>
    </a>
    {% else %}
    <div class="empty-state">
        <div class="icon">📭</div>
        <p>还没有处理过任何邮件</p>
        <p style="margin-top: 0.5rem; font-size: 0.85rem;">点击上方「立即拉取新邮件」开始</p>
    </div>
    {% endfor %}
</div>
{% endblock %}
"""

# ─── 待审核列表 ─────────────────────────────

REVIEW_TEMPLATE = """
{% extends "base" %}
{% block content %}
<h2 style="margin-bottom: 1.5rem; font-size: 1.3rem;">📝 待审核邮件 ({{ emails|length }})</h2>

<div class="email-list">
    {% for e in emails %}
    <a href="/email/{{ e.id }}" style="text-decoration: none; color: inherit;">
    <div class="email-card">
        <div class="email-header">
            <div>
                <div class="email-subject">{{ e.subject or '(无主题)' }}</div>
                <div class="email-meta">{{ e.sender_name }} &lt;{{ e.sender }}&gt; · {{ e.received_at }}</div>
            </div>
            <span class="badge badge-{{ e.priority }}">{{ e.priority }}</span>
        </div>
        <div class="email-preview">{{ (e.body_clean or e.body_raw or '')[:150] }}</div>
    </div>
    </a>
    {% else %}
    <div class="empty-state">
        <div class="icon">✅</div>
        <p>没有待审核的邮件</p>
    </div>
    {% endfor %}
</div>
{% endblock %}
"""

# ─── 全部邮件列表 ───────────────────────────

ALL_TEMPLATE = """
{% extends "base" %}
{% block content %}
<h2 style="margin-bottom: 1rem; font-size: 1.3rem;">📋 全部邮件</h2>

<div class="filter-bar">
    <a href="/all" class="filter-btn {{ 'active' if not filter }}">全部</a>
    <a href="/all?status=PENDING_REVIEW" class="filter-btn {{ 'active' if filter == 'PENDING_REVIEW' }}">待审核</a>
    <a href="/all?status=SENT" class="filter-btn {{ 'active' if filter == 'SENT' }}">已发送</a>
    <a href="/all?status=REJECTED" class="filter-btn {{ 'active' if filter == 'REJECTED' }}">已拒绝</a>
    <a href="/all?status=SKIPPED" class="filter-btn {{ 'active' if filter == 'SKIPPED' }}">已跳过</a>
</div>

<div class="email-list">
    {% for e in emails %}
    <a href="/email/{{ e.id }}" style="text-decoration: none; color: inherit;">
    <div class="email-card">
        <div class="email-header">
            <div>
                <div class="email-subject">{{ e.subject or '(无主题)' }}</div>
                <div class="email-meta">{{ e.sender_name }} &lt;{{ e.sender }}&gt; · {{ e.received_at }}</div>
            </div>
            <span class="badge badge-{{ 'pending' if e.status == 'PENDING_REVIEW' else 'sent' if e.status == 'SENT' else 'rejected' if e.status == 'REJECTED' else 'skipped' }}">{{ e.status }}</span>
        </div>
    </div>
    </a>
    {% else %}
    <div class="empty-state">
        <div class="icon">📭</div>
        <p>没有邮件记录</p>
    </div>
    {% endfor %}
</div>
{% endblock %}
"""

# ─── 邮件详情 ───────────────────────────────

DETAIL_TEMPLATE = """
{% extends "base" %}
{% block content %}
<a href="javascript:history.back()" class="btn btn-secondary" style="margin-bottom: 1.5rem;">← 返回</a>

<div class="detail-section">
    <h3>📨 原始邮件</h3>
    <div class="analysis-grid" style="margin-bottom: 1rem;">
        <div class="analysis-item">
            <div class="label">发件人</div>
            <div class="value">{{ email.sender_name }} &lt;{{ email.sender }}&gt;</div>
        </div>
        <div class="analysis-item">
            <div class="label">主题</div>
            <div class="value">{{ email.subject or '(无主题)' }}</div>
        </div>
        <div class="analysis-item">
            <div class="label">时间</div>
            <div class="value">{{ email.received_at }}</div>
        </div>
        <div class="analysis-item">
            <div class="label">状态</div>
            <div class="value"><span class="badge badge-{{ 'pending' if email.status == 'PENDING_REVIEW' else 'sent' if email.status == 'SENT' else 'rejected' if email.status == 'REJECTED' else 'skipped' }}">{{ email.status }}</span></div>
        </div>
    </div>
    <div class="detail-body">{{ email.body_clean or email.body_raw or '(空)' }}</div>
</div>

{% if analysis %}
<div class="detail-section">
    <h3>🤖 AI 分析结果</h3>
    <div class="analysis-grid">
        <div class="analysis-item">
            <div class="label">意图</div>
            <div class="value">{{ analysis.get('intent', '-') }}</div>
        </div>
        <div class="analysis-item">
            <div class="label">优先级</div>
            <div class="value"><span class="badge badge-{{ analysis.get('priority', 'normal') }}">{{ analysis.get('priority', '-') }}</span></div>
        </div>
        <div class="analysis-item">
            <div class="label">发件人类型</div>
            <div class="value">{{ analysis.get('sender_type', '-') }}</div>
        </div>
        <div class="analysis-item">
            <div class="label">合规性</div>
            <div class="value">{{ analysis.get('compliance_check', '-') }}</div>
        </div>
        <div class="analysis-item">
            <div class="label">语言</div>
            <div class="value">{{ analysis.get('language', '-') }}</div>
        </div>
        <div class="analysis-item">
            <div class="label">需要回复</div>
            <div class="value">{{ '是' if analysis.get('requires_reply') else '否' }}</div>
        </div>
    </div>
    {% if analysis.get('summary') %}
    <div style="margin-top: 1rem;">
        <div class="analysis-item">
            <div class="label">摘要</div>
            <div class="value">{{ analysis.get('summary', '') }}</div>
        </div>
    </div>
    {% endif %}
</div>
{% endif %}

{% if email.draft_reply %}
<div class="detail-section">
    <h3>✉️ AI 回复草稿</h3>
    {% if email.status == 'PENDING_REVIEW' %}
    <form action="/email/{{ email.id }}/approve" method="POST">
        <textarea name="edited_reply">{{ email.draft_reply }}</textarea>
        <div class="btn-group">
            <button type="submit" class="btn btn-approve">✅ 批准并发送</button>
            <a href="/email/{{ email.id }}/reject" class="btn btn-reject" onclick="return confirm('确定要拒绝此回复吗？')">❌ 拒绝</a>
        </div>
    </form>
    {% else %}
    <div class="detail-body">{{ email.draft_reply }}</div>
    {% endif %}
</div>
{% endif %}

{% if logs %}
<div class="detail-section">
    <h3>📜 操作日志</h3>
    <table>
        <thead><tr><th>时间</th><th>操作</th><th>详情</th></tr></thead>
        <tbody>
        {% for log in logs %}
            <tr>
                <td>{{ log.created_at }}</td>
                <td><span class="badge badge-skipped">{{ log.action }}</span></td>
                <td>{{ log.detail }}</td>
            </tr>
        {% endfor %}
        </tbody>
    </table>
</div>
{% endif %}

{% endblock %}
"""

# ─── 操作日志 ───────────────────────────────

LOGS_TEMPLATE = """
{% extends "base" %}
{% block content %}
<h2 style="margin-bottom: 1.5rem; font-size: 1.3rem;">📜 系统操作日志</h2>

<div class="detail-section">
    <table>
        <thead><tr><th>时间</th><th>邮件ID</th><th>操作</th><th>详情</th></tr></thead>
        <tbody>
        {% for log in logs %}
            <tr>
                <td>{{ log.created_at }}</td>
                <td>{% if log.email_id %}<a href="/email/{{ log.email_id }}" style="color: var(--accent-blue);">#{{ log.email_id }}</a>{% else %}-{% endif %}</td>
                <td><span class="badge badge-skipped">{{ log.action }}</span></td>
                <td style="max-width: 400px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">{{ log.detail }}</td>
            </tr>
        {% endfor %}
        {% if not logs %}
            <tr><td colspan="4" style="text-align: center; padding: 2rem; color: var(--text-secondary);">暂无日志</td></tr>
        {% endif %}
        </tbody>
    </table>
</div>
{% endblock %}
"""


# ═══════════════════════════════════════════════
#  Jinja2 模板注册
# ═══════════════════════════════════════════════

from jinja2 import DictLoader

templates = {
    "base": BASE_TEMPLATE,
    "dashboard": DASHBOARD_TEMPLATE,
    "review": REVIEW_TEMPLATE,
    "all": ALL_TEMPLATE,
    "detail": DETAIL_TEMPLATE,
    "logs": LOGS_TEMPLATE,
}

app.jinja_loader = DictLoader(templates)


# ═══════════════════════════════════════════════
#  路由
# ═══════════════════════════════════════════════

@app.route("/")
def dashboard():
    stats = db.get_statistics()
    recent_emails = db.get_all_emails(limit=10)
    return render_template_string(
        "{% extends 'dashboard' %}",
        stats=stats,
        recent_emails=recent_emails,
        active_page="dashboard",
    )


@app.route("/review")
def review():
    emails = db.get_emails_by_status("PENDING_REVIEW")
    return render_template_string(
        "{% extends 'review' %}",
        emails=emails,
        active_page="review",
    )


@app.route("/all")
def all_emails():
    status_filter = request.args.get("status", "")
    if status_filter:
        emails = db.get_emails_by_status(status_filter)
    else:
        emails = db.get_all_emails(limit=200)
    return render_template_string(
        "{% extends 'all' %}",
        emails=emails,
        filter=status_filter,
        active_page="all",
    )


@app.route("/email/<int:email_id>")
def email_detail(email_id):
    email_record = db.get_email(email_id)
    if not email_record:
        flash("邮件不存在", "error")
        return redirect(url_for("dashboard"))

    analysis = {}
    try:
        analysis = json.loads(email_record.get("ai_analysis", "{}"))
    except (json.JSONDecodeError, TypeError):
        pass

    logs = db.get_logs(email_id=email_id)

    return render_template_string(
        "{% extends 'detail' %}",
        email=email_record,
        analysis=analysis,
        logs=logs,
        active_page="",
    )


@app.route("/email/<int:email_id>/approve", methods=["POST"])
def approve(email_id):
    edited_reply = request.form.get("edited_reply", "").strip()
    success = workflow.approve_and_send(email_id, edited_reply=edited_reply or None)
    if success:
        flash("✅ 回复已发送成功!", "success")
    else:
        flash("❌ 发送失败，请检查日志", "error")
    return redirect(url_for("email_detail", email_id=email_id))


@app.route("/email/<int:email_id>/reject")
def reject(email_id):
    workflow.reject_email(email_id, reason="人工审核拒绝")
    flash("邮件已标记为拒绝", "info")
    return redirect(url_for("email_detail", email_id=email_id))


@app.route("/fetch", methods=["POST"])
def manual_fetch():
    try:
        result = workflow.run_fetch_and_process()
        flash(
            f"✅ 拉取完成！获取 {result['fetched']} 封，处理 {result['processed']} 封，跳过 {result['skipped']} 封",
            "success",
        )
    except Exception as e:
        flash(f"❌ 拉取失败: {str(e)}", "error")
    return redirect(url_for("dashboard"))


@app.route("/logs")
def logs_page():
    logs = db.get_logs(limit=200)
    return render_template_string(
        "{% extends 'logs' %}",
        logs=logs,
        active_page="logs",
    )


# ═══════════════════════════════════════════════
#  API 端点（可选，供外部调用）
# ═══════════════════════════════════════════════

@app.route("/api/stats")
def api_stats():
    return jsonify(db.get_statistics())


@app.route("/api/emails")
def api_emails():
    status = request.args.get("status", "")
    if status:
        emails = db.get_emails_by_status(status)
    else:
        emails = db.get_all_emails()
    return jsonify(emails)


def create_app():
    """工厂函数，返回 Flask app"""
    return app
