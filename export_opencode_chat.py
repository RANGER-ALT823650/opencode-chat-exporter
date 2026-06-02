#!/usr/bin/env python3
"""
OpenCode Chat Exporter — 导出 OpenCode 聊天记录为 Markdown / 纯文本 / JSON。

自动过滤：
  - 工具调用 / 终端命令
  - 推理过程 (reasoning)
  - Step 标记 (step-start, step-finish)
  - 文件 / patch 内容
  - 系统事件 (model-switched 等)

用法:
  python3 export_opencode_chat.py                     # 交互模式
  python3 export_opencode_chat.py <session_id>          # 导出指定会话
  python3 export_opencode_chat.py <session_id> -f out.md # 导出到指定文件
  python3 export_opencode_chat.py --all                  # 全量导出
  python3 export_opencode_chat.py --setup               # 重新配置路径
"""

import argparse
import json
import os
import re
import sqlite3
import sys
from datetime import datetime, timezone


CONFIG_DIR = os.path.expanduser("~/.config/opencode-export")
CONFIG_FILE = os.path.join(CONFIG_DIR, "config.json")

DEFAULT_DB_PATH = os.path.expanduser("~/.local/share/opencode/opencode.db")
DEFAULT_HISTORY_DIR = os.path.expanduser("~/.local/share/opencode/HISTORY")


# ---- 配置管理 ----

def load_config():
    """加载配置文件，不存在则返回 None。"""
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError):
            return None
    return None


def save_config(db_path, history_dir):
    """保存配置到文件。"""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    config = {"db_path": db_path, "history_dir": history_dir}
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)
    print(f"  配置已保存 → {CONFIG_FILE}\n")


def setup_paths(use_defaults=False):
    """
    首次运行或 --setup 时，确认数据库路径和导出目录。
    返回 (db_path, history_dir)。
    """
    if use_defaults:
        return DEFAULT_DB_PATH, DEFAULT_HISTORY_DIR

    print("\n" + "=" * 60)
    print("  🔧 OpenCode 聊天导出工具 — 首次配置")
    print("=" * 60)
    print()

    # 确认数据库路径
    db_ok = os.path.exists(DEFAULT_DB_PATH)
    if db_ok:
        print(f"  ✓ 已自动检测到 OpenCode 数据库:")
        print(f"    {DEFAULT_DB_PATH}")
        print()
        try:
            ans = input("  按回车确认，或输入新路径: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            sys.exit(0)
        db_path = ans if ans else DEFAULT_DB_PATH
    else:
        print(f"  ⚠ 默认数据库未找到:")
        print(f"    {DEFAULT_DB_PATH}")
        print()
        try:
            db_path = input("  请输入数据库文件路径: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            sys.exit(0)
        if not db_path:
            db_path = DEFAULT_DB_PATH

    print()

    # 确认导出目录
    print(f"  导出聊天记录将保存到:")
    print(f"    {DEFAULT_HISTORY_DIR}")
    print()
    try:
        ans = input("  按回车确认，或输入新目录: ").strip()
    except (EOFError, KeyboardInterrupt):
        print()
        sys.exit(0)
    history_dir = ans if ans else DEFAULT_HISTORY_DIR

    print()
    save_config(db_path, history_dir)
    return db_path, history_dir


# ---- 工具函数 ----

def get_connection(db_path):
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def list_sessions_rows(conn):
    return conn.execute(
        """SELECT id, datetime(time_created/1000, 'unixepoch') as created,
                  date(time_created/1000, 'unixepoch') as day,
                  datetime(time_updated/1000, 'unixepoch') as updated,
                  title
           FROM session
           WHERE title IS NOT NULL AND title != ''
           ORDER BY time_created ASC""",
    ).fetchall()


def to_display_num(real_idx, total):
    """真实索引 (0=最旧) → 显示编号 (1=最新)。"""
    return total - real_idx


def from_display_num(display_num, total):
    """显示编号 → 真实索引。"""
    return total - display_num


def print_sessions(rows):
    total = len(rows)
    print(f"\n{'#':<5} {'时间':<20} {'标题'}")
    print("-" * 80)
    prev_day = None
    for real_idx, r in enumerate(rows):
        display_num = to_display_num(real_idx, total)
        if prev_day is not None and r["day"] != prev_day:
            print()
        print(f"{display_num:<5} {r['created']:<20} {r['title']}")
        prev_day = r["day"]


def parse_selection(raw, max_num):
    """解析用户输入: 1,3,5-8 / all / 单个编号。"""
    raw = raw.strip().lower()
    if raw in ("all", "a", ""):
        return list(range(1, max_num + 1))

    selected = []
    for part in re.split(r"[,\s]+", raw):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            try:
                a, b = part.split("-", 1)
                selected.extend(range(int(a), int(b) + 1))
            except ValueError:
                pass
        else:
            try:
                selected.append(int(part))
            except ValueError:
                pass

    return sorted(set(i for i in selected if 1 <= i <= max_num))


# ---- 核心导出逻辑 ----

def export_session(conn, session_id):
    rows = conn.execute(
        """SELECT m.id as msg_id, m.time_created,
                  json_extract(m.data, '$.role') as role,
                  json_extract(m.data, '$.finish') as finish,
                  json_extract(m.data, '$.agent') as agent
           FROM message m
           WHERE m.session_id = ?
           ORDER BY m.time_created""",
        (session_id,),
    ).fetchall()

    if not rows:
        return None

    msg_map = {r["msg_id"]: dict(r) for r in rows}

    parts = conn.execute(
        """SELECT message_id, json_extract(data, '$.text') as text,
                  json_extract(data, '$.type') as type
           FROM part
           WHERE session_id = ?
             AND json_extract(data, '$.type') = 'text'
           ORDER BY time_created""",
        (session_id,),
    ).fetchall()

    session = conn.execute(
        "SELECT title, time_created FROM session WHERE id = ?", (session_id,)
    ).fetchone()

    messages = []
    for p in parts:
        msg_id = p["message_id"]
        if msg_id not in msg_map:
            continue
        role = msg_map[msg_id]["role"]
        ts = msg_map[msg_id]["time_created"]
        text = p["text"]
        if text and text.strip():
            messages.append((role, ts, text.strip()))

    return {
        "title": session["title"],
        "time_created": session["time_created"],
        "messages": messages,
    }


def merge_consecutive(messages):
    """合并连续同一角色的消息。"""
    if not messages:
        return []
    result = []
    cur_role, cur_ts, cur_texts = messages[0][0], messages[0][1], [messages[0][2]]
    for role, ts, text in messages[1:]:
        if role == cur_role:
            cur_texts.append(text)
        else:
            result.append((cur_role, cur_ts, cur_texts))
            cur_role, cur_ts, cur_texts = role, ts, [text]
    result.append((cur_role, cur_ts, cur_texts))
    return result


def localtime(ts_ms):
    return datetime.fromtimestamp(ts_ms / 1000, tz=timezone.utc).astimezone()


def format_markdown(data):
    lines = []
    title = data["title"]
    dt = localtime(data["time_created"])
    time_str = dt.strftime("%Y-%m-%d %H:%M:%S")

    lines.append(f"# {title}")
    lines.append("")
    lines.append(f"*{time_str}*")
    lines.append("")

    merged = merge_consecutive(data["messages"])
    for role, ts, texts in merged:
        dt = localtime(ts)
        time_str = dt.strftime("%H:%M:%S")
        if role == "user":
            lines.append(f"## 👤 You ({time_str})")
        else:
            lines.append(f"## 🤖 Assistant ({time_str})")
        lines.append("")
        lines.append("\n\n".join(texts))
        lines.append("")

    return "\n".join(lines)


def format_plain(data):
    lines = []
    title = data["title"]
    dt = localtime(data["time_created"])
    time_str = dt.strftime("%Y-%m-%d %H:%M:%S")

    lines.append("=" * 60)
    lines.append(f"  {title}")
    lines.append(f"  {time_str}")
    lines.append("=" * 60)
    lines.append("")

    merged = merge_consecutive(data["messages"])
    for role, ts, texts in merged:
        dt = localtime(ts)
        time_str = dt.strftime("%H:%M:%S")
        label = "You" if role == "user" else "Assistant"
        lines.append(f"[{time_str}] {label}:")
        lines.append("\n---\n".join(texts))
        lines.append("")

    return "\n".join(lines)


def safe_filename(title):
    """将标题转换为安全的文件名。"""
    safe = "".join(c if c.isalnum() or c in " -_" else "_" for c in title)
    safe = safe.strip().replace(" ", "_")
    return safe[:60]


def write_output(content, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    print(f"  ✓ 已导出: {path}")


# ---- 运行模式 ----

def interactive_mode(conn, history_dir, args):
    """交互模式：列出会话、选择、导出。"""
    rows = list_sessions_rows(conn)
    if not rows:
        print("没有找到任何聊天记录。")
        return

    print_sessions(rows)
    total = len(rows)

    print(f"\n共 {total} 个会话（#1 为最新）。")
    print("输入编号选择 (如 1,3,5-8)，输入 all 导出全部，输入 q 退出。\n")

    while True:
        try:
            raw = input("导出哪些? ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if raw.lower() in ("q", "quit", "exit"):
            return
        selected = parse_selection(raw, total)
        if selected:
            break
        print(f"输入无效，请输入 1-{total} 之间的数字、范围 (如 1-3) 或 all。")

    fmt_choice = args.format
    if fmt_choice == "markdown" and not args.stdout:
        try:
            choice = input("格式: [1] Markdown  [2] 纯文本  [3] JSON (默认 1): ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if choice == "3":
            fmt_choice = "json"
        elif choice == "2":
            fmt_choice = "plain"

    print()
    for idx in selected:
        r = rows[total - idx]  # 显示编号 → 真实索引
        data = export_session(conn, r["id"])
        if not data or not data["messages"]:
            print(f"  [{idx}] (无内容) {r['title']}")
            continue

        ext = "json" if fmt_choice == "json" else "md"
        fname = f"{safe_filename(r['title'])}.{ext}"
        path = os.path.join(history_dir, fname)

        if fmt_choice == "json":
            content = json.dumps(data, ensure_ascii=False, indent=2, default=str)
        elif fmt_choice == "plain":
            content = format_plain(data)
        else:
            content = format_markdown(data)

        if args.stdout:
            print(content)
            print(f"\n--- [{idx}] {r['title']} 结束 ---\n")
        else:
            write_output(content, path)

    if not args.stdout:
        print(f"\n✅ 导出完成，文件保存在 {history_dir}/")


def cli_mode(conn, history_dir, args):
    """命令行模式：指定 session_id 或 --all。"""
    if args.all:
        os.makedirs(history_dir, exist_ok=True)
        rows = conn.execute(
            "SELECT id, title FROM session WHERE title IS NOT NULL AND title != '' ORDER BY time_created DESC"
        ).fetchall()
        for r in rows:
            data = export_session(conn, r["id"])
            if not data or not data["messages"]:
                continue
            if args.format == "json":
                content = json.dumps(data, ensure_ascii=False, indent=2, default=str)
                ext = "json"
            else:
                fmt = format_markdown if args.format == "markdown" else format_plain
                content = fmt(data)
                ext = "md"
            path = os.path.join(history_dir, f"{safe_filename(r['title'])}.{ext}")
            write_output(content, path)
        return

    data = export_session(conn, args.session_id)
    if not data:
        print(f"未找到会话: {args.session_id}", file=sys.stderr)
        sys.exit(1)

    if args.format == "json":
        content = json.dumps(data, ensure_ascii=False, indent=2, default=str)
    else:
        fmt = format_markdown if args.format == "markdown" else format_plain
        content = fmt(data)

    if args.stdout:
        print(content)
    elif args.file:
        write_output(content, args.file)
    else:
        ext = "json" if args.format == "json" else "md"
        path = os.path.join(history_dir, f"{safe_filename(data['title'])}.{ext}")
        write_output(content, path)


# ---- 主入口 ----

def main():
    parser = argparse.ArgumentParser(
        description="导出 OpenCode 聊天记录（自动过滤终端命令、推理过程等）"
    )
    parser.add_argument(
        "session_id", nargs="?", help="要导出的会话 ID"
    )
    parser.add_argument(
        "--file", "-f", help="输出文件路径"
    )
    parser.add_argument(
        "--format",
        choices=["markdown", "plain", "json"],
        default="markdown",
        help="输出格式 (默认 markdown)",
    )
    parser.add_argument(
        "--all", action="store_true", help="导出全部会话"
    )
    parser.add_argument(
        "--dir", "-d", help="导出目录 (覆盖配置中的目录)"
    )
    parser.add_argument(
        "--db", help="数据库路径 (覆盖配置中的路径)"
    )
    parser.add_argument(
        "--stdout", action="store_true", help="输出到终端而非文件"
    )
    parser.add_argument(
        "--setup", action="store_true", help="重新配置数据库路径和导出目录"
    )

    args = parser.parse_args()

    # --setup: 重新配置
    if args.setup:
        setup_paths()
        print("重新配置完成，现在可以运行 python3 export_opencode_chat.py 导出聊天记录了。")
        return

    # 加载或新建配置
    config = load_config()

    if config is None:
        db_path, history_dir = setup_paths()
    else:
        db_path = config.get("db_path", DEFAULT_DB_PATH)
        history_dir = config.get("history_dir", DEFAULT_HISTORY_DIR)

    # CLI 参数覆盖配置文件
    if args.db:
        db_path = args.db
    if args.dir:
        history_dir = args.dir

    # 检查数据库
    if not os.path.exists(db_path):
        print(f"❌ 数据库文件不存在: {db_path}")
        print("  请运行 python3 export_opencode_chat.py --setup 重新配置。")
        sys.exit(1)

    conn = get_connection(db_path)

    if args.session_id or args.all or args.file:
        cli_mode(conn, history_dir, args)
    else:
        interactive_mode(conn, history_dir, args)


if __name__ == "__main__":
    main()
