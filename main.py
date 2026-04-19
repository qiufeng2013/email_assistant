# -*- coding: utf-8 -*-
"""
AI 邮件助理 - 主入口
启动后台邮件轮询 + Flask 审核界面。
"""

import sys
import time
import logging
import threading
from datetime import datetime

import config

import database as db
import workflow
from review_server import create_app


def setup_logging():
    """配置日志系统"""
    log_format = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
    logging.basicConfig(
        level=getattr(logging, config.LOG_LEVEL, logging.INFO),
        format=log_format,
        handlers=[
            logging.FileHandler(config.LOG_FILE, encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
    )


def background_poller(stop_event: threading.Event):
    """
    后台邮件轮询线程。
    定期拉取未读邮件并处理。
    """
    logger = logging.getLogger("poller")
    interval = config.AUTO_REPLY_RULES.get("poll_interval_seconds", 60)

    logger.info(f"后台轮询已启动，间隔 {interval} 秒")

    while not stop_event.is_set():
        try:
            workflow.run_fetch_and_process()
        except Exception as e:
            logger.error(f"轮询异常: {e}", exc_info=True)

        # 等待指定间隔，但可以被提前唤醒以退出
        stop_event.wait(timeout=interval)

    logger.info("后台轮询已停止")


def main():
    """主函数"""
    setup_logging()
    logger = logging.getLogger("main")

    print()
    print("╔══════════════════════════════════════════════╗")
    print("║         📧  AI 邮件助理 v1.0                ║")
    print("║                                              ║")
    print("║  审核界面: http://localhost:{:<5}            ║".format(config.FLASK_PORT))
    print("║  按 Ctrl+C 停止                              ║")
    print("╚══════════════════════════════════════════════╝")
    print()

    # 初始化数据库
    db.init_db()
    logger.info("数据库初始化完成")

    # 启动后台轮询线程
    stop_event = threading.Event()
    poller_thread = threading.Thread(
        target=background_poller,
        args=(stop_event,),
        daemon=True,
    )
    poller_thread.start()
    logger.info("后台轮询线程已启动")

    # 启动 Flask 审核界面
    try:
        app = create_app()
        logger.info(f"Flask 审核界面启动于 http://{config.FLASK_HOST}:{config.FLASK_PORT}")
        app.run(
            host=config.FLASK_HOST,
            port=config.FLASK_PORT,
            debug=False,
            use_reloader=False,
        )
    except KeyboardInterrupt:
        logger.info("正在关闭...")
    finally:
        stop_event.set()
        poller_thread.join(timeout=5)
        logger.info("AI 邮件助理已停止")


if __name__ == "__main__":
    main()
