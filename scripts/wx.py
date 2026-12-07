# 会话 / 消息 / 语音 读取 CLI（只读）
#
#   python scripts\wx.py sessions  --limit 20
#   python scripts\wx.py messages  --chat "张三" --limit 50
#   python scripts\wx.py messages  --chat "张三" --limit 20 --voice
#   python scripts\wx.py voice     --chat "张三" --limit 30
#   python scripts\wx.py export    --chat "张三" --out 张三.md --limit 500 --voice
#
# 公共参数: --account-dir "D:\...\xwechat_files\wxid_xxx_abcd"   --json

import argparse
import json
import sys
from pathlib import Path

PKG = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PKG / "vendor" / "wechat-readonly-mcp" / "server"))

from wechat_store import WeChatReadonlyStore  # noqa: E402


def make_store(account_dir):
    try:
        return WeChatReadonlyStore(account_dir=account_dir or "")
    except Exception as e:
        print(f"[x] 初始化失败: {e}")
        print("    → 用 --account-dir 指定账号目录（含 db_storage 的那层）")
        raise SystemExit(1)


def dump(obj, as_json):
    if as_json:
        print(json.dumps(obj, ensure_ascii=False, indent=2))
        return True
    return False


def cmd_sessions(store, a):
    r = store.list_sessions(limit=a.limit)
    if dump(r, a.json):
        return 0
    items = r.get("sessions", r.get("items", []))
    for s in items[: a.limit]:
        t = s.get("last_time") or ""
        name = s.get("name") or s.get("chat_id") or ""
        unread = s.get("unread") or 0
        preview = (s.get("last_message") or "").replace("\n", " ")[:34]
        flag = f"[{unread}]" if unread else "   "
        print(f"{t} {flag} {name}  |  {preview}")
    return 0


def cmd_messages(store, a):
    r = store.get_messages(a.chat, limit=a.limit, transcribe_voice=a.voice)
    if dump(r, a.json):
        return 0
    total = r.get("total_matched", 0)
    print(f"# {r.get('name')} ({r.get('chat_id')})  共 {total} 条，本页 {r.get('returned', 0)} 条\n")
    for m in r.get("messages", []):
        ts = m.get("time") or ""
        who = m.get("sender") or ""
        typ = m.get("type") or ""
        text = m.get("text") or ""
        if m.get("voice_text"):
            text = f"[语音 {m.get('voice_duration_sec', 0)}s] {m['voice_text']}"
        elif typ == "voice":
            text = f"[语音 {m.get('voice_duration_sec') or '?'}s 未转写]"
        print(f"[{ts}] {who}: {text}")
    return 0


def cmd_voice(store, a):
    r = store.get_voice_transcripts(a.chat, limit=a.limit)
    if dump(r, a.json):
        return 0
    print(f"# {r.get('name')}  命中 {r.get('total_matched')} 条，返回 {r.get('returned')} 条\n")
    for v in r.get("voices", []):
        err = f"  [错误: {v['error']}]" if v.get("error") else ""
        print(f"[{v.get('time')}] {v.get('sender', '')} {v.get('duration_sec', 0)}s  {v.get('text', '')}{err}")
    return 0


def cmd_export(store, a):
    r = store.get_messages(a.chat, limit=a.limit, transcribe_voice=a.voice)
    out = Path(a.out)
    lines = [f"# {r.get('name')} ({r.get('chat_id')})", ""]
    for m in r.get("messages", []):
        ts = m.get("time") or ""
        who = m.get("sender") or ""
        text = m.get("text") or ""
        if m.get("voice_text"):
            text = f"[语音] {m['voice_text']}"
        lines.append(f"- **[{ts}] {who}**: {text}")
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"[+] 已写出 {out}（{len(r.get('messages', []))} 条）")
    return 0


def main():
    argv = sys.argv[1:]

    # --account-dir / --json 允许写在任意位置（子命令前或后都行）
    account_dir = ""
    as_json = False
    rest = []
    i = 0
    while i < len(argv):
        if argv[i] == "--account-dir" and i + 1 < len(argv):
            account_dir = argv[i + 1]
            i += 2
        elif argv[i].startswith("--account-dir="):
            account_dir = argv[i].split("=", 1)[1]
            i += 1
        elif argv[i] == "--json":
            as_json = True
            i += 1
        else:
            rest.append(argv[i])
            i += 1
    argv = rest

    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("sessions"); s.add_argument("--limit", type=int, default=20)
    m = sub.add_parser("messages")
    m.add_argument("--chat", required=True); m.add_argument("--limit", type=int, default=50)
    m.add_argument("--voice", action="store_true", help="顺带转写语音")
    v = sub.add_parser("voice")
    v.add_argument("--chat", required=True); v.add_argument("--limit", type=int, default=30)
    e = sub.add_parser("export")
    e.add_argument("--chat", required=True); e.add_argument("--out", required=True)
    e.add_argument("--limit", type=int, default=500); e.add_argument("--voice", action="store_true")

    a = ap.parse_args(argv)
    a.account_dir = account_dir
    a.json = as_json

    store = make_store(a.account_dir)
    handler = {"sessions": cmd_sessions, "messages": cmd_messages,
               "voice": cmd_voice, "export": cmd_export}[a.cmd]
    try:
        return handler(store, a)
    except RuntimeError as e:
        print(f"[x] {e}")
        print("    → 多半是还没取到密钥。先跑 scripts\\extract_keys.py（需已登录 + 管理员）")
        return 1


if __name__ == "__main__":
    sys.exit(main())
