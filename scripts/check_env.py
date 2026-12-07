# 环境自检：把"能不能跑"一次性问清楚
# 用法: python scripts\check_env.py [--account-dir "C:\Users\you\Documents\xwechat_files\wxid_xxx_abcd"]

import argparse
import ctypes
import ctypes.wintypes as wt
import os
import subprocess
import sys
from pathlib import Path

PKG = Path(__file__).resolve().parents[1]
SERVER = PKG / "vendor" / "wechat-readonly-mcp" / "server"
sys.path.insert(0, str(SERVER))

OK, WARN, BAD = "[ OK ]", "[WARN]", "[FAIL]"
issues = []


def line(tag, msg):
    print(f"{tag} {msg}")


def check_python():
    v = sys.version_info
    if v >= (3, 10):
        line(OK, f"Python {v.major}.{v.minor}.{v.micro}")
    else:
        line(BAD, f"Python {v.major}.{v.minor} 过低，需要 >= 3.10")
        issues.append("python")


def check_deps():
    needed = [("Crypto", "pycryptodome", True), ("zstandard", "zstandard", True),
              ("pysilk", "silk-python", False), ("sherpa_onnx", "sherpa-onnx", False),
              ("numpy", "numpy", False)]
    for mod, pip_name, core in needed:
        try:
            __import__(mod)
            line(OK, f"依赖 {pip_name}")
        except Exception:
            tag = BAD if core else WARN
            line(tag, f"依赖缺失 {pip_name}  →  pip install {pip_name}")
            if core:
                issues.append(pip_name)


def file_version(path):
    try:
        size = ctypes.windll.version.GetFileVersionInfoSizeW(str(path), None)
        if not size:
            return ""
        buf = ctypes.create_string_buffer(size)
        if not ctypes.windll.version.GetFileVersionInfoW(str(path), 0, size, buf):
            return ""
        ptr = ctypes.c_void_p()
        ln = ctypes.c_uint()
        if not ctypes.windll.version.VerQueryValueW(buf, "\\", ctypes.byref(ptr), ctypes.byref(ln)):
            return ""
        val = ctypes.cast(ptr, ctypes.POINTER(ctypes.c_uint32 * 4)).contents
        ms, ls = val[2], val[3]
        return f"{ms >> 16}.{ms & 0xFFFF}.{ls >> 16}.{ls & 0xFFFF}"
    except Exception:
        return ""


def weixin_procs():
    r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq Weixin.exe", "/FO", "CSV", "/NH"],
                       capture_output=True, text=True, errors="ignore",
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    out = []
    for ln in r.stdout.strip().splitlines():
        p = [x.strip('"') for x in ln.split('","')]
        if len(p) >= 5:
            try:
                out.append((int(p[1]), int(p[4].replace(",", "").replace(" K", "").strip() or 0)))
            except ValueError:
                pass
    return out


def check_wechat():
    procs = weixin_procs()
    if not procs:
        line(BAD, "Weixin.exe 未运行 → 先启动并扫码登录微信")
        issues.append("weixin-not-running")
        return
    k32 = ctypes.windll.kernel32
    for pid, kb in sorted(procs, key=lambda x: -x[1]):
        h = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        path = ""
        if h:
            try:
                buf = ctypes.create_unicode_buffer(1024)
                n = wt.DWORD(1024)
                if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
                    path = buf.value
            finally:
                k32.CloseHandle(h)
        ver = file_version(path) if path else ""
        line(OK, f"Weixin.exe PID={pid} {kb//1024}MB  版本={ver or '未知'}  {path}")


def account_candidates(explicit=""):
    seen, out = set(), []

    def add(p):
        try:
            p = Path(p).expanduser()
        except Exception:
            return
        if p.is_dir() and str(p) not in seen:
            seen.add(str(p))
            out.append(p)

    if explicit:
        add(explicit)
    env = os.environ.get("WECHAT_ACCOUNT_DIR", "")
    if env:
        add(env)
    for letter in "CDEFGH":
        drive = Path(f"{letter}:\\")
        if not drive.exists():
            continue
        for name in ("xwechat_files", "聊天记录\\xwechat_files", "WeChat Files", "Weixin\\xwechat_files"):
            root = drive / name
            if not root.is_dir():
                continue
            for child in root.iterdir():
                if child.is_dir() and (child / "db_storage").is_dir():
                    add(child)
    docs = Path.home() / "Documents"
    for name in ("xwechat_files", "WeChat Files"):
        root = docs / name
        if root.is_dir():
            for child in root.iterdir():
                if child.is_dir() and (child / "db_storage").is_dir():
                    add(child)
    return out


def describe_account(p):
    dbs = list((p / "db_storage").rglob("*.db"))
    newest = 0.0
    for f in dbs[:400]:
        try:
            newest = max(newest, f.stat().st_mtime)
        except OSError:
            pass
    import time
    ts = time.strftime("%Y-%m-%d %H:%M", time.localtime(newest)) if newest else "?"
    line(OK, f"数据目录 {p}  库={len(dbs)} 个  最后写入={ts}")


def check_marker(account):
    """Config.Cipher 标记是否存在 —— 判断微信是否已把加密配置加载进内存"""
    try:
        from crypto_engine import (WINDOWS_CONFIG_CIPHER_NAME, _enum_proc_regions,
                                   _get_weixin_pids, _read_proc_mem)
    except Exception as e:
        line(WARN, f"无法加载扫描器: {e}")
        return
    k32 = ctypes.windll.kernel32
    total = 0
    for pid, _kb in _get_weixin_pids():
        h = k32.OpenProcess(0x0410, False, pid)
        if not h:
            line(WARN, f"PID={pid} 打不开 → 需要管理员权限运行")
            return
        try:
            for base, size in _enum_proc_regions(h):
                data = _read_proc_mem(h, base, size)
                if data:
                    total += data.count(WINDOWS_CONFIG_CIPHER_NAME)
        finally:
            k32.CloseHandle(h)
    if total:
        line(OK, f"Config.Cipher 标记命中 {total} 处")
    else:
        line(WARN, "未找到 Config.Cipher 标记 → 微信可能未登录，或版本结构已变")
        issues.append("no-cipher-marker")


def check_model():
    d = Path.home() / ".wechat-readonly-mcp" / "asr_models"
    found = list(d.rglob("model.int8.onnx")) if d.is_dir() else []
    if found:
        size = found[0].stat().st_size / 1024 / 1024
        line(OK, f"ASR 模型 {found[0].parent}  ({size:.0f} MB)")
    else:
        line(WARN, "ASR 模型未找到 → 语音转文字前先跑 python scripts\\download_model.py")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--account-dir", default="", help="微信账号目录（含 db_storage 的那一层）")
    a = ap.parse_args()

    print("=" * 62)
    print(" 微信 4.x 交接包 · 环境自检")
    print("=" * 62)
    check_python()
    check_deps()
    print("-" * 62)
    check_wechat()
    print("-" * 62)
    accts = account_candidates(a.account_dir)
    if not accts:
        line(BAD, "没找到微信数据目录 → 用 --account-dir 指定（含 db_storage 的那层）")
        issues.append("no-data-dir")
    for p in accts:
        describe_account(p)
    print("-" * 62)
    if a.account_dir or accts:
        check_marker(a.account_dir)
    check_model()
    print("-" * 62)
    if issues:
        print(f"存在 {len(issues)} 项待处理: {', '.join(issues)}")
        return 1
    print("环境检查通过。注意：这不代表已登录，能否取到密钥以 extract_keys.py 的结果为准。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
