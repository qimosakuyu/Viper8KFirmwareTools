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

## 3. 使用说明与安全回滚 / Usage & Safe Rollback Guide

### 中文刷写与回滚步骤
1. 本仓库遵循零专有文件分发原则，**不在 Releases 分发预打包 EXE**。请先自备对应型号的雷蛇官方原版升级器，在本机运行 `build_viper8k_exe_offline.py` 合成解锁包与官方回滚包，并核对 `release-checksums.json` / `SHA256SUMS_PACKAGES.txt` 中的 SHA-256。
2. **关闭所有鼠标软件并直连主板**：刷写前请先完全退出 **Razer Synapse（雷云）**、**RazerConfig** 以及其他所有鼠标控制软件，避免占用 USB HID 通道；将鼠标直连电脑主板后置 USB 口（不要经过不稳定拓展坞）。
3. **完成鼠标本体更新**：本型号为有线单设备（无无线接收器），点击更新等待进度条走完 **1% → 100%**，刷写过程中切勿拔线或断电。
4. **刷完直接关闭即可**：进度条走完 **1% → 100%** 并自动重启后，**无论界面显示「更新完成」还是重新退回「需要更新。」，都直接关闭更新器即可继续使用**（本型号为最小化改动未修改固件本体内上报的版本号，因此刷完重启后更新器退回「需要更新。」、**RazerConfig** 仍显示原厂版本号均属正常现象）。
5. **验证与使用**：打开配套轻量驱动 **RazerConfig**（https://github.com/qimosakuyu/RazerConfig），修改任意高级传感器项并点击「应用」，看到底部提示「已回读确认」即代表解锁固件已生效（切勿仅凭固件版本号判断是否刷成功）。
6. **一键回滚官方原厂**：任何时候想恢复原厂固件，关闭所有鼠标软件后运行配套的 `Rollback` / `StockRollback` 官方回滚包，同样只刷鼠标端，进度走到 100% 重启后关闭更新器即可刷回离线校验一致的官方代码段（实机是否允许降级及恢复需自行验证）。

### English Flashing & Rollback Guide
1. Following our zero-vendor-binary policy, **no pre-built EXE is distributed in Releases**. Obtain the official Razer stock updater independently, run `build_viper8k_exe_offline.py` locally to build the unlock and rollback updaters, and verify SHA-256 checksums against `release-checksums.json` / `SHA256SUMS_PACKAGES.txt`.
2. **Close all mouse software & connect directly**: Fully exit **Razer Synapse**, **RazerConfig**, and any other mouse utilities before flashing; plug the mouse directly into a motherboard rear USB port (avoid unstable USB hubs).
3. **Update the mouse**: This is a wired single-device mouse (no wireless dongle). Click Update and wait for **1% → 100%** to finish; never unplug during flashing.
4. **Close the updater once 100% finishes**: After progress runs **1% → 100%** and the mouse reboots, **close the updater regardless of whether it says "Update Complete" or loops back to "Update Required"** (For minimal-risk patching, this model intentionally leaves internal firmware version bytes untouched, so looping back to "Update Required" and showing the stock version in **RazerConfig** after reboot is normal.)
5. **Verify & configure**: Open **RazerConfig** (https://github.com/qimosakuyu/RazerConfig), apply an advanced sensor setting, and confirm readback verification succeeds (do not rely on the displayed firmware version alone).
6. **Stock Rollback**: To write offline-verified stock firmware sections (real-hardware downgrade/rollback unverified) at any time, close all mouse software, run the companion `Rollback` / `StockRollback` updater for the mouse only, and close the updater once 100% completes and the mouse reboots.

> **验证说明 / Verification Notice**: 所有构建、反汇编/模拟测试及校验均在离线环境完成；未标注实机验证的版本默认 `physical_confirmation: false`，刷机前请务必保留对应官方回滚包。 / All builds, emulation tests, and checksum audits are performed offline; unless explicitly stated otherwise, `physical_confirmation: false`—always keep the stock rollback package on hand.

> **RazerConfig v1.0.7 能力同步（Viper 8KHz (0091) · DEV_SPI_PAW3399）**：已解锁 移动同步 (0D:48 bit 0) + 防休眠 (00:40 bit 7) + PAW3399 原生帧率档 (07:42: 0x2F 高速 vs 0x32 标准)。注意：当前仅挂钩 set_motion_sync 尾部（代码洞余量 2 B），未挂 INIT 尾部；切换配置后如掉设定请在 RazerConfig v1.0.7 刷新重下发。（全部结论基于离线反汇编与仿真，未做真机实测。）
