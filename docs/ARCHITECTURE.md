# 架构与实现说明

面向想改代码或适配新版本的人。

## 1. 数据目录

微信 4.x 的数据根目录（默认在 `Documents\xwechat_files`，也可自定义）：

```
xwechat_files/
└─ <wxid_xxxx_abcd>/          # 每个登录过的账号一个目录
   ├─ db_storage/             # 加密数据库
   │  ├─ session/session.db   # 会话列表
   │  ├─ message/message_N.db # 消息分片
   │  ├─ message/media_0.db   # 语音/媒体元数据（VoiceInfo）
   │  ├─ message/message_fts.db
   │  ├─ contact/contact.db
   │  ├─ favorite/ sns/ ...
   ├─ msg/                    # 附件（file/attach/video）
   └─ config/
```

识别"当前活跃账号"的简单办法：看哪个 `db_storage\session\session.db` 最近被写。

## 2. 加密格式

微信 4.x 用 SQLCipher 4，但做了定制。实测参数：

| 项 | 值 |
|---|---|
| 页大小 | 4096 |
| 加密算法 | AES-256-CBC |
| 每页保留区 | 80 字节 = IV(16) + HMAC-SHA512(64) |
| 第 1 页 | 前 16 字节为 salt，明文从第 16 字节开始 |
| MAC | `HMAC-SHA512(mac_key, 密文页 + 页号LE)`，`mac_key = PBKDF2-SHA512(enc_key, salt^0x3A, 2)` |
| 每个库 | **各自独立的 enc_key 与 salt** |

页面解密：

```
第 1 页:  明文页 = "SQLite format 3\0" + AES-CBC-dec(enc_key, IV, page[16 : 4096-80])
其余页:   明文页 = AES-CBC-dec(enc_key, IV, page[0 : 4096-80])
```

`IV = page[4096-80 : 4096-80+16]`。WAL 帧同理，需单独处理再回放。

验签是判断"key 对不对"的唯一可靠方式，不要靠尝试打开数据库。

## 3. 密钥从哪来

4.0 时代：内存里直接有 `x'<hex>'` 形式的 raw key，被动扫即得（已失效）。

4.1+：raw key 不再常驻，只保留加密配置。WCDB 会把配置项名注册到一张表里，因此可以顺着名字找对象：

```
① 在进程内存中搜索 ASCII "com.Tencent.WCDB.Config.Cipher"   → 得到名字地址 A
② 搜索 (A, len) 这个 16 字节组合（指针 + 长度）              → 定位 map 节点
③ 回读节点 node = addr - 0x10, 0x50 字节
   校验 node[0x10] == A 且 node[0x18] == len
④ cfg_ptr = node[0x28]
⑤ obj = *(cfg_ptr + 0x88)，取 obj[0x8]=dptr, obj[0x10]=dlen
⑥ blob = mem[dptr : dptr+dlen]（≤1024 字节）
⑦ decoded = blob XOR 重复掩码
⑧ 从 decoded 中匹配 x'<64~192 hex>' → 前 64 位是 key，接着 32 位是 salt
⑨ 用 HMAC 验签确认
```

XOR 掩码（16 字节，循环使用）：

```
d2c74424 58020000 00488944 2450488b
45004884 4c244848 89442540 48584c24
```

关键点：第 ⑤ 步的偏移 **0x88** 与第 ③ 步的节点偏移 **0x28** 是版本相关的。`scripts/diag_cipher.py` 会打印每一步的命中数，升级微信后若在第 5 步归零，多半是这两个偏移变了。

## 4. 消息存储

- 每个会话的表名是 `Msg_<md5(username)>`，分散在 `message_0..N.db` 里。
- 正文列可能是 zstd 压缩（`WCDB_CT_message_content = 4`），需解压后再解析。
- 消息类型走 protobuf 风格的 sub_type，文本/图片/语音/链接/引用等需要分别处理。
- 引用消息（quote）与 appmsg（链接、小程序、文件）需要额外解析 XML。

## 5. 语音

```
media_0.db.VoiceInfo(local_id, svr_id, create_time, chat_name_id, voice_data)
        │  voice_data = SILK v3 流（常带前导 0x02）
        ▼
silk-python: decode(blob, sample_rate=16000) → int16 PCM
        ▼
sherpa-onnx OfflineRecognizer.from_sense_voice(model.int8.onnx, tokens.txt,
                                               use_itn=True, language="auto")
        ▼
文本（中/英/日/韩/粤）
```

- 只有本地已落盘的语音才有 `voice_data`；没下载过的语音转不了。
- 识别结果按 `(chat, local_id)` 缓存在 `~/.wechat-readonly-mcp/voice_cache`。

## 6. 图片（可选）

- 老格式：XOR / AES+XOR。
- V2 格式：文件头 `07 08 V2 08 07`，每账号独立 16 字节 AES-ECB key + 尾部 XOR。
- key 可由 `kvcomm` 离线派生：`aes_key = md5(f"{code}{wxid}")[:16]`，`xor_key = code & 0xFF`，`code` 取自 `Tencent\xwechat\net\kvcomm\key_*.statistic`。
- 解出来可能是 `wxgf` 容器（内嵌 HEVC 单帧），需要转码成 JPEG。

## 7. 模块映射

| 文件 | 职责 |
|---|---|
| `vendor/wechat-readonly-mcp/server/crypto_engine.py` | 密钥扫描、页面/WAL 解密、图片解码、DB 缓存 |
| `vendor/wechat-readonly-mcp/server/wechat_store.py` | 会话、消息、联系人、语音等业务查询 |
| `vendor/wechat-readonly-mcp/server/voice_engine.py` | SILK 解码 + SenseVoice 推理 + 缓存 |
| `scripts/check_env.py` | 环境自检 |
| `scripts/extract_keys.py` | 取密钥并落盘 |
| `scripts/diag_cipher.py` | 密钥提取的断点诊断 |
| `scripts/wx.py` | 会话/消息/语音 CLI |
| `scripts/export_all.py` | 全量导出（原始 + 脱敏） |
| `scripts/download_model.py` | 下载 ASR 模型 |
| `scripts/test_voice_chain.py` | 不依赖微信的语音链路自测 |

## 8. 适配新版本的套路

1. 跑 `check_env.py`，确认能读到 `Config.Cipher` 标记。
2. 跑 `diag_cipher.py`，看断在第几阶段：
   - 阶段 1 为 0 → 配置项名变了。
   - 阶段 2/3 为 0 → map 节点布局变了。
   - 阶段 4 为 0 → `node[0x28]` 偏移变了。
   - 阶段 5 为 0 → `cfg_ptr+0x88` 偏移或 XOR 掩码变了，或微信未登录。
3. 用调试器（x64dbg）在 `setCipherKey` 下断，观察 `UnsafeData` 的指针与长度，反推新偏移。
4. 解出来的 blob 先看是否含 `x'<hex>'`；掩码不对时可以尝试用已知明文 `78 27`（`x'`）反推掩码字节。
