# wechat-4x-kit

在 **Windows** 上**只读**导出本机微信 4.1 / 4.2 的聊天记录，并支持**纯本地离线语音转文字**——一键生成原始留档 + 自动打码脱敏版，直接用来搭建你的 **AI 个人知识库**。

> **实测数据（Windows 微信 4.2.1.11）**：
> - 数据库密钥：**20 / 20 个库全部通过**（用时 **7.36 秒**）
> - 离线语音转录：**24 条本地真实语音全部成功出字**（0 空结果、0 报错），**5 秒语音约 0.30 秒出字**（本地 CPU，支持 **中 / 英 / 日 / 韩 / 粤**），全程不联网、零 API 费用

---

## ⚠️ 使用前必读

- 仅用于**读取你自己账号、你自己设备**上的数据。
- 全流程**只读**：不修改微信进程，不修改数据库，不发送任何消息，除首次下载语音识别模型外全程不联网。
- `~/.wechat-readonly-mcp/all_keys.json` 是数据库密钥，等同于聊天记录的钥匙：**不要分享、不要上传网盘、不要提交到任何代码仓库**。
- 聊天记录中包含第三方个人信息，导出与二次使用请自行评估当地法律与合规要求（尤其是医疗、金融等敏感行业）。
- 本项目不含任何聊天数据，也不内置任何密钥。

---

## 核心能力

| 能力 | 说明 |
|---|---|
| **离线语音转文字（亮点）** | 自动解码本地已落盘的 SILK v3 语音 → 16kHz PCM → `SenseVoiceSmall` 本地 CPU 离线识别（中/英/日/韩/粤，5 秒音频约 0.3 秒出字，不联网零费用） |
| **适配 4.1 / 4.2 取密钥** | 扫描 `Weixin.exe` 内存中的 `com.Tencent.WCDB.Config.Cipher` 配置对象，逐库 HMAC-SHA512 验签 |
| **SQLCipher 4 解密** | 4096 页、AES-256-CBC、尾 80 字节保留区（IV + HMAC）与 WAL 帧还原 |
| **一键导出 AI 个人知识库** | 输出逐会话 Markdown + `messages.jsonl`（适合 RAG/检索）+ `voices.csv`（语音转写明细），并自动生成**脱敏版**（手机号 / 身份证号 / wxid 打码） |
| **环境自检 & 断点诊断** | 一键检查 Python / 依赖 / 微信版本 / 数据目录 / ASR 模型；失败时 `diag_cipher.py` 定位到具体阶段 |

---

## 不会敲代码？直接丢给本地 AI 助手帮你装

如果你电脑里装了本地 AI 助手（如 Antigravity、Claude Code、Codex、Cursor 等），直接复制下面这段话发给它，它会自动帮你检查环境、装依赖、下语音模型并一步步引导你完成导出：

```text
请帮我克隆并配置 GitHub 开源项目 a148325128-max/wechat-4x-kit：
1. 检查本机 Python (3.10+) 并运行 scripts/install.ps1 安装依赖；
2. 运行 scripts/download_model.py 下载本地离线语音识别模型，并用 scripts/test_voice_chain.py 验证语音转文字链路；
3. 指导我用管理员权限完成本机只读自检、提取密钥，并导出包含语音转文字的脱敏版目录，用来搭建我的本地 AI 个人知识库。
注意：全程只读本地操作，绝不上传任何密钥或聊天数据。
```

---

## 环境要求

- Windows 10 / 11
- Python 3.10+
- 微信 4.1 / 4.2 **已扫码登录并保持运行**（密钥在登录后才可用）
- 提取密钥步骤需要**管理员权限** PowerShell

---

## 手动上手 5 步走

### 1. 拉取代码并安装依赖

```powershell
git clone https://github.com/a148325128-max/wechat-4x-kit.git
cd wechat-4x-kit
powershell -ExecutionPolicy Bypass -File scripts\install.ps1
```

（脚本会优先使用国内清华镜像加速安装，失败自动回退官方源；也可手动执行 `pip install -r requirements.txt`。）

### 2. 下载离线语音识别模型（要转录语音请先跑这步！）

```powershell
# 下载 SenseVoiceSmall int8 离线模型（约 228MB，默认走国内镜像，一次下载永久离线）
python scripts\download_model.py

# 不依赖微信的语音转文字链路自测（确认本地离线识别正常）
python scripts\test_voice_chain.py
```

> 若电脑可直接访问 HuggingFace，也可指定：`python scripts\download_model.py --mirror https://huggingface.co`。  
> 仅需导出文字、不需要转录语音时可跳过此步（导出时加 `--no-voice`）。

### 3. 环境自检 & 取密钥

用**管理员身份**打开 PowerShell（先执行 `chcp 65001` 避免中文乱码）：

```powershell
chcp 65001
python scripts\check_env.py
```

确认自检输出的账号目录（含 `db_storage` 的那一层），再运行取密钥：

```powershell
python scripts\extract_keys.py --account-dir "C:\Users\you\Documents\xwechat_files\wxid_xxx_abcd"
```

成功后会看到类似 `[+] 命中 20/20 个库，用时 7.36s`，本地密钥保存在 `~/.wechat-readonly-mcp/all_keys.json`（**切勿外传**）。

### 4. 读取聊天记录 & 单独转录语音

```powershell
# 查看最近 20 个会话
python scripts\wx.py sessions --limit 20

# 读取某个会话最近 20 条消息，并顺带把语音转成文字
python scripts\wx.py messages --chat "某人" --limit 20 --voice

# 仅提取并离线转录某个会话里的语音条
python scripts\wx.py voice --chat "某人" --limit 30

# 导出单个会话为 Markdown（含语音转写文字）
python scripts\wx.py export --chat "某人" --out 某人.md --limit 2000 --voice
```

### 5. 一键全量导出，搭建 AI 个人知识库

```powershell
python scripts\export_all.py --account-dir "C:\Users\you\Documents\xwechat_files\wxid_xxx_abcd" --out .\export
```

导出目录结构（默认包含全部已落盘语音的离线转写文字；如想跳过语音可加 `--no-voice`）：

```text
export/
├─ INDEX.md              # 全部会话索引导航
├─ summary.json          # 会话 / 消息 / 语音统计
├─ raw/                  # 原始留档（含个人隐私，仅限本地妥善保管）
│  ├─ 01_<会话名>.md
│  ├─ messages.jsonl     # 每行一条结构化记录，便于向量化 / RAG
│  └─ voices.csv         # 全部本地语音的离线转写明细表
└─ redacted/             # 自动脱敏版（手机号 / 身份证号 / wxid 已自动打码，适合直接喂给本地 AI 做个人知识库）
```

---

## 原理简述

1. **密钥**：微信 4.1+ 不再把明文库密钥常驻内存，只保留加密配置。WCDB 会把 `com.Tencent.WCDB.Config.Cipher` 作为配置项名注册，顺着其字符串指针找到节点，再取 `cfg_ptr + 0x88` 处的对象，读出 XOR 混淆的 blob，解出 `x'<key><salt>'` 字面量并逐库 HMAC-SHA512 验签。
2. **解密**：按 SQLCipher 4 布局逐页 AES-256-CBC 解密；第 1 页跳过 16 字节 salt 并补回 `SQLite format 3` 头；同时处理 WAL 帧。
3. **语音**：`message/media_0.db` 的 `VoiceInfo` 表存 SILK v3 流（约为原始 PCM 的 1/13），`silk-python` 解码为 16kHz PCM，`sherpa-onnx` + `SenseVoiceSmall` 在本地 CPU 离线识别，识别结果自动缓存。

更细的说明见 [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)。

---

## 已知限制

- 必须**已登录**且保持微信运行。
- 微信大版本升级会重建数据库（salt 变化），需要重新取密钥。
- 语音只有**电脑本地已落盘/已下载缓存**的才能转写；未下载到本地的语音没有音频数据。
- 离线识别结果会保留口语与停顿，数字会做 ITN 规范化；生僻人名、专业名词可能存在误差。
- 仅在 Windows 微信 4.2.1.11 上实测，其他版本可能需要调整结构偏移（用 `scripts\diag_cipher.py` 定位）。

---

## 排错

| 现象 | 处理 |
|---|---|
| `Weixin.exe 未运行` | 启动并登录微信 |
| `PID=xxx 打不开` | 用管理员 PowerShell 运行 |
| `No database keys` | 确认已登录（非扫码页）；跑 `python scripts\diag_cipher.py` 看断点 |
| 语音为空或未转写 | 先跑 `python scripts\download_model.py`；确认该语音已在电脑本地缓存落盘 |
| 中文乱码 | `chcp 65001`，或 `$env:PYTHONIOENCODING="utf-8"` |

---

## 致谢

- [wechat-readonly-mcp](https://github.com/Sereneoned/wechat-readonly-mcp)（MIT）— `Config.Cipher` 扫描、SQLCipher 4 解密、SILK 解码与 SenseVoice 集成的实现基础，本项目以 `vendor/` 形式引用。
- [wcdb-key-tool](https://github.com/TANGandXUE/wcdb-key-tool)（MIT）— 微信 4.1+ 密钥思路参考。
- [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx)（Apache-2.0）、[SenseVoice](https://github.com/FunAudioLLM/SenseVoice)（Apache-2.0）、[silk-python](https://github.com/foyoux/pilk)。

## 许可

MIT，见 [LICENSE](LICENSE)。`vendor/` 下代码遵循其原始许可，见 [NOTICE.md](NOTICE.md)。

---

## English

`wechat-4x-kit` is a **read-only**, local-only toolkit for **your own** WeChat 4.1/4.2 data on Windows: extract per-database keys from the running client's memory, decrypt SQLCipher 4 databases, list chats and messages, **transcribe local SILK voice messages offline** (SenseVoiceSmall, zh/en/ja/ko/yue, ~0.3s for 5s audio on CPU, zero cloud API cost), and export everything (plus an auto-redacted copy) for search or personal AI knowledge bases (RAG).

It never modifies WeChat, never sends messages, and never uploads your data. Use it only on your own account and device.
