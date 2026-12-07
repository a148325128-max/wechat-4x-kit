# 全量导出：把某个账号所有会话导出为可做知识库的格式
#
#   python scripts\export_all.py --account-dir "D:\...\xwechat_files\wxid_xxx_abcd"
#   python scripts\export_all.py --account-dir "..." --out "D:\kb" --no-voice
#
# 产出：
#   out\raw\<序号>_<会话名>.md      原始逐条记录
#   out\raw\messages.jsonl          全量消息（每行一条，便于做 RAG/检索）
#   out\raw\voices.csv              语音转写明细
#   out\redacted\...                同一批内容的脱敏版（手机号/证件号/wxid）
#   out\INDEX.md                    索引导航

import argparse
import csv
import json
import re
import sys
from datetime import datetime
from pathlib import Path

PKG = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PKG / "vendor" / "wechat-readonly-mcp" / "server"))

from wechat_store import WeChatReadonlyStore  # noqa: E402

BAD_CHARS = re.compile(r'[\\/:*?"<>|\r\n\t]')
RE_PHONE = re.compile(r"(?<!\d)(1[3-9]\d)(\d{4})(\d{4})(?!\d)")
RE_ID = re.compile(r"(?<!\d)(\d{6})(\d{8})(\d{3}[\dXx])(?!\d)")
RE_WXID = re.compile(r"wxid_[0-9a-zA-Z]{6,}")


def slug(name, idx):
    s = BAD_CHARS.sub("_", (name or "未命名")).strip()[:60]
    return f"{idx:02d}_{s}"


def redact(text):
    if not text:
        return text
    t = RE_PHONE.sub(r"\1****\3", text)
    t = RE_ID.sub(lambda m: m.group(1) + "*" * 8 + m.group(3), t)
    t = RE_WXID.sub("wxid_***", t)
    return t


def fmt_msg(m, conv=lambda x: x):
    ts = m.get("time") or ""
    who = conv(m.get("sender") or "")
    text = m.get("text") or ""
    if m.get("voice_text"):
        text = f"[语音 {m.get('voice_duration_sec', 0)}s] {m['voice_text']}"
    elif m.get("type") == "voice":
        text = "[语音 无本地数据]"
    return f"- **[{ts}] {who}**：{conv(text)}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--account-dir", required=True)
    ap.add_argument("--out", default="")
    ap.add_argument("--no-voice", action="store_true", help="跳过语音转写")
    ap.add_argument("--page", type=int, default=300)
    a = ap.parse_args()

    out = Path(a.out) if a.out else (PKG / "export")
    raw = out / "raw"
    red = out / "redacted"
    raw.mkdir(parents=True, exist_ok=True)
    red.mkdir(parents=True, exist_ok=True)

    store = WeChatReadonlyStore(account_dir=a.account_dir)
    sessions = store.list_sessions(limit=500).get("sessions", [])
    sessions.sort(key=lambda c: (not c.get("is_group"), -(c.get("last_timestamp") or 0)))

    jsonl_raw = open(raw / "messages.jsonl", "w", encoding="utf-8")
    jsonl_red = open(red / "messages.jsonl", "w", encoding="utf-8")
    voice_rows = []
    index_lines = ["# 导出索引", "", f"账号目录：`{a.account_dir}`", ""]
    total_msgs = 0

    for i, c in enumerate(sessions, 1):
        cid, name = c["chat_id"], c.get("name") or c["chat_id"]
        is_group = bool(c.get("is_group"))
        msgs, offset = [], 0
        while True:
            try:
                r = store.get_messages(cid, limit=a.page, offset=offset)
            except Exception as e:
                print(f"  [!] {name} 读取失败: {e}")
                break
            batch = r.get("messages", [])
            msgs.extend(batch)
            if not r.get("has_more") or not batch:
                break
            nxt = r.get("next_offset") or (offset + len(batch))
            if nxt <= offset:  # 防止分页不前进导致死循环
                break
            offset = nxt

        msgs.sort(key=lambda m: (m.get("timestamp") or 0, m.get("local_id") or 0))

        # 语音
        vtext = {}
        if not a.no_voice:
            try:
                vr = store.get_voice_transcripts(cid, limit=200)
                for v in vr.get("voices", []):
                    vtext[v["local_id"]] = v
                    voice_rows.append({
                        "chat": name, "chat_id": cid, "time": v.get("time"),
                        "sender": v.get("sender"), "duration_sec": v.get("duration_sec"),
                        "text": v.get("text", ""), "error": v.get("error", ""),
                    })
            except Exception as e:
                print(f"  [!] {name} 语音失败: {e}")

        for m in msgs:
            v = vtext.get(m.get("local_id"))
            if v:
                m["voice_text"] = v.get("text", "")
                m["voice_duration_sec"] = v.get("duration_sec", 0.0)

        # 写 markdown
        head = [f"# {name}", "", f"- chat_id: `{cid}`", f"- 类型: {'群聊' if is_group else '单聊'}",
                f"- 消息数: {len(msgs)}", ""]
        for tag, conv, target in (("raw", lambda x: x, raw), ("redacted", redact, red)):
            head_r = [f"# {conv(name)}", "", f"- chat_id: `{cid}`",
                      f"- 类型: {'群聊' if is_group else '单聊'}", f"- 消息数: {len(msgs)}", ""]
            body = "\n".join(fmt_msg(m, conv) for m in msgs)
            (target / f"{slug(name, i)}.md").write_text("\n".join(head_r) + body + "\n", encoding="utf-8")

        for m in msgs:
            base = {
                "chat": name, "chat_id": cid, "is_group": is_group,
                "time": m.get("time"), "timestamp": m.get("timestamp"),
                "sender": m.get("sender"), "type": m.get("type"),
                "text": m.get("text", ""),
                "voice_text": m.get("voice_text", ""),
                "voice_duration_sec": m.get("voice_duration_sec", 0),
                "file_name": m.get("file_name", ""),
            }
            jsonl_raw.write(json.dumps(base, ensure_ascii=False) + "\n")
            base_r = dict(base)
            for k in ("chat", "sender", "text", "voice_text", "file_name"):
                base_r[k] = redact(base_r.get(k, ""))
            jsonl_red.write(json.dumps(base_r, ensure_ascii=False) + "\n")

        total_msgs += len(msgs)
        index_lines.append(f"- [{i:02d}] {'群' if is_group else '单'} **{name}** — {len(msgs)} 条"
                           f"（文件 `{slug(name, i)}.md`）")
        print(f"[{i:02d}/{len(sessions)}] {name}: {len(msgs)} 条, 语音 {len(vtext)}")

    jsonl_raw.close()
    jsonl_red.close()

    with open(raw / "voices.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["chat", "chat_id", "time", "sender", "duration_sec", "text", "error"])
        w.writeheader()
        w.writerows(voice_rows)

    with open(red / "voices.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["chat", "chat_id", "time", "sender", "duration_sec", "text", "error"])
        w.writeheader()
        for r in voice_rows:
            w.writerow({**r, "chat": redact(r["chat"]), "sender": redact(r["sender"]), "text": redact(r["text"])})

    summary = {
        "account_dir": a.account_dir,
        "exported_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "chats": len(sessions),
        "groups": sum(1 for c in sessions if c.get("is_group")),
        "messages": total_msgs,
        "voices": len(voice_rows),
    }
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    index_lines += ["", f"合计：{len(sessions)} 个会话，{total_msgs} 条消息，{len(voice_rows)} 条语音"]
    (out / "INDEX.md").write_text("\n".join(index_lines), encoding="utf-8")

    print(f"\n[+] 完成：{len(sessions)} 会话 / {total_msgs} 消息 / {len(voice_rows)} 语音")
    print(f"    输出目录：{out}")


if __name__ == "__main__":
    sys.exit(main())
