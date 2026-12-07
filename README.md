# wechat-4x-kit

在 **Windows** 上**只读**地读取本机微信 4.1 / 4.2 的聊天记录：取密钥、解密数据库、列出会话与消息、把语音转成文字、导出为可做检索/知识库的格式。

> 实测环境：Windows 微信 **4.2.1.11**，20 个数据库全部取到密钥（7.4 秒），消息与语音均验证通过。

---

## ⚠️ 使用前必读

- 仅用于**读取你自己账号、你自己设备**上的数据。
- 全流程**只读**：不修改微信进程，不修改数据库，不发送任何消息，不连接网络（下载模型除外）。
- `~/.wechat-readonly-mcp/all_keys.json` 是数据库密钥，等同于聊天记录的钥匙：**不要提交、不要上传来路不明的仓库、不要分享**。
- 聊天记录中包含第三方个人信息，导出与二次使用请自行评估当地法律与合规要求（尤其是医疗、金融等敏感行业）。
- 本项目不含任何聊天数据，也不内置任何密钥。

---

## 能力

| 能力 | 说明 |
|---|---|
| 取密钥 | 扫描 `Weixin.exe` 内存中的 `com.Tencent.WCDB.Config.Cipher` 配置对象，逐库 HMAC-SHA512 验签 |
| 解密 | SQLCipher 4：4096 页、AES-256-CBC、尾 80 字节保留区（IV + HMAC） |
| 会话 / 消息 | 列表、按人/群翻页读取、按类型过滤 |
| 语音转文字 | SILK v3 → 16kHz PCM → SenseVoiceSmall 本地离线识别 |
| 全量导出 | 逐会话 Markdown + `messages.jsonl` + 语音 CSV，另出**脱敏版** |
| 环境自检 | Python / 依赖 / 微信版本 / 数据目录 / 内存标记 / ASR 模型 |
| 断点诊断 | 密钥提取失败时定位到具体阶段 |

## 环境要求

- Windows 10/11
- Python 3.10+
- 微信 4.1 / 4.2 **已登录**（密钥在登录后才可用）
- 读取进程内存需要**管理员权限**（部分环境同用户即可，失败时提权）

## 安装

```powershell
git clone https://github.com/a148325128-max/wechat-4x-kit.git
cd wechat-4x-kit
powershell -ExecutionPolicy Bypass -File scripts\install.ps1
```

或手动：

```powershell
pip install -r requirements.txt
```

## 使用

### 1. 自检

```powershell
python scripts\check_env.py
python scripts\check_env.py --account-dir "C:\Users\you\Documents\xwechat_files\wxid_xxx_abcd"
```

### 2. 取密钥

```powershell
# 管理员权限
python scripts\extract_keys.py --account-dir "C:\Users\you\Documents\xwechat_files\wxid_xxx_abcd"
```

### 3. 读数据

```powershell
python scripts\wx.py sessions --limit 20
python scripts\wx.py messages --chat "某人" --limit 30
python scripts\wx.py messages --chat "某人" --limit 20 --voice
python scripts\wx.py export   --chat "某人" --out 某人.md --limit 2000 --voice
```

### 4. 全量导出

```powershell
python scripts\export_all.py --account-dir "C:\...\wxid_xxx_abcd" --out .\export
```

产出：

```
export/
├─ INDEX.md              会话索引
├─ summary.json          统计
├─ raw/                  原始记录（含个人隐私，勿外传）
│  ├─ 01_<会话名>.md
│  ├─ messages.jsonl     每行一条，便于向量化
│  └─ voices.csv         语音转写明细
└─ redacted/             脱敏版（手机号 / 证件号 / wxid 打码）
```

### 5. 语音（可选）

```powershell
python scripts\download_model.py      # SenseVoice int8，约 228MB
python scripts\test_voice_chain.py    # 不依赖微信的自测
```

## 原理简述

1. **密钥**：微信 4.1+ 不再把明文库密钥常驻内存，只保留加密配置。WCDB 会把 `com.Tencent.WCDB.Config.Cipher` 作为配置项名注册，顺着其字符串指针找到节点，再取 `cfg_ptr + 0x88` 处的对象，读出 XOR 混淆的 blob，解出 `x'<key><salt>'` 字面量。
2. **解密**：按 SQLCipher 4 布局逐页 AES-256-CBC 解密；第 1 页跳过 16 字节 salt 并补回 `SQLite format 3` 头；同时处理 WAL 帧。
3. **语音**：`message/media_0.db` 的 `VoiceInfo` 表存 SILK v3 流，`silk-python` 解码为 PCM，`sherpa-onnx` + SenseVoiceSmall 离线识别。

更细的说明见 [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)。

## 已知限制

- 必须**已登录**且保持微信运行。
- 微信大版本升级会重建数据库（salt 变化），需要重新取密钥。
- 语音只有**本地已落盘**的才能转写；未下载的语音没有数据。
- 识别结果保留口语与口吃，数字会做 ITN 规范化；专业名词可能出错。
- 仅在 Windows 微信 4.2.1.11 上实测，其他版本可能需要调整结构偏移（用 `diag_cipher.py` 定位）。

## 排错

| 现象 | 处理 |
|---|---|
| `Weixin.exe 未运行` | 启动并登录微信 |
| `PID=xxx 打不开` | 用管理员 PowerShell |
| `No database keys` | 确认已登录（非扫码页）；跑 `diag_cipher.py` 看断点 |
| 语音为空 | 先跑 `download_model.py`；确认该语音本地有数据 |
| 中文乱码 | `chcp 65001`，或 `$env:PYTHONIOENCODING="utf-8"` |

## 致谢

- [wechat-readonly-mcp](https://github.com/Sereneoned/wechat-readonly-mcp)（MIT）— `Config.Cipher` 扫描、SQLCipher 4 解密、SILK 解码与 SenseVoice 集成的实现基础，本项目以 `vendor/` 形式引用。
- [wcdb-key-tool](https://github.com/TANGandXUE/wcdb-key-tool)（MIT）— 微信 4.1+ 密钥思路参考。
- [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx)（Apache-2.0）、[SenseVoice](https://github.com/FunAudioLLM/SenseVoice)（Apache-2.0）、[silk-python](https://github.com/foyoux/pilk)。

## 许可

MIT，见 [LICENSE](LICENSE)。`vendor/` 下代码遵循其原始许可，见 [NOTICE.md](NOTICE.md)。

---

## English

`wechat-4x-kit` is a **read-only**, local-only toolkit for **your own** WeChat 4.1/4.2 data on Windows: extract per-database keys from the running client's memory, decrypt SQLCipher 4 databases, list chats and messages, transcribe SILK voice messages offline, and export everything (plus a redacted copy) for search or RAG.

It never modifies WeChat, never sends messages, and never uploads your data. Use it only on your own account and device.
