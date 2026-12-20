# Viper8KFirmwareTools 毒蝰 8KHz 固件解放工具箱
> Viper8KFirmwareTools — Razer Viper 8KHz Firmware Unlock Toolkit

## 1. 仓库定位与硬件范围 / Overview & Hardware Scope

- **适用型号 / Supported Models**: Razer Viper 8KHz（毒蝰 8K 有线版，USB 0x0091） / Razer Viper 8KHz (USB 0x0091)
- **光学传感器 / Optical Sensor**: PAW3399 (Focus+ 20K, Cortex-M4)
- **官方基线固件 / Stock Base Firmware**: v1.03.01_r1
- **配套仓库 / Companion Repo**: https://github.com/qimosakuyu/RazerConfig
- **开源协议 / License**: 自定义非商用与实质二次开发协议（可自用/改 UI/优化底层，严禁商用与原样搬运换皮，详见 LICENSE） / Non-Commercial & Substantive Derivative License (see LICENSE)

## 2. 功能详解（开/关对比 + 专业术语 + 大白话 + English）

### 2.1 0B:86 实时 SPI 寄存器通道 / 0B:86 Livehook SPI Bridge

- **开了有什么用（ON）**: 刷入魔改解放固件：在原厂固件的厂商自定义 HID 命令 0B:86 上挂载安全白名单转发钩子，允许开源驱动实时读取和微调光学传感器底层寄存器，同时完整保留原厂无线/有线协议与雷云基础兼容。
- **关了有什么用（OFF）**: 刷回官方回滚包（Stock Rollback）：彻底清除魔改补丁，恢复 100% 雷蛇官方原版二进制固件，版本号递增以绕过降级拦截，随时一键回退。
- **专业术语说明**: 通过离线二进制差分与 Thumb/ARM 机器码注入，在 MCU 的 HID 报告分派路径中拦截 0B:86 私有子命令并路由至片上 SPI 传感器读写接口（带安全白名单与状态码校验）；配套回滚包仅保留原厂原始代码段并微调版本号以便官方刷写器直接覆盖还原。
- **大白话说明**: 官方固件把传感器很多隐藏开关锁死了，不让软件改。刷入魔改固件相当于给鼠标开了一扇安全的后门，让我们自己的轻量纯 C 驱动能直接调底层开关；不想玩了直接双击回滚包，一分钟恢复成 100% 官方原厂。
- **English Guide**: **Unlocked Livehook Firmware:** Injects a whitelisted 0B:86 HID-to-SPI bridge into the stock MCU firmware so lightweight open-source drivers can tune sensor registers directly without breaking stock USB/RF functions. **Stock Rollback:** Restores 100% unmodified official Razer firmware code cleanly.

### 2.2 PAW3399 专用安全隔离模式 / PAW3399 DEV_SPI_PAW3399 Mode

- **开了有什么用（ON）**: 在 RazerConfig 中自动识别 PAW3399 芯片：仅开放该芯片原生支持的 0B:86 SPI 读写与硬件同步开关，自动屏蔽不兼容的 PAW3950 专属寄存器写入。
- **关了有什么用（OFF）**: 若用错不支持该芯片的旧工具强写 PAW3950 寄存器：可能导致传感器异常或死机（必须重插复位）。
- **专业术语说明**: PAW3399（Focus+ 20K）与 PAW3950 的寄存器地址映射不同。RazerConfig 通过 DEV_SPI_PAW3399 能力标志位在传输层与 UI 层双重隔离，确保 PAW3399 设备仅下发经过验证的安全 SPI 指令。
- **大白话说明**: 老一代 Focus+ 20K（PAW3399）和新款 3950 芯片内部菜单不一样。驱动会自动认出它是 PAW3399，只给你开它真正支持且安全的功能，防乱写把鼠标写卡死。
- **English Guide**: **Enabled Automatically in RazerConfig:** Detects PAW3399 (Focus+ 20K) PIDs and enables safe SPI sync/register access while blocking incompatible PAW3950-only writes.

### 2.3 硬件移动同步 / Motion Sync (USB/RF Sync)

- **开了有什么用（ON）**: 开启 Motion Sync：传感器每次采样都对齐 USB/无线轮询节拍，微调和慢速跟枪的轨迹极其平滑均匀，消除采样与回报错位带来的微抖。
- **关了有什么用（OFF）**: 关闭 Motion Sync：传感器按自身自由频率出数，主机来查就直接拿最新值，理论极限延迟可少约半个轮询周期（8000Hz 下仅约 0.06ms，1000Hz 下约 0.5ms）。
- **专业术语说明**: 将光学传感器 SPI 帧采样周期与 USB SOF / 2.4GHz 射频发包时钟锁相，消除采样时钟与轮询时钟不同步导致的拍频抖动（Polling Interval Jitter），代价是引入不超过半个轮询周期的确定性相位等待延迟。
- **大白话说明**: 开了以后传感器踩着电脑节奏交作业，跟枪丝滑不抖；关了就是不等节拍直接抢跑，极客测试延迟略低一点点，但在 2K/4K/8K 回报率下这个延迟差几乎感觉不到，追求稳健跟枪建议开。
- **English Guide**: **ON:** Phase-locks sensor SPI sampling to USB/RF polling intervals, eliminating beat-frequency jitter for ultra-smooth tracking. **OFF:** Runs unsynchronized for ~0.5 poll period lower theoretical latency (0.5ms @ 1kHz, 0.06ms @ 8kHz) with slightly less uniform intervals.

### 2.4 回报率 / Polling Rate (125Hz - 8000Hz)

- **开了有什么用（ON）**: 提高回报率（如 2000Hz / 4000Hz / 8000Hz）：鼠标向电脑汇报坐标的间隔缩短（8000Hz 为 0.125ms 一次），高刷显示器下准星拖影与输入抖动更小。
- **关了有什么用（OFF）**: 降低回报率（如 1000Hz / 500Hz）：USB 中断占用与 CPU 唤醒频率大幅下降，无线鼠标续航显著变长，老游戏或弱 CPU 不易掉帧。
- **专业术语说明**: 控制 USB HID 中断端点或 2.4GHz 接收器的轮询周期（1000Hz=1.0ms，4000Hz=0.25ms，8000Hz=0.125ms）。高轮询率可压缩采样与帧提交之间的相位量化误差，但对主机 USB 控制器中断调度和无线射频发射占空比要求更高。
- **大白话说明**: 数字越高，鼠标往电脑传坐标越勤快，高刷屏甩枪更丝滑；但越费电、也更吃 CPU。无线日常 2000Hz/4000Hz 最均衡，1000Hz 最省电稳妥，8000Hz 适合高配高刷硬核 FPS。
- **English Guide**: **Higher (2000Hz–8000Hz):** Shortens USB report intervals down to 0.125ms for lower input jitter on high-refresh monitors, at the cost of higher CPU interrupt load. **Lower (500Hz–1000Hz):** Maximizes USB idle power and game compatibility with minimal CPU overhead.

### 2.5 禁用传感器休眠 / Disable Sensor Rest Mode

- **开了有什么用（ON）**: 开启禁用休眠：传感器永不进入 Rest1/Rest2/Rest3 低功耗降频态，架枪几秒不动再瞬间拉枪零唤醒延迟。
- **关了有什么用（OFF）**: 关闭禁用休眠（原厂默认）：鼠标静止片刻后自动降频休眠，进入低功耗待机态，轻微移动即可唤醒。
- **专业术语说明**: 置位光学传感器休眠禁止标志位（PAW3399 寄存器 0:0x40 bit7 对应 Run/Rest 休眠控制位），阻止内部状态机从 Run 态切入低帧率 Rest 态，彻底消除静止架点后的首帧唤醒延迟。
- **大白话说明**: 打狙架点不动时，原厂鼠标过一会儿会让传感器打个盹，突然出人拉枪那一下会慢半拍。开了禁用休眠就是让传感器一直瞪大眼睛不睡觉，架枪秒拉最跟手；代价是本机为有线供电，无需担心无线电池续航损耗。
- **English Guide**: **ON:** Forces the sensor to stay in active Run mode (PAW3399 reg 0:0x40 bit7), eliminating wake-up lag after holding an angle stationary. **OFF (Stock):** Allows automatic Rest1/2/3 sleep states when stationary.

### 2.6 直线修正 / Angle Snapping

- **开了有什么用（ON）**: 开启直线修正：传感器内部算法会把接近水平或垂直的轻微手抖拉直，画直线、拉横向爆头线更稳。
- **关了有什么用（OFF）**: 关闭直线修正（FPS 推荐）：100% 输出真实手部微调轨迹，斜向微调和精细跟枪完全不被算法干预。
- **专业术语说明**: 使能光学传感器内部直线预测滤波器（光学传感器直线预测控制寄存器），对低幅值正交轴分量施加抑制阈值以拟合水平/垂直直线。
- **大白话说明**: 开了以后系统会帮你把歪一点的横线/竖线强行掰直，适合绘图或只拉纯水平线；但打 FPS 精细跟枪和斜着拉枪时会感觉被吸附发黏，竞技玩家默认关掉。
- **English Guide**: **ON:** Enables on-sensor straight-line prediction to smooth out minor vertical/horizontal wobble. **OFF (Recommended for FPS):** Raw unmodified 1:1 tracking with zero line magnetism.

## 3. 使用说明与安全回滚 / Usage & Safe Rollback Guide

### 中文刷写与回滚步骤
1. 本仓库遵循零专有文件分发原则，**不在 Releases 分发预打包 EXE**。请先自备对应型号的雷蛇官方原版升级器，在本机运行 `build_viper8k_exe_offline.py` 合成解锁包与官方回滚包，并核对 `release-checksums.json` / `SHA256SUMS_PACKAGES.txt` 中的 SHA-256。
2. 刷写前请关闭雷云（Razer Synapse）和所有鼠标控制软件，确保有线鼠标直连主板 USB 口（不要经过不稳定拓展坞）。
3. 按刷写器提示完成鼠标固件更新；刷写过程中切勿拔线或断电。
4. 刷完后配合配套轻量驱动（https://github.com/qimosakuyu/RazerConfig）即可调节所有解锁的底层寄存器功能。
5. **一键回滚官方原厂**：任何时候想恢复原厂固件，直接运行配套的 `Rollback` / `StockRollback` 官方回滚包即可 100% 还原官方代码段。

### English Flashing & Rollback Guide
1. Following our zero-vendor-binary policy, **no pre-built EXE is distributed in Releases**. Obtain the official Razer stock updater independently, run `build_viper8k_exe_offline.py` locally to build the unlock and rollback updaters, and verify SHA-256 checksums against `release-checksums.json` / `SHA256SUMS_PACKAGES.txt`.
2. Close Razer Synapse and any mouse utilities before flashing. Connect the wired mouse directly to a motherboard USB port.
3. Follow the on-screen updater prompts for the mouse. Never unplug during flashing.
4. Pair with the companion lightweight driver (https://github.com/qimosakuyu/RazerConfig) to configure unlocked sensor features.
5. **Stock Rollback**: Run the companion `Rollback` / `StockRollback` updater at any time to restore 100% unmodified official firmware.

> **验证说明 / Verification Notice**: 所有构建、反汇编/模拟测试及校验均在离线环境完成；未标注实机验证的版本默认 `physical_confirmation: false`，刷机前请务必保留对应官方回滚包。 / All builds, emulation tests, and checksum audits are performed offline; unless explicitly stated otherwise, `physical_confirmation: false`—always keep the stock rollback package on hand.

> **RazerConfig v1.0.7 能力同步（Viper 8KHz (0091) · DEV_SPI_PAW3399）**：已解锁 移动同步 (0D:48 bit 0) + 防休眠 (00:40 bit 7) + PAW3399 原生帧率档 (07:42: 0x2F 高速 vs 0x32 标准)。注意：当前仅挂钩 set_motion_sync 尾部（代码洞余量 10 B），未挂 INIT 尾部；切换配置后如掉设定请在 RazerConfig v1.0.7 刷新重下发。（全部结论基于离线反汇编与仿真，未做真机实测。）
