# Viper 8K (0091) 固件解放工具

- 传感器平台：PAW3399 (Focus+ 20K, Cortex-M4)
- 官方基线固件：v1.03.01_r1
- 解锁能力：通过 0B:86 钩子开放 PAW3399 Bank 0x0D Reg 0x48（Motion Sync）读写，配合 RazerConfig 的 DEV_SPI_PAW3399 隔离保护使用。
- 实机验证状态：physical_confirmation = false（已完成离线 Unicorn 10/10 仿真验收与输出 EXE 二次读回校验，待实机验证）。

## 离线复现与校验

1. 离线 Unicorn 仿真测试：
   python test_viper8k_dispatch.py
2. 从官方原版升级包离线生成解锁包与回滚包：
   python build_viper8k_exe_offline.py

## 产物校验和（SHA-256）

- 解锁包：Viper8K_0091_Unlock_v1.99.00.exe
  SHA-256: c1dc5da2dd6063bc9811fc799d2a81c56e3e8699c251db97fb37cb01d322d3f2
- 回滚包：Viper8K_0091_Rollback_v1.03.01.exe
  SHA-256: b60e6f16974e29c0241550f5a2e8d5175a6be646f49078ca68e2fcdb98b68205

本仓库仅包含开源补丁源码、仿真测试与离线构建脚本，不包含官方原版升级程序二进制。

> **RazerConfig v1.0.7 能力同步（Viper 8KHz (0091) · DEV_SPI_PAW3399）**：已解锁 移动同步 (0D:48 bit 0) + 防休眠 (00:40 bit 7) + PAW3399 原生帧率档 (07:42: 0x2F 高速 vs 0x32 标准)。注意：当前仅挂钩 set_motion_sync 尾部（代码洞余量 10 B），未挂 INIT 尾部；切换配置后如掉设定请在 RazerConfig v1.0.7 刷新重下发。（全部结论基于离线反汇编与仿真，未做真机实测。）
