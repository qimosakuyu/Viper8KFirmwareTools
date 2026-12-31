"""Offline builder & readback verifier for Viper 8K (0091, v1.03.01_r1, PAW3399):
  - Unlock EXE:   Viper8K_0091_Unlock_v1.99.00.exe
  - Rollback EXE: Viper8K_0091_Rollback_v1.03.01.exe
Strictly offline. Never runs any updater EXE, never touches hardware, never overwrites official input.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import tempfile
import struct
import sys
import zipfile
from pathlib import Path
from output_guard import ensure_new_output, create_owned_temp, cleanup_owned_temp, publish_verified_outputs

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from sfx_utils import calc_pe_checksum, parse_dotnet_resources, resolve_out_dir, resolve_stock_exe
import test_viper8k_dispatch as _dispatch
from test_viper8k_dispatch import (
    BASE,
    SIZE,
    ZIP_LEN_OFFSET,
    ZIP_START_OFFSET,
    build_patched_image,
    load_stock_image,
)

UPGRADE_GATE_VER = "1.99.00"
ROLLBACK_GATE_VER = "9.99.99"
STOCK_VER = "1.03.01"
INTERNAL_VER_VA = 0x2001136A       # read by 00:81 (0x2000C32C) & 00:87 (0x2000C33C)
INTERNAL_VER_STOCK = bytes([1, 3, 1])
INTERNAL_VER_PATCHED = bytes([1, 99, 0])  # v1.99.00 matches UPGRADE_GATE_VER
OFFICIAL_FILENAME = "Viper8K_0091_FirmwareUpdater_v1.03.01_r1.exe"


def decode_ihex_devfw(entries: dict) -> bytes:
    items = sorted(
        (int(k[9:]), entries[k]["val"])
        for k in entries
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


def format_ihex_record(addr: int, kind: int, payload: bytes) -> str:
    rec = bytes([len(payload), (addr >> 8) & 0xFF, addr & 0xFF, kind]) + payload
    csum = (-sum(rec)) & 0xFF
    return ":" + (rec + bytes([csum])).hex().upper()


def patch_dotnet_resources_in_place(res_bytes: bytes, fw_new: bytes | None, new_gate_ver: str) -> tuple[bytes, int]:
    entries = parse_dotnet_resources(res_bytes)
    dev_ver = entries["DevFWVer"]
    assert dev_ver["val"] == STOCK_VER and len(new_gate_ver) == dev_ver["str_len"], "gate ver mismatch"

    res_mut = bytearray(res_bytes)
    so = dev_ver["str_offset"]
    res_mut[so : so + len(new_gate_ver)] = new_gate_ver.encode("utf-8")

    patched_lines = 0
    if fw_new is not None:
        old_items = sorted(
            (int(k[9:]), entries[k])
            for k in entries
            if k.startswith("DevFWLine") and k[9:].isdigit()
        )
        cur_base = 0
        for _, ent in old_items:
            line = ent["val"]
            rec = bytes.fromhex(line.strip()[1:])
            n, addr, kind, payload = rec[0], int.from_bytes(rec[1:3], "big"), rec[3], rec[4:-1]
            if kind == 2:
                cur_base = int.from_bytes(payload, "big") << 4
                continue
            if kind == 4:
                cur_base = int.from_bytes(payload, "big") << 16
                continue
            if kind != 0:
                continue
            va = cur_base + addr
            if BASE <= va < BASE + len(fw_new):
                new_payload = fw_new[va - BASE : va - BASE + n]
                if new_payload != payload:
                    new_line = format_ihex_record(addr, 0, new_payload) + line[len(line.rstrip()):]
                    assert len(new_line) == ent["str_len"], "HEX line len mismatch"
                    res_mut[ent["str_offset"] : ent["str_offset"] + ent["str_len"]] = new_line.encode("ascii")
                    patched_lines += 1
        assert patched_lines > 0, "no DevFWLine patched"
    return bytes(res_mut), patched_lines


def build_sfx(official_exe: Path, output_exe: Path, fw_target: bytes | None, gate_ver: str) -> dict:
    ensure_new_output(output_exe)
    if not official_exe.is_file():
        raise FileNotFoundError(f"Missing {official_exe}")
    if official_exe.resolve() == output_exe.resolve():
        raise ValueError("Refusing to overwrite official EXE")

    raw = official_exe.read_bytes()
    if raw[ZIP_START_OFFSET : ZIP_START_OFFSET + 4] != b"PK\x03\x04":
        raise RuntimeError("SFX ZIP start signature mismatch")
    orig_zip_len, = struct.unpack_from("<Q", raw, ZIP_LEN_OFFSET)
    with zipfile.ZipFile(io.BytesIO(raw[ZIP_START_OFFSET : ZIP_START_OFFSET + orig_zip_len]), "r") as old_zip:
        res_bytes = old_zip.read("DeviceUpdater.resources")
        entries = parse_dotnet_resources(res_bytes)
        off_fw = decode_ihex_devfw(entries)
        expected_fw = off_fw if fw_target is None else fw_target

        new_res, patched_lines = patch_dotnet_resources_in_place(res_bytes, fw_target, gate_ver)

        zbuf = io.BytesIO()
        with zipfile.ZipFile(zbuf, "w") as nz:
            for info in old_zip.infolist():
                data = new_res if info.filename == "DeviceUpdater.resources" else old_zip.read(info.filename)
                zi = zipfile.ZipInfo(filename=info.filename, date_time=info.date_time)
                zi.compress_type = info.compress_type
                zi.external_attr = info.external_attr
                nz.writestr(zi, data, compress_type=info.compress_type)
    zip_bytes = zbuf.getvalue()

    sfx_mut = bytearray(raw[:ZIP_START_OFFSET])
    struct.pack_into("<Q", sfx_mut, ZIP_LEN_OFFSET, len(zip_bytes))
    pe_off, = struct.unpack_from("<I", sfx_mut, 0x3C)
    opt_magic, = struct.unpack_from("<H", sfx_mut, pe_off + 24)
    assert opt_magic in (0x10B, 0x20B)
    dd_off = pe_off + 24 + (96 if opt_magic == 0x10B else 112)
    struct.pack_into("<II", sfx_mut, dd_off + 4 * 8, 0, 0)

    final_exe = bytearray(sfx_mut) + zip_bytes
    csum_off = pe_off + 24 + 64
    struct.pack_into("<I", final_exe, csum_off, calc_pe_checksum(final_exe))

    tmp_out, tmp_stream, tmp_identity = create_owned_temp(output_exe)
    try:
        with tmp_stream as f:
            f.write(final_exe)
            f.flush()
            os.fsync(f.fileno())
        rb = tmp_out.read_bytes()
        assert calc_pe_checksum(rb) == struct.unpack_from("<I", rb, csum_off)[0], "PE CheckSum mismatch"
        assert struct.unpack_from("<II", rb, dd_off + 32) == (0, 0), "Cert table not zeroed"
        rb_zip_len, = struct.unpack_from("<Q", rb, ZIP_LEN_OFFSET)
        assert rb_zip_len == len(zip_bytes), "ZIP len mismatch"
        with zipfile.ZipFile(io.BytesIO(rb[ZIP_START_OFFSET : ZIP_START_OFFSET + rb_zip_len]), "r") as rb_zip:
            assert rb_zip.testzip() is None, "ZIP CRC failed"
            rb_entries = parse_dotnet_resources(rb_zip.read("DeviceUpdater.resources"))
        assert rb_entries["DevFWVer"]["val"] == gate_ver, "DevFWVer mismatch"
        rb_fw = decode_ihex_devfw(rb_entries)
        assert rb_fw == expected_fw, "DevFW mismatch"
        diffs = sum(1 for a, b in zip(off_fw, rb_fw) if a != b)
        os.link(tmp_out, output_exe)
        return {
            "path": str(output_exe),
            "size": len(rb),
            "sha256": hashlib.sha256(rb).hexdigest(),
            "gate_ver": gate_ver,
            "patched_lines": patched_lines,
            "fw_diff_bytes": diffs,
            "fw_sha256": hashlib.sha256(rb_fw).hexdigest(),
        }
    finally:
        cleanup_owned_temp(tmp_out, tmp_identity)



def publish_output_pair(staged_paths: list[Path], final_paths: list[Path], marker_path: Path) -> None:
    records = []
    expected = {}
    for path in staged_paths:
        raw = path.read_bytes()
        record = {"name": path.name, "size_bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
        records.append(record)
        expected[path.name] = (len(raw), record["sha256"])
    marker_bytes = (json.dumps({"status": "VERIFIED_COMPLETE", "artifacts": records},
                               ensure_ascii=False, indent=2)).encode("utf-8")

    def verify(path: Path) -> None:
        raw = path.read_bytes()
        size, digest = expected[path.name]
        if len(raw) != size or hashlib.sha256(raw).hexdigest() != digest:
            raise RuntimeError("Output-set readback mismatch: " + str(path))

    publish_verified_outputs(staged_paths, final_paths, marker_path, marker_bytes, verify)

def main() -> None:
    ap = argparse.ArgumentParser(description="Offline builder for Viper 8K Unlock & Rollback EXEs")
    ap.add_argument("--official", default=None, help="Path to stock Viper 8K updater EXE")
    ap.add_argument("--out-dir", default=None, help="Output directory (default: ./out or RAZER_OUT_DIR)")
    args = ap.parse_args()
    official_exe = resolve_stock_exe("VIPER8K_STOCK", OFFICIAL_FILENAME, args.official)
    got_sha = hashlib.sha256(official_exe.read_bytes()).hexdigest().lower()
    exp_sha = "f06b7a9b8d8fbc51aae99ff8a2f3da95c1fd1669b2c4b5024dea96fb137aac42"
    if not (got_sha == exp_sha):
        raise RuntimeError(f"Official EXE SHA-256 mismatch: got {got_sha}, expected {exp_sha}")
    out_dir = resolve_out_dir(HERE, args.out_dir)
    _dispatch.OFFICIAL_EXE = official_exe

    stock = load_stock_image()
    patched = build_patched_image(stock)
    assert patched[INTERNAL_VER_VA - BASE : INTERNAL_VER_VA - BASE + 3] == INTERNAL_VER_PATCHED
    unlock_out = out_dir / "Viper8K_0091_Unlock_v1.99.00.exe"
    rollback_out = out_dir / "Viper8K_0091_Rollback_v1.03.01.exe"
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".r3-viper8k-", dir=out_dir) as stage_dir:
        stage = Path(stage_dir)
        staged_unlock, staged_rollback = stage / unlock_out.name, stage / rollback_out.name
        r_unlock = build_sfx(official_exe, staged_unlock, patched, UPGRADE_GATE_VER)
        r_rollback = build_sfx(official_exe, staged_rollback, None, ROLLBACK_GATE_VER)
        publish_output_pair([staged_unlock, staged_rollback], [unlock_out, rollback_out],
                             out_dir / f"{unlock_out.stem}-build-complete.json")
    r_unlock["path"] = str(unlock_out)
    r_rollback["path"] = str(rollback_out)
    print(json.dumps({"unlock": r_unlock, "rollback": r_rollback}, indent=2, ensure_ascii=False))
    print("VIPER8K_EXES_VERIFIED_OK")


if __name__ == "__main__":
    main()
