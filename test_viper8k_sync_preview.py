"""Offline Unicorn verification suite for Viper 8K (0091) EP1_IN phase-lock + 1K late-read patch.
Strictly offline — never touches physical hardware or runs vendor flasher EXEs.
"""
from __future__ import annotations

import os
import struct
import sys
from pathlib import Path

from unicorn import UC_ARCH_ARM, UC_MODE_MCLASS, UC_MODE_THUMB, Uc
from unicorn.arm_const import (
    UC_ARM_REG_LR,
    UC_ARM_REG_PC,
    UC_ARM_REG_R0,
    UC_ARM_REG_R1,
    UC_ARM_REG_R2,
    UC_ARM_REG_R4,
    UC_ARM_REG_SP,
)

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import build_viper8k_sync_preview as builder
from sfx_utils import resolve_stock_exe

DEFAULT_STOCK = Path(os.environ.get("RAZER_OFFICIAL_DIR", ".")) / "Viper8K_0091_FirmwareUpdater_v1.03.01_r1.exe"
RET_SENTINEL = 0x2001FF00


class V8KSyncEmu:
    def __init__(self, fw_bytes: bytes):
        self.mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        # Code/image in SRAM0..1 (0x20000000..0x20020000)
        self.mu.mem_map(0x20000000, 0x20000)
        self.mu.mem_write(0x20000000, fw_bytes)
        # SRAMX (0x04000000..0x04008000)
        self.mu.mem_map(0x04000000, 0x8000)
        # Peripherals: CTIMER1 (0x40009000), GPIO byte pin (0x4008C000)
        self.mu.mem_map(0x40009000, 0x1000)
        self.mu.mem_map(0x4008C000, 0x1000)
        # Stub out USB1_EP_TOKEN_FN_VA to immediately return (bx lr) + record call args
        self.mu.mem_write(builder.USB1_EP_TOKEN_FN_VA, struct.pack("<H", 0x4770))  # bx lr
        self.pio_log: list[tuple[int, int]] = []

    def run_ep_hook(self, ep_idx: int, usb_speed: int, divider: int, init_cnt: int) -> tuple[int, int, int, int]:
        self.mu.mem_write(builder.STATE_STRUCT_VA + 9, bytes([usb_speed]))
        self.mu.mem_write(builder.STATE_STRUCT_VA + 0x1B, bytes([init_cnt]))
        self.mu.mem_write(builder.POLL_DIVIDER_VA, bytes([divider]))
        self.mu.reg_write(UC_ARM_REG_SP, 0x04007F00)
        self.mu.reg_write(UC_ARM_REG_LR, RET_SENTINEL | 1)
        self.mu.reg_write(UC_ARM_REG_R0, 0x04001234)
        self.mu.reg_write(UC_ARM_REG_R1, ep_idx)
        self.mu.reg_write(UC_ARM_REG_R2, 0)
        self.mu.emu_start(builder.CAVE_VA | 1, RET_SENTINEL)
        new_cnt = self.mu.mem_read(builder.STATE_STRUCT_VA + 0x1B, 1)[0]
        r0 = self.mu.reg_read(UC_ARM_REG_R0)
        r1 = self.mu.reg_read(UC_ARM_REG_R1)
        r2 = self.mu.reg_read(UC_ARM_REG_R2)
        return new_cnt, r0, r1, r2

    def step_fs_1k_subtick(self, subtick: int) -> tuple[int, int, int]:
        self.mu.mem_write(0x04003959, bytes([subtick]))
        self.mu.reg_write(UC_ARM_REG_SP, 0x04007F00)
        self.mu.reg_write(UC_ARM_REG_LR, RET_SENTINEL | 1)
        self.mu.emu_start(0x20008978 | 1, RET_SENTINEL)
        flags = self.mu.mem_read(builder.STATE_STRUCT_VA + 0x1E, 1)[0]
        pio = self.mu.mem_read(0x4008C00F, 1)[0]
        next_tick = self.mu.mem_read(0x04003959, 1)[0]
        return flags, pio, next_tick


def run_all_tests() -> None:
    stock_exe = Path(os.environ.get("VIPER8K_STOCK", str(DEFAULT_STOCK)))
    if not stock_exe.is_file():
        stock_exe = resolve_stock_exe("VIPER8K_STOCK", builder.base_builder.OFFICIAL_FILENAME, None)

    fw, info = builder.build_sync_patched_image(stock_exe)
    emu = V8KSyncEmu(fw)

    # Test 1: HS 1K (div=8), out-of-phase cnt=5 -> EP1_IN (ep_idx=3) snaps cnt to 1 & preserves r0..r2
    cnt, r0, r1, r2 = emu.run_ep_hook(ep_idx=3, usb_speed=2, divider=8, init_cnt=5)
    assert cnt == 1 and r0 == 0x04001234 and r1 == 3 and r2 == 0, f"T1 failed: {(cnt, hex(r0), r1, r2)}"
    print("[PASS] T1: HS 1K (div=8) EP1_IN snaps out-of-phase cnt 5 -> 1 (preserves r0..r2)")

    # Test 2: HS 4K (div=2) and 2K (div=4) also snap to 1 on EP1_IN
    for div in (2, 4, 16, 64):
        cnt, _, _, _ = emu.run_ep_hook(ep_idx=3, usb_speed=2, divider=div, init_cnt=div - 1)
        assert cnt == 1, f"T2 failed for div={div}: cnt={cnt}"
    print("[PASS] T2: HS 4K/2K/500/125Hz EP1_IN phase-locks cnt -> 1")

    # Test 3: HS 8K (div=1) is UNTOUCHED
    cnt, _, _, _ = emu.run_ep_hook(ep_idx=3, usb_speed=2, divider=1, init_cnt=0)
    assert cnt == 0, f"T3 failed: 8K modified cnt -> {cnt}"
    print("[PASS] T3: HS 8K (div=1) untouched")

    # Test 4: Non-EP1_IN (EP1_OUT=2, EP2_IN=5) and Full-Speed (speed=0) are UNTOUCHED
    for ep, spd in ((2, 2), (4, 2), (5, 2), (3, 0)):
        cnt, _, _, _ = emu.run_ep_hook(ep_idx=ep, usb_speed=spd, divider=8, init_cnt=5)
        assert cnt == 5, f"T4 failed for ep={ep}, spd={spd}: cnt={cnt}"
    print("[PASS] T4: Non-EP1_IN and Full-Speed mode untouched by EP1_IN hook")

    # Test 5: Full-Speed 1 kHz 19-subtick cycle trace verifies background @ 200..500 us & SYNC/Burst @ 750/800 us
    emu.mu.mem_write(builder.STATE_STRUCT_VA, bytes([0x20]))       # motion sync config
    emu.mu.mem_write(builder.STATE_STRUCT_VA + 0x1E, bytes([0x02]))
    emu.mu.mem_write(0x4008C00F, bytes([0x01]))
    events = {}
    for t in range(19):
        flags, pio, nxt = emu.step_fs_1k_subtick(t)
        events[t] = (flags, pio, nxt)
    assert events[3][0] == 0x02 and events[3][1] == 1, f"subtick 3 should be NOP: {events[3]}"
    assert (events[4][0] & 0x10) == 0x10, f"subtick 4 (200us) should set bg bit4: {events[4]}"
    assert (events[10][0] & 0x10) == 0x00, f"subtick 10 (500us) should clear bg bit4: {events[10]}"
    assert events[15][1] == 0 and (events[15][0] & 0x02) == 0, f"subtick 15 (750us) should pulse SYNC: {events[15]}"
    assert (events[16][0] & 0x01) == 0x01, f"subtick 16 (800us) should trigger SPI/HID bit0: {events[16]}"
    assert (events[18][0] & 0x01) == 0 and events[18][1] == 1 and events[18][2] == 0, f"subtick 18 wrap failed: {events[18]}"
    print("[PASS] T5: FS 1 kHz 19-subtick trace: bg 200..500 us, SYNC 750 us, SPI+HID 800 us, wrap @19 OK")

    # Test 6: End-to-end phase-lock cycle simulation (HS 1K div=8 -> burst lands on microframe 7 = 62.5 us before IN)
    cnt = 5  # random plug-in phase
    cnt, _, _, _ = emu.run_ep_hook(ep_idx=3, usb_speed=2, divider=8, init_cnt=cnt)  # T=0 EP1_IN
    burst_mf = None
    for mf in range(1, 9):
        cnt += 1  # SOF increments [0x0400082D+0x1B]
        if cnt >= 8:
            burst_mf = mf
            cnt = 0
            break
    assert burst_mf == 7, f"T6 failed: expected burst at microframe 7, got {burst_mf}"
    print("[PASS] T6: HS 1K div=8 phase-lock places burst at microframe 7 (937.5 us, 62.5 us before T=8 IN)")
    print("ALL 6 VIPER 8K SYNC + LATE-READ TESTS PASSED!")


if __name__ == "__main__":
    run_all_tests()
