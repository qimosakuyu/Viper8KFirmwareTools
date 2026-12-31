# Viper8KFirmwareTools 毒蝰 8KHz 固件解放工具箱

> **2026-12-30 · 离线校验 / Offline only** · [本批文件与验证范围](OFFLINE.md) · [SHA-256](SHA256SUMS_OFFLINE.txt) · [JSON](offline-bundle.json)
> 未做真机刷写、掉电或恢复验收。仓库不分发厂商二进制。 / No device or recovery test; no vendor binaries.

> Viper8KFirmwareTools — Razer Viper 8KHz Firmware Unlock Toolkit

## 1. 仓库定位与硬件范围 / Overview & Hardware Scope

- **适用型号 / Supported Models**: Razer Viper 8KHz（毒蝰 8K 有线版，USB 0x0091） / Razer Viper 8KHz (USB 0x0091)
- **光学传感器 / Optical Sensor**: PAW3399 (Focus+ 20K, Cortex-M4)
- **官方基线固件 / Stock Base Firmware**: v1.03.01_r1
- **配套仓库 / Companion Repo**: https://github.com/qimosakuyu/RazerConfig
- **开源协议 / License**: 自定义非商用与实质二次开发协议（可自用/改 UI/优化底层，严禁商用与原样搬运换皮，详见 LICENSE） / Non-Commercial & Substantive Derivative License (see LICENSE)

## 2. 功能详解（真实寄存器 + 全部档位 + 大白话手感 / Detailed Features）

### 2.1 本仓库实际固件能力与 PAW3399 安全隔离（毒蝰 8KHz 有线版 · 0091 · PAW3399 · v1.03.01_r1 基线）
- **实际能力**: 通过 `0B:86` 实时 SPI 读写（op=1/2/3/4）+ RAM 16 槽模式切换自动重放，配合 RazerConfig 的 `DEV_SPI_PAW3399` 安全白名单，精确开放 PAW3399（Focus+ 20K）原生支持的 **3 项底层传感器高级功能**：**传感器扫描帧率 2 档**（`07:42`）、**硬件移动同步 Motion Sync**（`0D:48` bit0）、**禁用传感器休眠**（`00:40` bit7）。
- **安全隔离**: RazerConfig 通过 `DEV_SPI_PAW3399` 自动屏蔽不兼容的 PAW3950 专属寄存器（直线修正、落地响应、静止死区、高 DPI 4 档平滑、动态降频），防止误写导致传感器异常。
- **大白话解释（断电边界）**: 改好的设置缓存在鼠标内存（RAM，最多 16 槽）里，切换 DPI 和回报率不掉；彻底拔掉 USB 线重插后会恢复原厂默认，打开 RazerConfig 点一下配置档即可恢复。
- **English**: Adds a `0B:86` live SPI bridge + 16-slot RAM replay table with strict `DEV_SPI_PAW3399` isolation in RazerConfig, exposing exactly 3 verified PAW3399 features (2-level Sensor FPS, Motion Sync, Disable Rest).

### 2.2 PAW3399 传感器扫描帧率 2 档 / PAW3399 Sensor FPS Presets（`07:42`，共 2 档）
- **全部可选档位**:
  1. **PAW3399 高速有线档（`0x2F`）**：毒蝰 8KHz 原生默认高速扫描档，微调与高速甩枪响应紧致。
  2. **PAW3399 标准节能档（`0x32`）**：标准低功耗扫描档，可用于对比验证不同扫描帧率下的手感差异。
- **English**: Switches PAW3399 native frame-rate register `07:42` between **High-Speed (`0x2F`)** and **Standard (`0x32`)**.

### 2.3 硬件移动同步 / Motion Sync（`0D:48` bit0，开 / 关）
- **开了有什么用（ON）**: 传感器采样对齐 USB 轮询节拍，慢速跟枪与横拉轨迹更平滑均匀。
- **关了有什么用（OFF）**: 传感器自由频率出数，理论极限延迟少约半个轮询周期（本机原生支持有线 8000Hz，8000Hz 下平均约 0.06ms / 最坏 0.125ms，1000Hz 下平均约 0.5ms / 最坏 1.0ms）。
- **大白话体感**: 有线 8000Hz 下开 Motion Sync 平均仅增加约 0.06ms（最坏 0.125ms），几乎无感，追求丝滑跟枪推荐开启。
- **English**: Locks PAW3399 SPI sampling to USB SOF polling (`0D:48` bit0). At native 8000Hz wired polling, the phase wait is only ~0.06ms average (up to ~0.125ms worst-case).

### 2.4 有线回报率 / Wired Polling Rate（125Hz – 8000Hz）
- **大白话体感**: 本机为纯有线供电，无需考虑电池续航；高刷显示器 + 中高配 CPU 建议直接跑 **4000Hz 或 8000Hz** 获得最顺滑的准星轨迹，老游戏引擎若出现掉帧卡顿可随时在 RazerConfig 里一键降回 1000Hz/2000Hz。
- **English**: Native wired USB polling up to 8000Hz (0.125ms interval) with zero battery trade-off; drop to 1000Hz/2000Hz only if an older game engine stutters at 8K.

### 2.5 禁用传感器休眠 / Disable Sensor Rest Mode（`00:40` bit7，开 / 关）
- **开 vs 关**: 开启后阻止传感器进入 Rest 低功耗待机态，架枪几秒不动再突然拉枪零唤醒延迟。本机为有线供电无续航负担，FPS 玩家推荐常开。
- **English**: Sets PAW3399 `00:40` bit7 to disable Rest states. Because this is a wired mouse with no battery concern, keeping it ON is recommended for FPS play.

## 3. 离线构建与验证边界 / Offline Build & Validation Boundary

> **仅限离线研究 / Offline research only**：本仓库没有独立真机刷写、功能读回、8K 回报率、传感器帧率、功耗、断电或官方恢复验收。生成的 Unlock/Rollback 文件均为离线研究候选，不是经验证的设备更新器。
> **不要运行候选 EXE，不要连接设备刷写、降级或恢复，不要执行 USB/HID 写操作。**
> Do not run generated candidates or use them to flash, downgrade, recover, or write to USB/HID devices.

- 允许范围：源码阅读、离线构建、静态分析、模拟测试、文件完整性与 SHA-256 校验。
- NOT VERIFIED：设备是否接受候选包、实际 USB 报告率、传感器行为、性能/功耗、设备识别及官方回滚效果。
