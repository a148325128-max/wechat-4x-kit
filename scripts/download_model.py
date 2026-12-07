# 下载 SenseVoice 离线 ASR 模型（约 228MB）
#   python scripts\download_model.py
#   python scripts\download_model.py --mirror https://hf-mirror.com
#
# 目标目录: ~/.wechat-readonly-mcp/asr_models/sense-voice-int8
# 已存在则跳过。若目标机器可直连 HuggingFace，可把 --mirror 换成 https://huggingface.co

import argparse
import sys
import urllib.request
from pathlib import Path

REPO = "csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17"
FILES = ["model.int8.onnx", "tokens.txt"]
DEST = Path.home() / ".wechat-readonly-mcp" / "asr_models" / "sense-voice-int8"


def download(url, out):
    tmp = out.with_suffix(out.suffix + ".part")
    with urllib.request.urlopen(url, timeout=120) as r, open(tmp, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        while True:
            chunk = r.read(1024 * 256)
            if not chunk:
                break
            f.write(chunk)
            done += len(chunk)
            if total:
                pct = done / total * 100
                print(f"\r    {out.name}: {done/1024/1024:6.1f}/{total/1024/1024:.1f} MB ({pct:5.1f}%)",
                      end="", flush=True)
    print()
    tmp.replace(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mirror", default="https://hf-mirror.com")
    a = ap.parse_args()

    DEST.mkdir(parents=True, exist_ok=True)
    base = f"{a.mirror.rstrip('/')}/{REPO}/resolve/main"
    print(f"镜像: {a.mirror}\n目标: {DEST}\n")
    for name in FILES:
        out = DEST / name
        if out.exists() and out.stat().st_size > 0:
            print(f"[skip] {name} 已存在 ({out.stat().st_size/1024/1024:.1f} MB)")
            continue
        print(f"[get ] {name}")
        try:
            download(f"{base}/{name}", out)
        except Exception as e:
            print(f"[x] 下载失败: {e}")
            print("    换镜像重试，例如 --mirror https://huggingface.co")
            return 1
    print("\n[+] 模型就绪")
    return 0


if __name__ == "__main__":
    sys.exit(main())
