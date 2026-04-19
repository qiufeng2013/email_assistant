# -*- coding: utf-8 -*-
"""
AI 邮件助理 - 数据库模块
使用 SQLite 存储邮件处理记录、日志和统计数据。
"""

import sqlite3
import json
import logging
from datetime import datetime
from contextlib import contextmanager

import config

logger = logging.getLogger(__name__)


def get_connection():
    """获取数据库连接"""
    conn = sqlite3.connect(config.DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


@contextmanager
def get_db():
    """数据库连接上下文管理器"""
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    """初始化数据库表"""
    with get_db() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS emails (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                message_id      TEXT UNIQUE,
                sender          TEXT NOT NULL,
                sender_name     TEXT DEFAULT '',
                recipients      TEXT DEFAULT '',
                subject         TEXT DEFAULT '',
                body_raw        TEXT DEFAULT '',
                body_clean      TEXT DEFAULT '',
                received_at     TEXT DEFAULT '',
                ai_analysis     TEXT DEFAULT '{}',
                intent          TEXT DEFAULT '',
                priority        TEXT DEFAULT 'normal',
                draft_reply     TEXT DEFAULT '',
                status          TEXT DEFAULT 'FETCHED'
                                CHECK(status IN (
                                    'FETCHED',
                                    'PREPROCESSED',
                                    'ANALYZED',
                                    'DRAFT_GENERATED',
                                    'PENDING_REVIEW',
                                    'APPROVED',
                                    'REJECTED',
                                    'SENT',
                                    'SEND_FAILED',
                                    'SKIPPED',
                                    'AI_FAILED'
                                )),
                review_comment  TEXT DEFAULT '',
                sent_at         TEXT DEFAULT '',
                created_at      TEXT DEFAULT (datetime('now', 'localtime')),
                updated_at      TEXT DEFAULT (datetime('now', 'localtime'))
            );

            CREATE TABLE IF NOT EXISTS operation_logs (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                email_id    INTEGER,
                action      TEXT NOT NULL,
                detail      TEXT DEFAULT '',
                created_at  TEXT DEFAULT (datetime('now', 'localtime')),
                FOREIGN KEY (email_id) REFERENCES emails(id)
            );

            CREATE INDEX IF NOT EXISTS idx_emails_status ON emails(status);
            CREATE INDEX IF NOT EXISTS idx_emails_message_id ON emails(message_id);
            CREATE INDEX IF NOT EXISTS idx_logs_email_id ON operation_logs(email_id);
        """)
    logger.info("数据库初始化完成")


# ─── CRUD 操作 ────────────────────────────────

def email_exists(message_id: str) -> bool:
    """检查邮件是否已存在于数据库中"""
    with get_db() as conn:
        row = conn.execute(
            "SELECT 1 FROM emails WHERE message_id = ?", (message_id,)
        ).fetchone()
        return row is not None


def insert_email(data: dict) -> int:
    """
    插入一封新邮件记录，返回新记录的 id。
    如果 message_id 已存在（重复邮件），返回 0。
    """
    with get_db() as conn:
        cur = conn.execute("""
            INSERT OR IGNORE INTO emails
                (message_id, sender, sender_name, recipients, subject,
                 body_raw, received_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            data.get("message_id", ""),
            data.get("sender", ""),
            data.get("sender_name", ""),
            data.get("recipients", ""),
            data.get("subject", ""),
            data.get("body_raw", ""),
            data.get("received_at", ""),
        ))
        # rowcount == 0 表示 INSERT 被 IGNORE 了（message_id 重复）
        if cur.rowcount == 0:
            return 0
        return cur.lastrowid


def update_email(email_id: int, **kwargs):
    """更新邮件字段"""
    allowed = {
        "body_clean", "ai_analysis", "intent", "priority",
        "draft_reply", "status", "review_comment", "sent_at",
    }
    fields = {k: v for k, v in kwargs.items() if k in allowed}
    if not fields:
        return
    fields["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    set_clause = ", ".join(f"{k} = ?" for k in fields)
    values = list(fields.values()) + [email_id]

    with get_db() as conn:
        conn.execute(
            f"UPDATE emails SET {set_clause} WHERE id = ?", values
        )


def get_email(email_id: int) -> dict | None:
    """按 id 获取邮件"""
    with get_db() as conn:
        row = conn.execute("SELECT * FROM emails WHERE id = ?", (email_id,)).fetchone()
        return dict(row) if row else None


def get_emails_by_status(status: str, limit: int = 50) -> list[dict]:
    """按状态获取邮件列表"""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM emails WHERE status = ? ORDER BY id DESC LIMIT ?",
            (status, limit)
        ).fetchall()
        return [dict(r) for r in rows]


def get_all_emails(limit: int = 100, offset: int = 0) -> list[dict]:
    """获取所有邮件（分页）"""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM emails ORDER BY id DESC LIMIT ? OFFSET ?",
            (limit, offset)
        ).fetchall()
        return [dict(r) for r in rows]


def get_statistics() -> dict:
    """获取处理统计数据"""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT status, COUNT(*) as cnt FROM emails GROUP BY status"
        ).fetchall()
        stats = {row["status"]: row["cnt"] for row in rows}

        total = conn.execute("SELECT COUNT(*) as cnt FROM emails").fetchone()["cnt"]
        today = datetime.now().strftime("%Y-%m-%d")
        today_count = conn.execute(
            "SELECT COUNT(*) as cnt FROM emails WHERE created_at LIKE ?",
            (f"{today}%",)
        ).fetchone()["cnt"]

        return {
            "total": total,
            "today": today_count,
            "by_status": stats,
        }


# ─── 操作日志 ─────────────────────────────────

def add_log(email_id: int | None, action: str, detail: str = ""):
    """添加操作日志"""
    with get_db() as conn:
        conn.execute(
            "INSERT INTO operation_logs (email_id, action, detail) VALUES (?, ?, ?)",
            (email_id, action, detail)
        )


def get_logs(email_id: int | None = None, limit: int = 100) -> list[dict]:
    """获取操作日志"""
    with get_db() as conn:
        if email_id:
            rows = conn.execute(
                "SELECT * FROM operation_logs WHERE email_id = ? ORDER BY id DESC LIMIT ?",
                (email_id, limit)
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM operation_logs ORDER BY id DESC LIMIT ?",
                (limit,)
            ).fetchall()
        return [dict(r) for r in rows]
