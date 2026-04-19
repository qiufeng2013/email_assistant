# -*- coding: utf-8 -*-
"""
AI 邮件助理 - 邮件管理模块
负责通过 IMAP 拉取未读邮件，通过 SMTP 发送邮件。
"""

import imaplib
import smtplib
import email
import logging
from email.header import decode_header
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.utils import parseaddr, formatdate
from bs4 import BeautifulSoup

import config

logger = logging.getLogger(__name__)


def _decode_str(s):
    """解码邮件头部字符串"""
    if s is None:
        return ""
    decoded_parts = decode_header(s)
    result = []
    for part, charset in decoded_parts:
        if isinstance(part, bytes):
            result.append(part.decode(charset or "utf-8", errors="replace"))
        else:
            result.append(part)
    return "".join(result)


def _extract_body(msg) -> str:
    """从邮件 Message 对象中提取正文（优先纯文本）"""
    body = ""

    if msg.is_multipart():
        for part in msg.walk():
            content_type = part.get_content_type()
            content_disposition = str(part.get("Content-Disposition", ""))

            # 跳过附件
            if "attachment" in content_disposition:
                continue

            if content_type == "text/plain":
                payload = part.get_payload(decode=True)
                if payload:
                    charset = part.get_content_charset() or "utf-8"
                    body = payload.decode(charset, errors="replace")
                    break  # 优先使用纯文本
            elif content_type == "text/html" and not body:
                payload = part.get_payload(decode=True)
                if payload:
                    charset = part.get_content_charset() or "utf-8"
                    html = payload.decode(charset, errors="replace")
                    soup = BeautifulSoup(html, "html.parser")
                    body = soup.get_text(separator="\n", strip=True)
    else:
        payload = msg.get_payload(decode=True)
        if payload:
            charset = msg.get_content_charset() or "utf-8"
            content_type = msg.get_content_type()
            if content_type == "text/html":
                soup = BeautifulSoup(
                    payload.decode(charset, errors="replace"), "html.parser"
                )
                body = soup.get_text(separator="\n", strip=True)
            else:
                body = payload.decode(charset, errors="replace")

    return body.strip()


def fetch_unread_emails(max_count: int | None = None) -> list[dict]:
    """
    通过 IMAP 拉取未读邮件。
    返回邮件信息字典列表。
    """
    if max_count is None:
        max_count = config.AUTO_REPLY_RULES.get("max_emails_per_poll", 20)

    emails_data = []

    try:
        logger.info(f"连接 IMAP 服务器: {config.IMAP_SERVER}:{config.IMAP_PORT}")
        mail = imaplib.IMAP4_SSL(config.IMAP_SERVER, config.IMAP_PORT)
        mail.login(config.EMAIL_ADDRESS, config.EMAIL_AUTH_CODE)
        mail.select("INBOX")

        # 搜索未读邮件
        status, messages = mail.search(None, "UNSEEN")
        if status != "OK":
            logger.warning("搜索未读邮件失败")
            return []

        msg_ids = messages[0].split()
        if not msg_ids:
            logger.info("没有未读邮件")
            return []

        # 限制数量
        msg_ids = msg_ids[:max_count]
        logger.info(f"发现 {len(msg_ids)} 封未读邮件")

        for msg_id in msg_ids:
            try:
                status, msg_data = mail.fetch(msg_id, "(RFC822)")
                if status != "OK":
                    continue

                # 显式标记为已读，防止下次轮询重复拉取
                mail.store(msg_id, '+FLAGS', '\\Seen')

                raw_email = msg_data[0][1]
                msg = email.message_from_bytes(raw_email)

                # 解析发件人
                sender_raw = _decode_str(msg.get("From", ""))
                sender_name, sender_addr = parseaddr(sender_raw)

                # 解析收件人
                recipients = _decode_str(msg.get("To", ""))

                # 解析主题
                subject = _decode_str(msg.get("Subject", ""))

                # 获取 Message-ID
                message_id = msg.get("Message-ID", "")

                # 解析日期
                date_str = msg.get("Date", "")

                # 提取正文
                body = _extract_body(msg)

                email_info = {
                    "message_id": message_id,
                    "sender": sender_addr,
                    "sender_name": sender_name or sender_addr,
                    "recipients": recipients,
                    "subject": subject,
                    "body_raw": body,
                    "received_at": date_str,
                }

                emails_data.append(email_info)
                logger.info(f"  已拉取: [{subject}] from {sender_addr}")

            except Exception as e:
                logger.error(f"解析邮件失败 (id={msg_id}): {e}")
                continue

        mail.logout()

    except imaplib.IMAP4.error as e:
        logger.error(f"IMAP 连接/认证失败: {e}")
    except Exception as e:
        logger.error(f"拉取邮件时出错: {e}")

    return emails_data


def send_email(to: str, subject: str, body: str, reply_to_message_id: str = ""):
    """
    通过 SMTP 发送邮件。

    Args:
        to: 收件人地址
        subject: 邮件主题
        body: 邮件正文
        reply_to_message_id: 如果是回复，填写原邮件的 Message-ID
    """
    try:
        logger.info(f"发送邮件到: {to}, 主题: {subject}")

        msg = MIMEMultipart()
        msg["From"] = config.EMAIL_ADDRESS
        msg["To"] = to
        msg["Date"] = formatdate(localtime=True)
        msg["Subject"] = subject

        # 如果是回复，设置 In-Reply-To 和 References
        if reply_to_message_id:
            msg["In-Reply-To"] = reply_to_message_id
            msg["References"] = reply_to_message_id

        msg.attach(MIMEText(body, "plain", "utf-8"))

        # 使用 SSL 连接
        with smtplib.SMTP_SSL(config.SMTP_SERVER, config.SMTP_PORT) as server:
            server.login(config.EMAIL_ADDRESS, config.EMAIL_AUTH_CODE)
            server.send_message(msg)

        logger.info(f"邮件发送成功: {to}")
        return True

    except smtplib.SMTPException as e:
        logger.error(f"SMTP 发送失败: {e}")
        return False
    except Exception as e:
        logger.error(f"发送邮件时出错: {e}")
        return False
