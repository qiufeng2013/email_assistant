# -*- coding: utf-8 -*-
"""
AI 邮件助理 - AI 引擎模块
调用 LLM 进行邮件语义解析、意图识别、优先级判定和回复生成。
"""

import json
import logging
from openai import OpenAI

import config

logger = logging.getLogger(__name__)

# 两个客户端：分析用轻量模型，回复用主模型
analysis_client = None
reply_client = None


def _get_analysis_client() -> OpenAI:
    """获取用于邮件分析的客户端（轻量模型）"""
    global analysis_client
    if analysis_client is None:
        analysis_client = OpenAI(
            api_key=config.OPENAI_ANALYSIS_API_KEY or config.OPENAI_API_KEY,
            base_url=config.OPENAI_ANALYSIS_BASE_URL or config.OPENAI_BASE_URL,
        )
    return analysis_client


def _get_reply_client() -> OpenAI:
    """获取用于回复生成的客户端（主模型）"""
    global reply_client
    if reply_client is None:
        reply_client = OpenAI(
            api_key=config.OPENAI_API_KEY,
            base_url=config.OPENAI_BASE_URL,
        )
    return reply_client


def _get_analysis_model() -> str:
    """获取分析模型名称"""
    return config.OPENAI_ANALYSIS_MODEL or config.OPENAI_MODEL


# ─────────────────────────────────────────────
#  邮件分析
# ─────────────────────────────────────────────

ANALYSIS_PROMPT = """请分析以下邮件，返回一个 JSON 对象，包含以下字段：

1. "intent": 邮件意图分类，可选值包括:
   - "inquiry" (咨询/提问)
   - "request" (请求/求助)
   - "notification" (通知/告知)
   - "complaint" (投诉/不满)
   - "follow_up" (跟进/催促)
   - "greeting" (问候/社交)
   - "spam" (垃圾邮件/推广)
   - "other" (其他)

2. "priority": 优先级，可选值: "high", "normal", "low"

3. "sender_type": 发件人类型:
   - "individual" (个人)
   - "organization" (组织/公司)
   - "automated" (自动发送/系统)
   - "unknown" (未知)

4. "summary": 邮件摘要（不超过100字）

5. "key_points": 关键信息点的列表（数组）

6. "requires_reply": 是否需要回复 (true/false)

7. "compliance_check": 合规性检查结果:
   - "safe" (安全可回复)
   - "sensitive" (敏感，需人工审核)
   - "risky" (有风险，建议不回复)

8. "language": 邮件使用的语言 (如 "zh", "en")

请只返回 JSON 对象，不要添加其他文字。

---
发件人: {sender} ({sender_name})
主题: {subject}
正文:
{body}
"""


def analyze_email(sender: str, sender_name: str, subject: str, body: str) -> dict:
    """
    分析邮件内容，返回结构化分析结果。

    Returns:
        dict: 包含 intent, priority, sender_type, summary 等字段
    """
    try:
        prompt = ANALYSIS_PROMPT.format(
            sender=sender,
            sender_name=sender_name,
            subject=subject,
            body=body[:3000],  # 限制长度
        )

        analysis_model = _get_analysis_model()
        response = _get_analysis_client().chat.completions.create(
            model=analysis_model,
            messages=[
                {"role": "system", "content": "你是一个专业的邮件分析助手。请严格按照要求返回 JSON 格式。"},
                {"role": "user", "content": prompt},
            ],
            temperature=0.1,
            max_tokens=800,
        )

        logger.info(f"邮件分析使用模型: {analysis_model}")

        result_text = response.choices[0].message.content.strip()

        # 清理可能的 markdown 代码块标记
        if result_text.startswith("```"):
            lines = result_text.split("\n")
            result_text = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])

        analysis = json.loads(result_text)
        logger.info(f"邮件分析完成: intent={analysis.get('intent')}, priority={analysis.get('priority')}")
        return analysis

    except json.JSONDecodeError as e:
        logger.error(f"AI 分析结果解析失败: {e}")
        return {
            "intent": "other",
            "priority": "normal",
            "sender_type": "unknown",
            "summary": "AI 分析失败",
            "key_points": [],
            "requires_reply": True,
            "compliance_check": "sensitive",
            "language": "zh",
        }
    except Exception as e:
        logger.error(f"调用 AI 分析失败: {e}")
        return {
            "intent": "other",
            "priority": "normal",
            "sender_type": "unknown",
            "summary": f"分析出错: {str(e)}",
            "key_points": [],
            "requires_reply": True,
            "compliance_check": "sensitive",
            "language": "zh",
        }


# ─────────────────────────────────────────────
#  回复生成
# ─────────────────────────────────────────────

REPLY_PROMPT = """请根据以下邮件内容和分析结果，生成一封专业的回复邮件。

【原始邮件】
发件人: {sender} ({sender_name})
主题: {subject}
正文:
{body}

【AI 分析结果】
意图: {intent}
优先级: {priority}
摘要: {summary}
关键信息点: {key_points}

【回复要求】
1. 语言使用: {language}
2. 语气应专业且友好
3. 直接回复核心内容，不要冗长
4. 如果邮件有具体问题，尽量给出有帮助的回答
5. 结尾使用恰当的问候语
6. 不要在回复中提及"AI"或"自动回复"

请直接输出回复邮件的正文内容，不需要包含邮件头部（收件人、主题等）。
"""


def generate_reply(
    sender: str,
    sender_name: str,
    subject: str,
    body: str,
    analysis: dict,
) -> str:
    """
    根据邮件内容和分析结果生成回复草稿。

    Returns:
        str: 回复正文
    """
    try:
        prompt = REPLY_PROMPT.format(
            sender=sender,
            sender_name=sender_name,
            subject=subject,
            body=body[:3000],
            intent=analysis.get("intent", "other"),
            priority=analysis.get("priority", "normal"),
            summary=analysis.get("summary", ""),
            key_points=", ".join(analysis.get("key_points", [])),
            language=analysis.get("language", "zh"),
        )

        response = _get_reply_client().chat.completions.create(
            model=config.OPENAI_MODEL,
            messages=[
                {"role": "system", "content": config.SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            temperature=0.7,
            max_tokens=1000,
        )

        logger.info(f"回复生成使用模型: {config.OPENAI_MODEL}")

        reply = response.choices[0].message.content.strip()
        logger.info(f"回复生成完成，长度: {len(reply)} 字符")
        return reply

    except Exception as e:
        logger.error(f"生成回复失败: {e}")
        return f"[回复生成失败: {str(e)}]"
