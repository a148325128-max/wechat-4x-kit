# 提取数据库密钥（微信 4.1+/4.2+ 的 Config.Cipher 路线）
# 用法:
#   python scripts\extract_keys.py --account-dir "C:\Users\you\Documents\xwechat_files\wxid_xxx_abcd"
#   python scripts\extract_keys.py --db-dir "D:\...\db_storage"
# 前提: 微信已登录 + 管理员权限运行本脚本

import argparse
import json
import sys
from pathlib import Path

PKG = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PKG / "vendor" / "wechat-readonly-mcp" / "server"))

from crypto_engine import default_state_dir, extract_all_db_keys  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--account-dir", default="", help="含 db_storage 的账号目录")
    ap.add_argument("--db-dir", default="", help="直接指定 db_storage 目录")
    ap.add_argument("--out", default="", help="输出 json 路径（默认 ~/.wechat-readonly-mcp/all_keys.json）")
    a = ap.parse_args()

    if a.db_dir:
        db_dir = Path(a.db_dir)
    elif a.account_dir:
        db_dir = Path(a.account_dir) / "db_storage"
    else:
        print("[!] 需要 --account-dir 或 --db-dir")
        return 2
    if not db_dir.is_dir():
        print(f"[!] 目录不存在: {db_dir}")
        return 2

    out = Path(a.out) if a.out else (default_state_dir() / "all_keys.json")
    print(f"数据目录: {db_dir}")
    print(f"输出: {out}\n")

    try:
        res = extract_all_db_keys(str(db_dir), out)
    except Exception as e:
        msg = str(e)
        print(f"[x] 提取失败: {msg}")
        if "not running" in msg.lower():
            print("    → 微信没启动，先登录")
        elif "No database keys" in msg:
            print("    → 内存里没有可用的 Cipher 配置。检查：")
            print("      1) 微信是否真的已登录（不是停在扫码页）")
            print("      2) 是否用管理员权限运行")
            print("      3) 微信版本是否被改造过（结构可能变化）")
        return 1

    print(f"[+] 命中 {res['matched']}/{res['total']} 个库，用时 {res['elapsed_sec']}s")
    for rel, info in res["keys"].items():
        print(f"    {rel:48s} key={info['enc_key'][:16]}…  salt={info['salt'][:12]}…")

    print("\n[!] all_keys.json 里是真密钥，等同于聊天记录的钥匙：")
    print("    不要发给别人、不要提交到 git、不要放进共享网盘。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
