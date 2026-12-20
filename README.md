# Viper8KFirmwareTools

> **下载前必看 / Before Downloading**：本仓库遵守零厂商专有分发原则，**Releases 中只放 SHA-256 校验文件，不提供现成 EXE**。请先从[雷蛇官方支持页](https://mysupport.razer.com)下载对应型号的原版升级器，再按下方命令在自己电脑上离线合成解锁包与回滚包。

**Viper8KFirmwareTools 毒蝰 8KHz 固件解放工具箱**  
**Viper8KFirmwareTools — Razer Viper 8KHz Firmware Unlock Toolkit**

> **完整中英使用说明与功能详解（含开/关对比 + 专业术语 + 大白话）**: 请阅读 [USAGE_AND_FEATURES_ZH_EN.md](./USAGE_AND_FEATURES_ZH_EN.md)  
> **Full Bilingual Usage & Feature Guide (ON/OFF + Technical + Plain Language)**: See [USAGE_AND_FEATURES_ZH_EN.md](./USAGE_AND_FEATURES_ZH_EN.md)

## 硬件与固件信息 / Hardware & Firmware Info

- **Model / 型号**: Razer Viper 8KHz（毒蝰 8K 有线版，USB 0x0091）
- **Sensor / 传感器**: PAW3399 (Focus+ 20K, Cortex-M4)
- **Stock Base / 官方基线**: v1.03.01_r1
- **Companion Driver / 配套驱动**: https://github.com/qimosakuyu/RazerConfig
- **License / 协议**: 自定义非商用与实质二次开发协议（可自用、可改 UI/优化底层，严禁商用与原样搬运换皮，详见 [LICENSE](./LICENSE)）

## 核心解锁功能速览 / Key Features at a Glance

- **0B:86 实时 SPI 寄存器通道 / 0B:86 Livehook SPI Bridge**: 官方固件把传感器很多隐藏开关锁死了，不让软件改。刷入魔改固件相当于给鼠标开了一扇安全的后门，让我们自己的轻量纯 C 驱动能直接调底层开关；不想玩了直接双击回滚包，一分钟恢复成 100% 官方原厂。
- **PAW3399 专用安全隔离模式 / PAW3399 DEV_SPI_PAW3399 Mode**: 老一代 Focus+ 20K（PAW3399）和新款 3950 芯片内部菜单不一样。驱动会自动认出它是 PAW3399，只给你开它真正支持且安全的功能，防乱写把鼠标写卡死。
- **硬件移动同步 / Motion Sync (USB/RF Sync)**: 开了以后传感器踩着电脑节奏交作业，跟枪丝滑不抖；关了就是不等节拍直接抢跑，极客测试延迟略低一点点，但在 2K/4K/8K 回报率下这个延迟差几乎感觉不到，追求稳健跟枪建议开。
- **回报率 / Polling Rate (125Hz - 8000Hz)**: 数字越高，鼠标往电脑传坐标越勤快，高刷屏甩枪更丝滑；但越费电、也更吃 CPU。无线日常 2000Hz/4000Hz 最均衡，1000Hz 最省电稳妥，8000Hz 适合高配高刷硬核 FPS。
- **禁用传感器休眠 / Disable Sensor Rest Mode**: 打狙架点不动时，原厂鼠标过一会儿会让传感器打个盹，突然出人拉枪那一下会慢半拍。开了禁用休眠就是让传感器一直瞪大眼睛不睡觉，架枪秒拉最跟手；代价是本机为有线供电，无需担心无线电池续航损耗。

详细开/关效果、专业术语说明、大白话解读及中英刷写/回滚步骤，请直接查看 [USAGE_AND_FEATURES_ZH_EN.md](./USAGE_AND_FEATURES_ZH_EN.md)。

## 技术摘要与验证状态 / Technical Summary & Verification

- 官方基线固件：v1.03.01_r1
- 解锁能力：通过 0B:86 钩子开放 PAW3399 Bank 0x0D Reg 0x48（Motion Sync）读写，配合 RazerConfig 的 DEV_SPI_PAW3399 隔离保护使用。
- 实机验证状态：physical_confirmation = false（已完成离线 Unicorn 10/10 仿真验收与输出 EXE 二次读回校验，待实机验证）。

## 离线复现与校验（3 步本地合成） / 3-Step Offline Build

- **前置环境**：Windows + Python 3.10+。
- **步骤 1（自备官方原版）**：前往[雷蛇官方支持页](https://mysupport.razer.com)搜索并下载 `Viper 8KHz` 官方原版升级器 `v1.03.01_r1`。
- **步骤 2（本地合成解锁包与回滚包）**：
```powershell
python build_viper8k_exe_offline.py --official ".\Viper8KHz_0091_FirmwareUpdater_v1.03.01_r1.exe" --out-dir ".\out"
# （可选）运行离线 Unicorn 仿真测试（需先 pip install unicorn）：
python test_viper8k_dispatch.py
```
- **步骤 3（核对 SHA-256）**：
```powershell
Get-FileHash ".\out\*.exe" -Algorithm SHA256
```

## 产物校验和（SHA-256）

- 解锁包：Viper8K_0091_Unlock_v1.99.00.exe
  SHA-256: c1dc5da2dd6063bc9811fc799d2a81c56e3e8699c251db97fb37cb01d322d3f2
- 回滚包：Viper8K_0091_Rollback_v1.03.01.exe
  SHA-256: b60e6f16974e29c0241550f5a2e8d5175a6be646f49078ca68e2fcdb98b68205

本仓库仅包含开源补丁源码、仿真测试与离线构建脚本，不包含官方原版升级程序二进制。

> **RazerConfig v1.0.7 能力同步（Viper 8KHz (0091) · DEV_SPI_PAW3399）**：已解锁 移动同步 (0D:48 bit 0) + 防休眠 (00:40 bit 7) + PAW3399 原生帧率档 (07:42: 0x2F 高速 vs 0x32 标准)。注意：当前仅挂钩 set_motion_sync 尾部（代码洞余量 10 B），未挂 INIT 尾部；切换配置后如掉设定请在 RazerConfig v1.0.7 刷新重下发。（全部结论基于离线反汇编与仿真，未做真机实测。）

## 刷完怎么用 & 新手避坑 / Quick FAQ After Flashing

1. **怎么确认刷成功了？** 打开配套驱动（[RazerConfig](https://github.com/qimosakuyu/RazerConfig)；毒蝰 V4 Pro 用 [ViperV4ProConfig](https://github.com/qimosakuyu/ViperV4ProConfig)）点击**刷新**，原本灰色的「高级传感器」底层选项亮起并可正常读回，即表示固件钩子已生效。
2. **刷完还能开雷云（Razer Synapse）吗？** 刷机过程与用开源驱动调参时**必须完全退出雷云**，避免雷云后台抢占 HID 接口或把刚写好的寄存器覆盖回原厂值。
3. **风险底线**：离线仿真与字节校验通过**不等于真机实测通过**，请务必同时生成并保留官方回滚包，切勿拿唯一主力鼠标盲刷未经真机验证的实验固件。
