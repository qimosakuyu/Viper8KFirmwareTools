# Historical Release integrity notice — Viper8KFirmwareTools

- **Status:** HOLD — historical metadata conflict
- **Affected tag:** `v1.99.00-checksums-20261220`
- **Audit reference:** DENIA-GITHUB-REPAIR-ALL / R1 independent evidence, captured 2026-12-31
- **Scope:** metadata reconciliation only; no assertion that either candidate digest identifies a safe or valid firmware artifact.

## Recorded discrepancy

| Source location | Release body assertion | Attached evidence |
|---|---|---|
| Release body line 5 / Unlock | 23,457,931 B; SHA-256 `c1dc5da2dd6063bc9811fc799d2a81c56e3e8699c251db97fb37cb01d322d3f2` | Attached `SHA256SUMS_PACKAGES.txt` line 1 for `Viper8K_0091_Unlock_v1.99.00.exe`: `b24ccdad222708f94df9d4d7c6abb70f6ed2aea15b8d653d81d9a71e46122920` |

## Required handling

1. The existing Release, tag, body, and attached assets are preserved unchanged. This notice does not rewrite history.
2. Do not treat the Release body digest as a valid asset checksum until the raw asset bytes and complete checksum file have been independently re-fetched and hashed.
3. Where the attached evidence is a `SHA256SUMS_PACKAGES.txt` line, its value is the digest stated by that checksum file, not a directly computed executable digest.
4. Keep this tag on HOLD. This discrepancy does not prove that either binary is correct, flashable, recoverable, or safe.
5. Any corrected publication must use a new version/tag, fresh asset inventory, independently computed SHA-256 values, and an explicit supersession note. Do not overwrite or delete the historical Release.

## Evidence boundary

The values above reproduce the discrepancy recorded in the R1 evidence archive. They are not a fresh live re-fetch in this R2 commit. Before any release decision, independently re-read the current GitHub Release API response and download the exact raw assets to verify whether the conflict still exists.
