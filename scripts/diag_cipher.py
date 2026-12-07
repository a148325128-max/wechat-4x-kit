# Config.Cipher 阶段诊断：定位取密钥到底断在哪一步
#   python scripts\diag_cipher.py
#
# 阶段1 标记 → 阶段2 (指针,长度) 对 → 阶段3 节点校验 → 阶段4 cfg_ptr → 阶段5 blob/字面量
# 若阶段 1-4 全通、阶段 5 为 0：通常是微信未登录（配置对象还没填）。

import ctypes
import re
import struct
import sys
from pathlib import Path

PKG = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PKG / "vendor" / "wechat-readonly-mcp" / "server"))

from crypto_engine import (  # noqa: E402
    WINDOWS_CONFIG_CIPHER_NAME as NAME,
    WINDOWS_CONFIG_XOR_MASK as MASK,
    WINDOWS_MAX_USER_ADDRESS as MAXA,
    _enum_proc_regions,
    _get_weixin_pids,
    _read_proc_mem,
    _u64,
    _xor_repeat,
)

RE_LIT = re.compile(rb"[xX]'([0-9a-fA-F]{64,192})'")
k32 = ctypes.windll.kernel32
NL = len(NAME)


def main():
    pids = _get_weixin_pids()
    print(f"进程: {[(p, m // 1024) for p, m in pids]}")
    if not pids:
        print("[x] Weixin.exe 未运行")
        return 2

    for pid, _kb in pids:
        h = k32.OpenProcess(0x0410, False, pid)
        if not h:
            print(f"[x] PID={pid} 打不开（需管理员）err={ctypes.get_last_error()}")
            continue
        try:
            regs = _enum_proc_regions(h)
            print(f"\nPID={pid} 区域 {len(regs)} 个，合计 {sum(s for _, s in regs)/1024/1024:.0f}MB")

            needles = set()
            for base, size in regs:
                d = _read_proc_mem(h, base, size)
                if not d:
                    continue
                p = d.find(NAME)
                while p >= 0:
                    needles.add(base + p)
                    p = d.find(NAME, p + 1)
            print(f"阶段1 标记: {len(needles)} 处 {[hex(a) for a in list(needles)[:4]]}")
            if not needles:
                continue

            pats = [struct.pack("<Q", a) + struct.pack("<Q", NL) for a in needles]
            hits = node_ok = cfg_ok = blob_ok = lit = 0
            for base, size in regs:
                d = _read_proc_mem(h, base, size)
                if not d:
                    continue
                for pat in pats:
                    p = d.find(pat)
                    while p >= 0:
                        hits += 1
                        node = _read_proc_mem(h, base + p - 0x10, 0x50)
                        if node and len(node) >= 0x40 and _u64(node, 0x10) in needles and _u64(node, 0x18) == NL:
                            node_ok += 1
                            cfg = _u64(node, 0x28)
                            if 0x10000 <= cfg < MAXA:
                                cfg_ok += 1
                                obj = _read_proc_mem(h, cfg + 0x88, 0x28)
                                if obj and len(obj) >= 0x18:
                                    dptr, dlen = _u64(obj, 8), _u64(obj, 0x10)
                                    if 0 < dlen <= 1024 and 0x10000 <= dptr < MAXA:
                                        blob = _read_proc_mem(h, dptr, int(dlen))
                                        if blob and len(blob) == dlen:
                                            blob_ok += 1
                                            dec = _xor_repeat(blob, MASK)
                                            ms = RE_LIT.findall(dec)
                                            lit += len(ms)
                                            print(f"  blob@{hex(dptr)} len={dlen} 字面量={len(ms)} 头={dec[:20]!r}")
                        p = d.find(pat, p + 1)
            print(f"阶段2 指针对: {hits}")
            print(f"阶段3 节点通过: {node_ok}")
            print(f"阶段4 cfg_ptr 有效: {cfg_ok}")
            print(f"阶段5 blob 读出: {blob_ok}  字面量累计: {lit}")
            if cfg_ok and not blob_ok:
                print("\n[诊断] 配置对象存在但为空 → 微信很可能还未登录")
        finally:
            k32.CloseHandle(h)
    return 0


if __name__ == "__main__":
    sys.exit(main())
