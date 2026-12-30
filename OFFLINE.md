# Viper8K · 2026-12-30 离线批次 / Offline inventory

未做真机验证。以下仅核对本批本地文件，不代表所有历史版本或其他构建环境。非官方项目，不提供厂商固件下载。

| 文件 / File | Bytes | SHA-256 | 证据 / Evidence |
|---|---:|---|---|
| `Viper8K_0091_Rollback_v1.03.01.exe` | 23457748 | `b60e6f16974e29c0241550f5a2e8d5175a6be646f49078ca68e2fcdb98b68205` | reference-match |
| `Viper8K_0091_Unlock_v1.99.00.exe` | 23457939 | `b24ccdad222708f94df9d4d7c6abb70f6ed2aea15b8d653d81d9a71e46122920` | reference-match |

仅校验同名、同批次文件。PowerShell：`Get-FileHash -Algorithm SHA256 -LiteralPath 文件路径`。校验失败请停止使用。

**reference-match**：对应仓库既有 SHA-256，未在本轮重新构建。 / Matched the existing reference, not rebuilt in this round.

[本批清单](SHA256SUMS_OFFLINE.txt) · [机器可读记录](offline-bundle.json) · [仓库说明](README.md)
