"""Offline Unicorn test suite for Viper 8K (0091, v1.03.01_r1, PAW3399, Cortex-M4).
Strictly offline simulation. Never runs any updater EXE or touches hardware.
"""
from __future__ import annotations

import argparse
import io
import struct
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from capstone import CS_ARCH_ARM, CS_MODE_THUMB, Cs
from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_MCLASS, UC_MODE_THUMB, Uc
from unicorn.arm_const import (
    UC_ARM_REG_LR,
    UC_ARM_REG_PC,
    UC_ARM_REG_R0,
    UC_ARM_REG_R1,
    UC_ARM_REG_SP,
)
from sfx_utils import (
    calc_pe_checksum,
    decode_ihex,
    parse_dotnet_resources,
    read_7bit_int,
    resolve_stock_exe,
)

OFFICIAL_EXE = resolve_stock_exe("VIPER8K_STOCK", "Viper8K_0091_FirmwareUpdater_v1.03.01_r1.exe")
HOOK_THUMB = HERE / "hook_0b86_viper8k.thumb"

ZIP_START_OFFSET = 0x1FA41
ZIP_LEN_OFFSET = 0x1FA39
BASE = 0x20000000
SIZE = 0x11C00

DISPATCH_ENTRY = 0x2000D41C
REQ_FLAG_ADDR = 0x04000835  # 0x0400082D + 8, bit 5 (0x20)
PKT_BUF = 0x04003038
HOOK_CALL_SITE = 0x2000D49C
STOCK_0B_HANDLER = 0x2000D638

STOCK_SPI_READ = 0x2000F104   # uint32_t spi_read(uint32_t reg, uint8_t *out_val)
STOCK_SPI_WRITE = 0x2000F194  # uint32_t spi_write(uint32_t reg, uint32_t val)

MODE_SWITCHER = 0x2000E954    # set_motion_sync(bool enable)
MODE_TAIL_SITE = 0x2000E974   # bl 0x2000F194 (0x7F = 0)

INIT_START = 0x2000E97C
INIT_END = 0x2000EC72
CAVE_ADDR = 0x2000EA50
POST_MODE_TAIL = 0x2000EC38
PERSIST_RAM = 0x04005800
INTERNAL_VER_VA = 0x2001136A  # read by 00:81 (0x2000C32C) & 00:87 (0x2000C33C)
INTERNAL_VER_STOCK = bytes([1, 3, 1])
INTERNAL_VER_PATCHED = bytes([1, 99, 0])  # v1.99.00


def encode_thumb_bl(src: int, dst: int) -> bytes:
    delta = dst - (src + 4)
    assert -(1 << 24) <= delta < (1 << 24) and (delta & 1) == 0
    s = (delta >> 24) & 1
    i1 = (delta >> 23) & 1
    i2 = (delta >> 22) & 1
    j1 = (~(i1 ^ s)) & 1
    j2 = (~(i2 ^ s)) & 1
    imm10 = (delta >> 12) & 0x3FF
    imm11 = (delta >> 1) & 0x7FF
    hw1 = 0xF000 | (s << 10) | imm10
    hw2 = 0xD000 | (j1 << 13) | (j2 << 11) | imm11
    return struct.pack("<HH", hw1, hw2)


def load_stock_image() -> bytes:
    raw = OFFICIAL_EXE.read_bytes()
    zlen, = struct.unpack_from("<Q", raw, ZIP_LEN_OFFSET)
    ent = parse_dotnet_resources(
        zipfile.ZipFile(io.BytesIO(raw[ZIP_START_OFFSET : ZIP_START_OFFSET + zlen])).read(
            "DeviceUpdater.resources"
        )
    )
    items = sorted(
        (int(k[9:]), ent[k]["val"])
        for k in ent
        if k.startswith("DevFWLine") and k[9:].isdigit()
    )
    mem, upper = {}, 0
    for _, line in items:
        b = bytes.fromhex(line.strip()[1:])
        cnt, addr, rt = b[0], (b[1] << 8) | b[2], b[3]
        if rt == 0:
            for i in range(cnt):
                mem[upper + addr + i] = b[4 + i]
        elif rt == 4:
            upper = ((b[4] << 8) | b[5]) << 16
        elif rt == 2:
            upper = ((b[4] << 8) | b[5]) << 4
    lo, hi = min(mem), max(mem) + 1
    assert lo == BASE and (hi - lo) == SIZE
    buf = bytearray(b"\xff" * SIZE)
    for k, v in mem.items():
        buf[k - lo] = v
    return bytes(buf)


def extract_init_pairs(img: bytes) -> list[tuple[int, int]]:
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    pairs = []
    r0 = r1 = None
    for ins in md.disasm(img[INIT_START - BASE : INIT_END - BASE], INIT_START):
        if ins.mnemonic == "movs":
            p = [x.strip() for x in ins.op_str.split(",")]
            if p[0] == "r0":
                r0 = int(p[1].lstrip("#"), 0)
            elif p[0] == "r1":
                r1 = int(p[1].lstrip("#"), 0)
        elif ins.mnemonic in ("bl", "b.w") and ins.op_str == f"#0x{STOCK_SPI_WRITE:x}":
            assert r0 is not None and r1 is not None
            pairs.append((r0, r1))
            r0 = r1 = None
    assert len(pairs) == 94, f"expected 94 init pairs, got {len(pairs)}"
    return pairs


def build_patched_image(stock: bytes) -> bytes:
    pairs = extract_init_pairs(stock)
    hook = HOOK_THUMB.read_bytes()
    assert len(hook) <= (INIT_END - CAVE_ADDR), f"hook too big: {len(hook)}"

    mut = bytearray(stock)
    # Compacted INIT loop @ 0x2000E97C..0x2000E994 (24 B) + table (188 B)
    loop = bytearray()
    loop += struct.pack("<H", 0xB570)  # push {r4, r5, r6, lr}
    loop += struct.pack("<H", 0xA405)  # adr r4, 0x2000E994
    loop += struct.pack("<H", 0x255E)  # movs r5, #94
    loop += struct.pack("<H", 0x7820)  # ldrb r0, [r4, #0]
    loop += struct.pack("<H", 0x7861)  # ldrb r1, [r4, #1]
    loop += encode_thumb_bl(INIT_START + len(loop), STOCK_SPI_WRITE)
    loop += struct.pack("<H", 0x3402)  # adds r4, #2
    loop += struct.pack("<H", 0x3D01)  # subs r5, #1
    loop += struct.pack("<H", 0xD1F8)  # bne 0x2000E982
    loop += struct.pack("<H", 0xBD70)  # pop {r4, r5, r6, pc}
    loop += struct.pack("<H", 0x46C0)  # nop (align table to 0x2000E994)
    assert len(loop) == 24
    table = bytes(b for pair in pairs for b in pair)
    assert len(table) == 188
    assert INIT_START + len(loop) + len(table) == CAVE_ADDR

    for a in range(INIT_START, INIT_END, 2):
        mut[a - BASE : a - BASE + 2] = b"\xc0\x46"
    mut[INIT_START - BASE : INIT_START - BASE + 24] = loop
    mut[INIT_START + 24 - BASE : CAVE_ADDR - BASE] = table
    mut[CAVE_ADDR - BASE : CAVE_ADDR - BASE + len(hook)] = hook

    # Patch 0x0B dispatch call site -> overlay
    mut[HOOK_CALL_SITE - BASE : HOOK_CALL_SITE - BASE + 4] = encode_thumb_bl(HOOK_CALL_SITE, CAVE_ADDR)
    # Patch set_motion_sync final bank-0 write -> post_mode_tail
    mut[MODE_TAIL_SITE - BASE : MODE_TAIL_SITE - BASE + 4] = encode_thumb_bl(MODE_TAIL_SITE, POST_MODE_TAIL)
    # Bump internal firmware version (00:81 / 00:87) from v1.03.01 -> v1.99.00
    assert mut[INTERNAL_VER_VA - BASE : INTERNAL_VER_VA - BASE + 3] == INTERNAL_VER_STOCK
    mut[INTERNAL_VER_VA - BASE : INTERNAL_VER_VA - BASE + 3] = INTERNAL_VER_PATCHED
    return bytes(mut)


def make_razer_pkt(cls: int, cmd: int, data: bytes) -> bytes:
    pkt = bytearray(90)
    pkt[0] = 0x00
    pkt[1] = 0x1F
    pkt[5] = len(data)
    pkt[6] = cls
    pkt[7] = cmd
    pkt[8 : 8 + len(data)] = data
    csum = 0
    for i in range(2, 88):
        csum ^= pkt[i]
    pkt[88] = csum
    return bytes(pkt)


def verify_checksum(pkt: bytes) -> bool:
    c = 0
    for i in range(2, 88):
        c ^= pkt[i]
    return c == pkt[88]


def run_sim(img: bytes):
    mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    mu.mem_map(0x20000000, 0x20000)
    mu.mem_map(0x04000000, 0x10000)
    mu.mem_map(0xFFFFF000, 0x1000)
    mu.mem_write(BASE, img)

    spi_log: list[tuple[str, int, int]] = []
    cur_bank = [0]
    sensor_regs: dict[tuple[int, int], int] = {(0x0D, 0x48): 0xDD}
    readback_override: dict[tuple[int, int], int] = {}
    spi_fail = [False]
    stock_0b_hits = [0]

    def hook_code(uc, addr, size, _ud):
        if addr == STOCK_SPI_WRITE:
            reg = uc.reg_read(UC_ARM_REG_R0) & 0xFF
            val = uc.reg_read(UC_ARM_REG_R1) & 0xFF
            spi_log.append(("W", reg, val))
            if reg == 0x7F:
                cur_bank[0] = val
            else:
                sensor_regs[(cur_bank[0], reg)] = val
            uc.reg_write(UC_ARM_REG_R0, 1)
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR) | 1)
        elif addr == STOCK_SPI_READ:
            reg = uc.reg_read(UC_ARM_REG_R0) & 0x7F
            out_ptr = uc.reg_read(UC_ARM_REG_R1)
            val = readback_override.get(
                (cur_bank[0], reg), sensor_regs.get((cur_bank[0], reg), 0x5A)
            )
            spi_log.append(("R", reg, val))
            uc.mem_write(out_ptr, bytes([val]))
            uc.reg_write(UC_ARM_REG_R0, 0 if spi_fail[0] else 1)
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR) | 1)
        elif addr == STOCK_0B_HANDLER:
            stock_0b_hits[0] += 1
            uc.mem_write(PKT_BUF + 8, bytes([0x77]))
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR) | 1)

    mu.hook_add(UC_HOOK_CODE, hook_code)
    SENTINEL = 0x2001FF00

    def call(fn_addr: int, r0: int = 0):
        mu.reg_write(UC_ARM_REG_SP, 0x04007F00)
        mu.reg_write(UC_ARM_REG_R0, r0)
        mu.reg_write(UC_ARM_REG_LR, SENTINEL | 1)
        mu.emu_start(fn_addr | 1, SENTINEL, count=200000)

    def send_pkt(pkt: bytes) -> bytes:
        mu.mem_write(PKT_BUF, pkt)
        mu.mem_write(REQ_FLAG_ADDR, b"\x20")
        call(DISPATCH_ENTRY)
        assert (mu.mem_read(REQ_FLAG_ADDR, 1)[0] & 0x20) == 0, "REQ_FLAG bit5 not cleared"
        return bytes(mu.mem_read(PKT_BUF, 90))

    return mu, spi_log, sensor_regs, readback_override, spi_fail, stock_0b_hits, call, send_pkt


def test_sfx_utils_guards() -> None:
    def expect_value_error(fn) -> None:
        try:
            fn()
        except ValueError:
            return
        raise AssertionError("Malformed sfx_utils input was not rejected with ValueError")

    assert read_7bit_int(b"\xff\xff\xff\xff\x0f", 0) == (0xFFFFFFFF, 5)
    expect_value_error(lambda: read_7bit_int(b"\x80", 0))
    expect_value_error(lambda: read_7bit_int(b"\x80" * 5, 0))
    expect_value_error(lambda: read_7bit_int(b"\xff\xff\xff\xff\x10", 0))
    expect_value_error(lambda: read_7bit_int(b"\x00", 1))

    truncated = bytearray(24)
    struct.pack_into("<I", truncated, 0, 0xBEEFCACE)
    expect_value_error(lambda: parse_dotnet_resources(bytes(truncated)))
    excessive = bytearray(28)
    struct.pack_into("<I", excessive, 0, 0xBEEFCACE)
    struct.pack_into("<III", excessive, 12, 1, 10001, 0)
    expect_value_error(lambda: parse_dotnet_resources(bytes(excessive)))

    assert decode_ihex({}, "FWLine") == b""
    sparse = {
        "FWLine1": {"val": ":0100000041BE"},
        "FWLine2": {"val": ":0100030042BA"},
    }
    assert decode_ihex(sparse, "FWLine") == b"A\xff\xffB"

    expect_value_error(lambda: calc_pe_checksum(b"\x00" * 0x3F))
    bad_pe = bytearray(0x100)
    struct.pack_into("<I", bad_pe, 0x3C, 0x80)
    expect_value_error(lambda: calc_pe_checksum(bytes(bad_pe)))
    bad_pe[0x80 : 0x84] = b"PE\x00\x00"
    assert isinstance(calc_pe_checksum(bytes(bad_pe)), int)
    struct.pack_into("<I", bad_pe, 0x3C, 0x200)
    expect_value_error(lambda: calc_pe_checksum(bytes(bad_pe)))

    from build_viper8k_exe_offline import build_sfx

    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        bad_sfx = root / "bad_sfx.exe"
        output = root / "output.exe"
        raw = bytearray(ZIP_START_OFFSET + 4)
        struct.pack_into("<Q", raw, ZIP_LEN_OFFSET, 0)
        bad_sfx.write_bytes(raw)
        try:
            build_sfx(bad_sfx, output, None, "9.99.99")
        except RuntimeError as exc:
            assert "ZIP start signature" in str(exc)
        else:
            raise AssertionError("Invalid SFX ZIP start signature was accepted")


def main() -> None:
    global OFFICIAL_EXE
    ap = argparse.ArgumentParser(description="Offline Unicorn verification for Viper 8K 0B:86")
    ap.add_argument("--official", default=None, help="Path to stock Viper 8K updater EXE")
    args = ap.parse_args()
    if args.official:
        OFFICIAL_EXE = Path(args.official)
    stock = load_stock_image()
    patched = build_patched_image(stock)
    assert patched[INTERNAL_VER_VA - BASE : INTERNAL_VER_VA - BASE + 3] == INTERNAL_VER_PATCHED

    # 1. Stock INIT vs Patched INIT identical 94 SPI writes
    _, log_s, _, _, _, _, call_s, _ = run_sim(stock)
    call_s(INIT_START)
    mu, log_p, regs, readback_override, spi_fail, stock_hits, call_p, send = run_sim(patched)
    call_p(INIT_START)
    assert log_s == log_p and len(log_p) == 94, f"INIT drift: {len(log_s)} vs {len(log_p)}"
    print("[PASS 1/10] INIT parity: 94/94 identical SPI_WRITE pairs")

    # 2. Non-0B:86 passthrough
    log_p.clear()
    rsp = send(make_razer_pkt(0x0B, 0x81, b"\x00\x00"))
    assert rsp[0] == 2 and rsp[8] == 0x77 and stock_hits[0] == 1 and verify_checksum(rsp)
    print("[PASS 2/10] Stock 0B:81 passthrough intact")

    # 3. 0B:86 op=1 write 0x0D:0x48 = 0xDC
    log_p.clear()
    rsp = send(make_razer_pkt(0x0B, 0x86, bytes([1, 0x0D, 0x48, 0xDC])))
    assert rsp[0] == 2 and list(rsp[8:12]) == [0xAA, 0x0D, 0x48, 0xDC] and verify_checksum(rsp)
    assert log_p == [("W", 0x7F, 0x0D), ("W", 0x48, 0xDC), ("R", 0x48, 0xDC), ("W", 0x7F, 0x00)]
    print("[PASS 3/10] 0B:86 op=1 write 0x0D:0x48=0xDC + bank restore")

    # 4. 0B:86 op=2 read 0x0D:0x48 (verifies 2-arg spi_read(reg, &out))
    log_p.clear()
    rsp = send(make_razer_pkt(0x0B, 0x86, bytes([2, 0x0D, 0x48, 0x00])))
    assert rsp[0] == 2 and list(rsp[8:12]) == [0xAA, 0x0D, 0x48, 0xDC] and verify_checksum(rsp)
    assert log_p == [("W", 0x7F, 0x0D), ("R", 0x48, 0xDC), ("W", 0x7F, 0x00)]
    print("[PASS 4/10] 0B:86 op=2 read 0x0D:0x48 -> 0xDC (2-arg spi_read)")

    # 5. 0B:86 op=4 count == 1
    rsp = send(make_razer_pkt(0x0B, 0x86, bytes([4, 0, 0, 0])))
    assert rsp[0] == 2 and list(rsp[8:12]) == [0xAA, 0, 0, 1] and verify_checksum(rsp)
    print("[PASS 5/10] 0B:86 op=4 persist count == 1")

    # 6. 0B:86 op=1 write Bank 0 (0x00:0x40 = 0x12)
    log_p.clear()
    rsp = send(make_razer_pkt(0x0B, 0x86, bytes([1, 0x00, 0x40, 0x12])))
    assert rsp[0] == 2 and list(rsp[8:12]) == [0xAA, 0x00, 0x40, 0x12]
    assert log_p == [("W", 0x40, 0x12), ("R", 0x40, 0x12)]
    print("[PASS 6/10] 0B:86 op=1 Bank 0 write skips 0x7F switch")

    # 7. Mode switcher set_motion_sync(1) (stock writes 0xDD) -> replay overrides back to 0xDC via bit-0 RMW!
    regs[(0x00, 0x40)] = 0x80
    log_p.clear()
    call_p(MODE_SWITCHER, 1)
    assert regs[(0x0D, 0x48)] == 0xDC and regs[(0x00, 0x40)] == 0x12
    assert log_p == [
        ("W", 0x7F, 0x0D), ("W", 0x48, 0xDD), ("W", 0x7F, 0x00),
        ("W", 0x7F, 0x0D), ("R", 0x48, 0xDD), ("W", 0x48, 0xDC), ("W", 0x7F, 0x00),
        ("W", 0x40, 0x12),
    ]
    print("[PASS 7/10] set_motion_sync(1) replay keeps 0x0D:0x48=0xDC (RMW) + 0x00:0x40=0x12")

    # 8. Update persisted 0x0D:0x48 to 0xDD, call set_motion_sync(0) (stock writes 0xDC) -> replay restores 0xDD!
    rsp = send(make_razer_pkt(0x0B, 0x86, bytes([1, 0x0D, 0x48, 0xDD])))
    assert rsp[0] == 2
    log_p.clear()
    call_p(MODE_SWITCHER, 0)
    assert regs[(0x0D, 0x48)] == 0xDD
    print("[PASS 8/10] set_motion_sync(0) replay restores 0x0D:0x48=0xDD")

    # 9. 0B:86 op=3 clear -> set_motion_sync(1) has zero drift
    rsp = send(make_razer_pkt(0x0B, 0x86, bytes([3, 0, 0, 0])))
    assert rsp[0] == 2 and list(rsp[8:12]) == [0xAA, 0, 0, 0]
    log_p.clear()
    call_p(MODE_SWITCHER, 1)
    assert log_p == [("W", 0x7F, 0x0D), ("W", 0x48, 0xDD), ("W", 0x7F, 0x00)]
    print("[PASS 9/10] 0B:86 op=3 clear -> set_motion_sync(1) zero-drift")

    # 10. Invalid arg guards
    for bad in [
        make_razer_pkt(0x0B, 0x86, bytes([1, 0, 0x40])),
        make_razer_pkt(0x0B, 0x86, bytes([0, 0, 0x40, 0])),
        make_razer_pkt(0x0B, 0x86, bytes([5, 0, 0x40, 0])),
        make_razer_pkt(0x0B, 0x86, bytes([1, 0x19, 0x40, 0])),
        make_razer_pkt(0x0B, 0x86, bytes([1, 0x00, 0x7F, 0])),
    ]:
        log_p.clear()
        rsp = send(bad)
        assert rsp[0] == 5 and len(log_p) == 0 and verify_checksum(rsp)
    print("[PASS 10/12] Invalid args (including op=0) rejected with zero SPI traffic")

    # 11. Readback mismatch must fail closed, restore Bank 0, and leave persist RAM untouched.
    persist_before = bytes(mu.mem_read(PERSIST_RAM, 4 * (3 + 16)))
    readback_override[(0x0D, 0x48)] = 0xCC
    log_p.clear()
    rsp = send(make_razer_pkt(0x0B, 0x86, bytes([1, 0x0D, 0x48, 0xDD])))
    assert rsp[0] == 3 and rsp[8] == 0xDD and verify_checksum(rsp)
    assert log_p == [
        ("W", 0x7F, 0x0D), ("W", 0x48, 0xDD),
        ("R", 0x48, 0xCC), ("W", 0x7F, 0x00),
    ]
    assert log_p[-1] == ("W", 0x7F, 0x00), "Bank 0 was not restored"
    assert bytes(mu.mem_read(PERSIST_RAM, 4 * (3 + 16))) == persist_before
    print("[PASS 11/12] 0xDD readback mismatch fails closed + Bank 0/persist intact")

    # 12. SPI failure injection -> status=3, pkt[8]=0xBB, persist RAM untouched
    readback_override.clear()
    persist_before_bb = bytes(mu.mem_read(PERSIST_RAM, 4 * (3 + 16)))
    spi_fail[0] = True
    log_p.clear()
    rsp_bb = send(make_razer_pkt(0x0B, 0x86, bytes([1, 0x0D, 0x48, 0xDD])))
    spi_fail[0] = False
    assert rsp_bb[0] == 3 and rsp_bb[8] == 0xBB and verify_checksum(rsp_bb)
    assert bytes(mu.mem_read(PERSIST_RAM, 4 * (3 + 16))) == persist_before_bb
    print("[PASS 12/13] 0xBB SPI failure injection returns status=3/0xBB + persist intact")
    # 13. Pure-Python malformed input and SFX ZIP-start regression checks.
    test_sfx_utils_guards()
    print("[PASS 13/13] sfx_utils malformed inputs and SFX ZIP start rejected")
    print("VIPER_8K_UNICORN_10_OF_10_PASS")
    print("VIPER_8K_UNICORN_13_OF_13_PASS")


if __name__ == "__main__":
    main()
