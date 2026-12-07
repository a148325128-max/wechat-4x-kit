# 语音链路自测：不依赖微信，验证 SILK 编解码 + SenseVoice 识别是否可用
#   python scripts\test_voice_chain.py
#   python scripts\test_voice_chain.py --wav 你的.wav

import argparse
import io
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

DEFAULT_TEXT = "今天下午三点开会，记得带上合同和发票。"
MODEL_ROOT = Path.home() / ".wechat-readonly-mcp" / "asr_models"


def synth_wav(path: Path, text: str) -> bool:
    """用 Windows 自带中文语音合成一段 16k 单声道测试音"""
    ps = f'''
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$s.SelectVoice("Microsoft Huihui Desktop")
$f = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000,[System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen,[System.Speech.AudioFormat.AudioChannel]::Mono)
$s.SetOutputToWaveFile("{path}", $f)
$s.Speak("{text}")
$s.Dispose()
'''
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                           capture_output=True, text=True, timeout=120)
        return path.is_file() and r.returncode == 0
    except Exception as e:
        print(f"[!] 合成失败: {e}")
        return False


def find_model():
    if not MODEL_ROOT.is_dir():
        return None
    for child in MODEL_ROOT.rglob("tokens.txt"):
        d = child.parent
        if (d / "model.int8.onnx").is_file() or (d / "model.onnx").is_file():
            return d
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wav", default="")
    a = ap.parse_args()

    try:
        import pysilk
        import sherpa_onnx
    except Exception as e:
        print(f"[x] 缺依赖: {e}\n    pip install silk-python sherpa-onnx numpy")
        return 2

    model_dir = find_model()
    if not model_dir:
        print("[x] 模型未找到 → 先跑 python scripts\\download_model.py")
        return 2

    txt_path = None
    tmpdir = Path(__import__("tempfile").gettempdir())
    if a.wav:
        wav = Path(a.wav)
        expect = ""
    else:
        wav = tmpdir / "_wx_voice_test.wav"
        expect = DEFAULT_TEXT
        print("合成测试音…")
        if not synth_wav(wav, expect):
            print("[x] 合成失败（可能没有中文语音）。请用 --wav 指定一段 16k wav")
            return 2

    with wave.open(str(wav)) as w:
        rate, pcm = w.getframerate(), w.readframes(w.getnframes())
    print(f"音频: {rate}Hz {len(pcm)/2/rate:.2f}s")

    buf = io.BytesIO()
    pysilk.encode(io.BytesIO(pcm), buf, rate, 24000, tencent=True)
    silk = buf.getvalue()
    print(f"SILK: {len(silk)} 字节, 头={silk[:10]!r}, 压缩比={len(pcm)/max(1,len(silk)):.1f}x")

    out = io.BytesIO()
    pysilk.decode(io.BytesIO(silk), out, rate)
    samples = np.frombuffer(out.getvalue(), dtype=np.int16).astype(np.float32) / 32768.0
    print(f"解码: {len(samples)/rate:.2f}s PCM")

    rec = sherpa_onnx.OfflineRecognizer.from_sense_voice(
        model=str(model_dir / ("model.int8.onnx" if (model_dir / "model.int8.onnx").is_file() else "model.onnx")),
        tokens=str(model_dir / "tokens.txt"), num_threads=4, use_itn=True, language="auto")
    st = rec.create_stream()
    st.accept_waveform(rate, samples)
    rec.decode_stream(st)
    got = (st.result.text or "").strip()
    print(f"\n识别结果: {got}")
    if expect:
        print(f"期望结果: {expect}")
        print(f"文字一致: {'是' if got == expect else '否（数字/标点可能有规范化差异）'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
