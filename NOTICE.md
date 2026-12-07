# Third-Party Notices

本项目包含或依赖以下第三方组件，均遵循其原始许可。

## 随仓库分发的代码

### wechat-readonly-mcp

- 许可：MIT License，Copyright (c) 2026 Sereneoned
- 上游：https://github.com/Sereneoned/wechat-readonly-mcp
- 位置：`vendor/wechat-readonly-mcp/`（已保留原 `LICENSE`）
- 用途：`Config.Cipher` 密钥扫描、SQLCipher 4 页面解密、SILK 语音解码、SenseVoice 推理封装
- 说明：本项目以库的形式引用，未修改其源码

## pip 安装的运行时依赖（不随仓库分发）

| 组件 | 许可 | 用途 |
|---|---|---|
| PyCryptodome | BSD / Public Domain | AES-CBC / AES-ECB |
| zstandard | BSD-3-Clause | 解压消息行（`WCDB_CT_message_content = 4`） |
| silk-python | MIT | SILK v3 语音解码 |
| sherpa-onnx | Apache-2.0 | 离线语音识别推理 |
| NumPy | BSD-3-Clause | 音频数组处理 |

## 可选模型（不随仓库分发）

- **SenseVoiceSmall**（sherpa-onnx int8 量化版）— Apache-2.0，FunAudioLLM
  由 `scripts/download_model.py` 从镜像下载。

## 技术参考

- **wcdb-key-tool**（MIT）：Windows 微信 4.1+ `com.Tencent.WCDB.Config.Cipher` 只读结构布局与 SQLCipher 4 验签思路
- **wechat-cli**（Apache-2.0）：微信 4.0 时代的内存取密钥方案

## 商标

WeChat / 微信 为腾讯公司商标。本项目与腾讯公司无任何关联，未获得其授权或背书。
