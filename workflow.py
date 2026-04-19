# -*- coding: utf-8 -*-
"""
AI 邮件助理 - 工作流引擎
主流程编排：拉取 → 预处理 → AI 分析 → 生成回复 → 等待审核。
"""

import re
import json
import logging
from datetime import datetime

import config
import database as db
import email_manager
import ai_engine

logger = logging.getLogger(__name__)

# AI 调用失败后最大重试次数（跨轮询累计）
MAX_AI_RETRIES = 3


# ─── 预处理工具 ────────────────────────────────

def _clean_body(raw_body: str) -> str:
    """
    邮件正文预处理：
    - 去除多余空行
    - 去除签名块
    - 去除转发/引用头
    """
    if not raw_body:
        return ""

    lines = raw_body.split("\n")
    cleaned = []
    for line in lines:
        stripped = line.strip()
        # 检测常见签名分隔符
        if stripped in ("--", "---", "— ", "___"):
            break
        # 跳过引用行（> 开头）
        if stripped.startswith(">"):
            continue
        cleaned.append(line)

    text = "\n".join(cleaned)
    # 合并多个连续空行为一个
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _should_skip(sender: str, subject: str) -> bool:
    """检查是否应跳过该邮件（基于配置规则）"""
    rules = config.AUTO_REPLY_RULES

    # 检查忽略发件人
    if sender.lower() in [s.lower() for s in rules.get("ignore_senders", [])]:
        return True

    # 检查忽略域名
    domain = sender.split("@")[-1].lower() if "@" in sender else ""
    if domain in [d.lower() for d in rules.get("ignore_domains", [])]:
        return True

    # 检查忽略主题关键词
    subject_lower = subject.lower()
    for kw in rules.get("ignore_subject_keywords", []):
        if kw.lower() in subject_lower:
            return True

    return False


def _determine_priority(sender: str, ai_priority: str) -> str:
    """综合判定优先级"""
    rules = config.AUTO_REPLY_RULES
    domain = sender.split("@")[-1].lower() if "@" in sender else ""

    if domain in [d.lower() for d in rules.get("high_priority_domains", [])]:
        return "high"
    return ai_priority


# ─── 主流程 ───────────────────────────────────

def process_single_email(email_data: dict) -> int | None:
    """
    处理单封邮件的完整流程。
    返回数据库中的 email_id，如果跳过则返回 None。
    """
    sender = email_data.get("sender", "")
    subject = email_data.get("subject", "")
    message_id = email_data.get("message_id", "")

    # ── Step 0: 重复检查：如果邮件已在数据库中，直接跳过 ──
    if message_id and db.email_exists(message_id):
        logger.debug(f"邮件已存在，跳过: [{subject}] (message_id={message_id})")
        return None

    # ── Step 1: 过滤检查 ──
    if _should_skip(sender, subject):
        logger.info(f"跳过邮件: [{subject}] from {sender}")
        eid = db.insert_email(email_data)
        if eid == 0:
            return None
        db.update_email(eid, status="SKIPPED")
        db.add_log(eid, "SKIPPED", "命中过滤规则")
        return None

    # ── Step 2: 存入数据库 ──
    eid = db.insert_email(email_data)
    if eid == 0:
        logger.warning(f"邮件已存在或插入失败: {message_id}")
        return None
    db.add_log(eid, "FETCHED", "邮件拉取成功")

    # ── Step 3: 预处理 ──
    body_clean = _clean_body(email_data.get("body_raw", ""))
    db.update_email(eid, body_clean=body_clean, status="PREPROCESSED")
    db.add_log(eid, "PREPROCESSED", f"正文清洗完成，长度: {len(body_clean)}")

    # ── Step 4: AI 分析 ──
    analysis = ai_engine.analyze_email(
        sender=sender,
        sender_name=email_data.get("sender_name", ""),
        subject=subject,
        body=body_clean,
    )

    # 检查 AI 分析是否失败（通过摘要字段判断）
    ai_analysis_failed = analysis.get("summary", "").startswith(("分析出错:", "AI 分析失败"))

    priority = _determine_priority(sender, analysis.get("priority", "normal"))
    analysis["priority"] = priority

    db.update_email(
        eid,
        ai_analysis=json.dumps(analysis, ensure_ascii=False),
        intent=analysis.get("intent", "other"),
        priority=priority,
        status="ANALYZED" if not ai_analysis_failed else "AI_FAILED",
    )
    db.add_log(eid, "ANALYZED", f"intent={analysis.get('intent')}, priority={priority}")

    # 如果 AI 分析失败，不继续生成回复，等待下次重试
    if ai_analysis_failed:
        logger.warning(f"AI 分析失败 [id={eid}]: [{subject}]，将在后续轮询中重试")
        db.add_log(eid, "AI_FAILED", f"AI 分析失败: {analysis.get('summary', '')}")
        return eid

    # ── Step 4.5: 合规性 & 回复必要性检查 ──
    if not analysis.get("requires_reply", True):
        db.update_email(eid, status="SKIPPED")
        db.add_log(eid, "SKIPPED", "AI 判定无需回复")
        return eid

    if analysis.get("compliance_check") == "risky":
        db.update_email(eid, status="SKIPPED")
        db.add_log(eid, "SKIPPED", "合规性检查: risky，跳过回复")
        return eid

    # ── Step 5: 生成回复草稿 ──
    draft = ai_engine.generate_reply(
        sender=sender,
        sender_name=email_data.get("sender_name", ""),
        subject=subject,
        body=body_clean,
        analysis=analysis,
    )

    # 检查回复生成是否失败
    if draft.startswith("[回复生成失败:"):
        db.update_email(eid, draft_reply=draft, status="AI_FAILED")
        db.add_log(eid, "AI_FAILED", f"回复生成失败: {draft}")
        logger.warning(f"回复生成失败 [id={eid}]: [{subject}]")
        return eid

    db.update_email(eid, draft_reply=draft, status="PENDING_REVIEW")
    db.add_log(eid, "DRAFT_GENERATED", f"回复草稿生成完成，长度: {len(draft)}")

    logger.info(f"邮件处理完成 [id={eid}]: [{subject}] → 等待人工审核")
    return eid


def _retry_failed_emails():
    """
    重试 AI 处理失败的邮件（最多重试 MAX_AI_RETRIES 次）。
    """
    failed_emails = db.get_emails_by_status("AI_FAILED", limit=10)
    if not failed_emails:
        return 0

    retried = 0
    for email_record in failed_emails:
        eid = email_record["id"]
        # 检查重试次数：通过统计 AI_FAILED 日志条数
        logs = db.get_logs(email_id=eid, limit=100)
        fail_count = sum(1 for l in logs if l["action"] == "AI_FAILED")
        if fail_count >= MAX_AI_RETRIES:
            logger.info(f"邮件 [id={eid}] AI 重试已达上限 ({MAX_AI_RETRIES}次)，标记为跳过")
            db.update_email(eid, status="SKIPPED")
            db.add_log(eid, "SKIPPED", f"AI 调用失败超过 {MAX_AI_RETRIES} 次，放弃处理")
            continue

        sender = email_record["sender"]
        subject = email_record.get("subject", "")
        body_clean = email_record.get("body_clean", "")
        sender_name = email_record.get("sender_name", "")

        logger.info(f"重试 AI 处理 [id={eid}]: [{subject}] (第 {fail_count + 1} 次)")

        # 重试 AI 分析
        analysis = ai_engine.analyze_email(
            sender=sender, sender_name=sender_name,
            subject=subject, body=body_clean,
        )

        ai_analysis_failed = analysis.get("summary", "").startswith(("分析出错:", "AI 分析失败"))
        if ai_analysis_failed:
            db.add_log(eid, "AI_FAILED", f"重试分析失败: {analysis.get('summary', '')}")
            continue

        priority = _determine_priority(sender, analysis.get("priority", "normal"))
        analysis["priority"] = priority
        db.update_email(
            eid,
            ai_analysis=json.dumps(analysis, ensure_ascii=False),
            intent=analysis.get("intent", "other"),
            priority=priority,
            status="ANALYZED",
        )

        if not analysis.get("requires_reply", True):
            db.update_email(eid, status="SKIPPED")
            db.add_log(eid, "SKIPPED", "AI 判定无需回复")
            retried += 1
            continue

        if analysis.get("compliance_check") == "risky":
            db.update_email(eid, status="SKIPPED")
            db.add_log(eid, "SKIPPED", "合规性检查: risky，跳过回复")
            retried += 1
            continue

        # 生成回复
        draft = ai_engine.generate_reply(
            sender=sender, sender_name=sender_name,
            subject=subject, body=body_clean, analysis=analysis,
        )

        if draft.startswith("[回复生成失败:"):
            db.add_log(eid, "AI_FAILED", f"重试生成回复失败: {draft}")
            continue

        db.update_email(eid, draft_reply=draft, status="PENDING_REVIEW")
        db.add_log(eid, "DRAFT_GENERATED", f"重试成功，回复草稿生成完成")
        logger.info(f"重试成功 [id={eid}]: [{subject}] → 等待人工审核")
        retried += 1

    return retried


def run_fetch_and_process():
    """
    运行一轮：拉取未读邮件 → 逐封处理 → 重试失败邮件。
    返回处理结果摘要。
    """
    logger.info("=" * 50)
    logger.info("开始新一轮邮件拉取与处理...")

    emails = email_manager.fetch_unread_emails()

    processed = 0
    skipped = 0
    fetched = len(emails) if emails else 0

    if emails:
        for email_data in emails:
            try:
                result = process_single_email(email_data)
                if result is None:
                    skipped += 1
                else:
                    processed += 1
            except Exception as e:
                logger.error(f"处理邮件异常: {e}", exc_info=True)
                db.add_log(None, "ERROR", str(e))
    else:
        logger.info("本轮无新邮件")

    # 重试之前 AI 失败的邮件
    retried = _retry_failed_emails()
    if retried > 0:
        logger.info(f"重试处理了 {retried} 封 AI 失败邮件")

    summary = {
        "fetched": fetched,
        "processed": processed,
        "skipped": skipped,
        "retried": retried,
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    logger.info(f"本轮处理完成: {summary}")
    db.add_log(None, "POLL_COMPLETE", json.dumps(summary, ensure_ascii=False))

    return summary


def approve_and_send(email_id: int, edited_reply: str | None = None) -> bool:
    """
    审核通过并发送回复。

    Args:
        email_id: 邮件 ID
        edited_reply: 如果人工编辑了回复，传入编辑后的内容
    """
    email_record = db.get_email(email_id)
    if not email_record:
        logger.error(f"邮件不存在: {email_id}")
        return False

    reply_body = edited_reply or email_record.get("draft_reply", "")
    if not reply_body:
        logger.error(f"没有回复内容: {email_id}")
        return False

    # 更新回复内容（如果被编辑过）
    if edited_reply:
        db.update_email(email_id, draft_reply=edited_reply)

    db.update_email(email_id, status="APPROVED")
    db.add_log(email_id, "APPROVED", "人工审核通过")

    # 发送邮件
    subject = email_record.get("subject", "")
    if not subject.lower().startswith("re:"):
        subject = f"Re: {subject}"

    success = email_manager.send_email(
        to=email_record["sender"],
        subject=subject,
        body=reply_body,
        reply_to_message_id=email_record.get("message_id", ""),
    )

    if success:
        db.update_email(
            email_id,
            status="SENT",
            sent_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        )
        db.add_log(email_id, "SENT", f"回复已发送至 {email_record['sender']}")
        return True
    else:
        db.update_email(email_id, status="SEND_FAILED")
        db.add_log(email_id, "SEND_FAILED", "邮件发送失败")
        return False


def reject_email(email_id: int, reason: str = ""):
    """拒绝回复"""
    db.update_email(email_id, status="REJECTED", review_comment=reason)
    db.add_log(email_id, "REJECTED", reason or "人工拒绝回复")
