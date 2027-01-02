"""Offline builder for Viper 8K (0091, v1.03.01_r1, NXP LPC5528 + PAW3399):
  Stacks on top of the stock 0B:86 unlock image and adds:
    1) High-Speed USB 2.0 EP1_IN microframe phase-lock (aligns [0x0400082D+0x1B] = 1
       on EP1_IN completion when HS mode==2 and polling divider > 1: 4K/2K/1K/500/125Hz,
       eliminating 0..875 us random plug-in phase-slip; 8K divider==1 untouched).
    2) Full-Speed USB 1.1 1 kHz TBB late-read reorder at 0x2000898E..0x2000899D
       (moves background bit4 to 200..500 us and shifts PIO0_15 SYNC + SPI/HID burst
       from 150/200 us to 750/800 us, cutting ~600 us of buffer-wait latency).

Strictly offline. Never runs any updater EXE, never touches physical hardware,
never overwrites official input. physical_flash_verified = False.
"""
from __future__ import annotations

import argparse
import hashlib
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import build_viper8k_exe_offline as base_builder
import test_viper8k_dispatch as dispatch
from sfx_utils import resolve_out_dir, resolve_stock_exe

BASE = dispatch.BASE  # 0x20000000
SIZE = dispatch.SIZE  # 0x11C00

# Unused vector-tail zero cave (IRQ60..111 padding, verified all-zero & unreferenced)
CAVE_VA = 0x20000130
CAVE_END = 0x20000200

# Verified stock addresses in Viper8K v1.03.01_r1
USB1_EP_LOOP_BL_VA = 0x20005576       # bl #0x20005174 (USB_DeviceLpc3511IpInterruptToken)
USB1_EP_TOKEN_FN_VA = 0x20005174
FS_1K_TBB_VA = 0x2000898E             # 16-byte TBB table for subticks 3..18 (50 us/tick)

STATE_STRUCT_VA = 0x0400082D          # +0x09=usb_speed (2=HS, 0=FS), +0x1B=sof_div_cnt, +0x1E=flags
POLL_DIVIDER_VA = 0x04000658          # 8K=1, 4K=2, 2K=4, 1K=8, 500=16, 125=64

STOCK_FS_1K_TBB = bytes([
    0x08,  # subtick  3 (150 us): PIO0_15 SYNC start
    0x1B,  # subtick  4 (200 us): set bit0 (SPI burst + HID load)
    0x3F, 0x3F, 0x3F, 0x3F, 0x3F, 0x3F,  # subticks 5..10: NOP
    0x23,  # subtick 11 (550 us): clr bit0 + PIO0_15=1
    0x2F,  # subtick 12 (600 us): set bit4 (background)
    0x3F, 0x3F, 0x3F, 0x3F, 0x3F,        # subticks 13..17: NOP
    0x37,  # subtick 18 (900 us): clr bit4
])

PATCHED_FS_1K_TBB = bytes([
    0x3F,  # subtick  3 (150 us): NOP
    0x2F,  # subtick  4 (200 us): set bit4 (background early)
    0x3F, 0x3F, 0x3F, 0x3F, 0x3F,        # subticks 5..9: NOP
    0x37,  # subtick 10 (500 us): clr bit4 (background finish)
    0x3F, 0x3F, 0x3F, 0x3F,              # subticks 11..14: NOP
    0x08,  # subtick 15 (750 us): PIO0_15 SYNC start
    0x1B,  # subtick 16 (800 us): set bit0 (SPI burst + HID load, -600 us latency)
    0x3F,  # subtick 17 (850 us): NOP
    0x23,  # subtick 18 (900 us): clr bit0 + PIO0_15=1
])


def encode_thumb_b24(src_va: int, dst_va: int, is_bl: bool) -> bytes:
    diff = dst_va - (src_va + 4)
    assert (diff & 1) == 0 and -(1 << 24) <= diff < (1 << 24), f"branch out of range: {diff}"
    s = (diff >> 24) & 1
    i1 = (diff >> 23) & 1
    i2 = (diff >> 22) & 1
    j1 = (~i1 ^ s) & 1
    j2 = (~i2 ^ s) & 1
    imm10 = (diff >> 12) & 0x3FF
    imm11 = (diff >> 1) & 0x7FF
    hw1 = 0xF000 | (s << 10) | imm10
    hw2 = (0xD000 if is_bl else 0x9000) | (j1 << 13) | (j2 << 11) | imm11
    return struct.pack("<HH", hw1, hw2)


def encode_movw(rd: int, imm16: int) -> bytes:
    imm4 = (imm16 >> 12) & 0xF
    i = (imm16 >> 11) & 1
    imm3 = (imm16 >> 8) & 0x7
    imm8 = imm16 & 0xFF
    hw1 = 0xF240 | (i << 10) | imm4
    hw2 = (imm3 << 12) | (rd << 8) | imm8
    return struct.pack("<HH", hw1, hw2)


def encode_movt(rd: int, imm16: int) -> bytes:
    imm4 = (imm16 >> 12) & 0xF
    i = (imm16 >> 11) & 1
    imm3 = (imm16 >> 8) & 0x7
    imm8 = imm16 & 0xFF
    hw1 = 0xF2C0 | (i << 10) | imm4
    hw2 = (imm3 << 12) | (rd << 8) | imm8
    return struct.pack("<HH", hw1, hw2)


def assemble_ep1_in_phaselock(base_va: int) -> bytes:
    """Thumb-2 ep1_in_phaselock(r0=usb_state, r1=ep_idx, r2=is_setup):
    Preserves r0, r1, r2, lr (uses only scratch r3, r12) and tail-branches to USB1_EP_TOKEN_FN_VA.
      if (r1 == 3) {
          if (*(uint8_t*)(STATE_STRUCT_VA + 9) == 2 && *(uint8_t*)POLL_DIVIDER_VA > 1) {
              *(uint8_t*)(STATE_STRUCT_VA + 0x1B) = 1;
          }
      }
      goto USB1_EP_TOKEN_FN_VA;
    """
    code = bytearray()
    # cmp r1, #3 ; bne.n tail
    code += struct.pack("<H", 0x2903)             # +0: cmp r1, #3
    bne1_off = len(code)
    code += struct.pack("<H", 0xD100)             # +2: bne.n tail (patched below)
    # r3 = STATE_STRUCT_VA
    code += encode_movw(3, STATE_STRUCT_VA & 0xFFFF)
    code += encode_movt(3, (STATE_STRUCT_VA >> 16) & 0xFFFF)
    # ldrb r12, [r3, #9] ; cmp r12, #2 ; bne.n tail
    code += struct.pack("<HH", 0xF893, 0xC009)    # ldrb.w r12, [r3, #9]
    code += struct.pack("<HH", 0xF1BC, 0x0F02)    # cmp.w r12, #2
    bne2_off = len(code)
    code += struct.pack("<H", 0xD100)             # bne.n tail
    # r12 = POLL_DIVIDER_VA
    code += encode_movw(12, POLL_DIVIDER_VA & 0xFFFF)
    code += encode_movt(12, (POLL_DIVIDER_VA >> 16) & 0xFFFF)
    # ldrb r12, [r12, #0] ; cmp r12, #1 ; bls.n tail
    code += struct.pack("<HH", 0xF89C, 0xC000)    # ldrb.w r12, [r12, #0]
    code += struct.pack("<HH", 0xF1BC, 0x0F01)    # cmp.w r12, #1
    bls_off = len(code)
    code += struct.pack("<H", 0xD900)             # bls.n tail
    # mov.w r12, #1 ; strb.w r12, [r3, #0x1B]
    code += struct.pack("<HH", 0xF04F, 0x0C01)    # mov.w r12, #1
    code += struct.pack("<HH", 0xF883, 0xC01B)    # strb.w r12, [r3, #0x1B]

    tail_off = len(code)
    # Patch short conditional branches (target = pc + 4 + imm8*2)
    for b_off, base_op in ((bne1_off, 0xD100), (bne2_off, 0xD100), (bls_off, 0xD900)):
        rel = (tail_off - (b_off + 4)) // 2
        assert 0 <= rel <= 127, f"short branch out of range: {rel}"
        struct.pack_into("<H", code, b_off, base_op | (rel & 0xFF))

    # b.w USB1_EP_TOKEN_FN_VA
    code += encode_thumb_b24(base_va + tail_off, USB1_EP_TOKEN_FN_VA, is_bl=False)
    assert base_va + len(code) <= CAVE_END
    return bytes(code)


def build_sync_patched_image(official_exe: Path) -> tuple[bytes, dict]:
    dispatch.OFFICIAL_EXE = official_exe
    fw = bytearray(dispatch.build_patched_image(dispatch.load_stock_image()))
    assert len(fw) == SIZE

    # Verify target cave is all-zero
    cave_off = CAVE_VA - BASE
    cave_end_off = CAVE_END - BASE
    assert all(b == 0 for b in fw[cave_off:cave_end_off]), "Vector-tail cave not zero!"

    # Verify stock BL at USB1_EP_LOOP_BL_VA
    bl_off = USB1_EP_LOOP_BL_VA - BASE
    expected_stock_bl = encode_thumb_b24(USB1_EP_LOOP_BL_VA, USB1_EP_TOKEN_FN_VA, is_bl=True)
    assert bytes(fw[bl_off : bl_off + 4]) == expected_stock_bl, "Stock EP loop BL mismatch!"

    # Verify stock FS 1 kHz TBB table
    tbb_off = FS_1K_TBB_VA - BASE
    assert bytes(fw[tbb_off : tbb_off + 16]) == STOCK_FS_1K_TBB, "Stock FS 1 kHz TBB mismatch!"

    # Apply Patch 1: EP1_IN microframe phase-lock
    hook_bytes = assemble_ep1_in_phaselock(CAVE_VA)
    fw[cave_off : cave_off + len(hook_bytes)] = hook_bytes
    fw[bl_off : bl_off + 4] = encode_thumb_b24(USB1_EP_LOOP_BL_VA, CAVE_VA, is_bl=True)

    # Apply Patch 2: Full-Speed 1 kHz late-read TBB reorder
    fw[tbb_off : tbb_off + 16] = PATCHED_FS_1K_TBB

    info = {
        "cave_va": f"0x{CAVE_VA:08X}",
        "hook_bytes": len(hook_bytes),
        "tbb_va": f"0x{FS_1K_TBB_VA:08X}",
        "tbb_bytes": len(PATCHED_FS_1K_TBB),
        "fw_size": len(fw),
        "physical_flash_verified": False,
    }
    return bytes(fw), info


def main() -> None:
    ap = argparse.ArgumentParser(description="Build Viper 8K (0091) EP1_IN phase-lock + 1K late-read preview EXE")
    ap.add_argument("--official", type=Path, default=None, help="Path to Viper8K_0091_FirmwareUpdater_v1.03.01_r1.exe")
    ap.add_argument("--out-dir", type=Path, default=None, help="Output directory (default: repo root)")
    args = ap.parse_args()

    official_exe = resolve_stock_exe("VIPER8K_STOCK", base_builder.OFFICIAL_FILENAME, args.official)
    out_dir = resolve_out_dir(args.out_dir, HERE)
    out_exe = out_dir / "Viper8K_0091_v1.99.00_sync_lateread_preview.exe"

    fw_patched, info = build_sync_patched_image(official_exe)
    meta = base_builder.build_sfx(official_exe, out_exe, fw_patched, base_builder.UPGRADE_GATE_VER)
    sha = hashlib.sha256(out_exe.read_bytes()).hexdigest()
    print(f"BUILD OK: {out_exe}")
    print(f"  Size   : {out_exe.stat().st_size:,} B")
    print(f"  SHA256 : {sha}")
    print(f"  Cave   : {info['cave_va']} ({info['hook_bytes']} B used / {CAVE_END - CAVE_VA} B free)")
    print(f"  FS TBB : {info['tbb_va']} ({info['tbb_bytes']} B in-place, SYNC 750 us / Burst 800 us)")
    print(f"  Lines  : {meta['patched_lines']} iHex lines patched (image size unchanged: {info['fw_size']} B)")
    print(f"  physical_flash_verified: {info['physical_flash_verified']}")


if __name__ == "__main__":
    main()
