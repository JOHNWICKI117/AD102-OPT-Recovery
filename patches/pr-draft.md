# fix(diag): clarify that disabled-row TPC totals exclude cells counted as DEF

## 摘要 / Summary

Append `(DEF counted separately)` to the disabled-row TPC count in the cuts, verdict and experimentability summaries of both `ssdiag` and `diag-unlock.py`. The existing numbers can be confusing when a whole disabled GPC contains protected TPCs.

The six changes affect English output strings only. The classification order, format placeholders and numeric values stay the same. Existing substring checks retain the old wording. Consumers that require an exact line or punctuation immediately after `rows` may need to account for the added suffix.

## 类别 / Kind

- [x] Code — diagnostic tools, output text only
- [ ] Docs
- [ ] Compatibility data
- [ ] Packaging and scripts

## 检查单 / Checklist

- [x] The default non-tx build's device access paths are unchanged.
- [x] No NVIDIA firmware assets, keys or decrypted artifacts added.
- [ ] `cargo xt` — not run.
- [ ] `check_efi.py` — not applicable. No EFI artifacts changed.
- [x] Evidence for the count interpretation is included below.
- [x] Runtime strings are in English. No changes to comments or documentation.
- [x] Reviewed the diff and checked the archived values. No hardware run for this patch.

## 证据 / Evidence

Reviewed against [3a2144d](https://github.com/physicsdolphin/nv-uefi-unlocker/commit/3a2144d24ebd7118f0087cd62a22d58d1f9511b3). For readable rows, [Rust](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/tools/ssdiag/main.rs#L8902-L8916) and [Python](https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/tools/diag-unlock.py#L2444-L2458) assign an off cell with a protection flag to DEF before considering the whole-GPC category.

Two historical AD102 records illustrate the distinction. They are independent inputs, with unknown diagnostic build versions. H is an archived text excerpt and S is a manually transcribed screenshot. Both show 33 active TPCs.

| Record | STAT_GPC | Slots in disabled GPCs | DEF within those GPCs | Reported disabled-row count |
|---|---|---:|---:|---:|
| H | `0x21f` | 36 | 2 | 34 |
| S | `0x03f` | 36 | 0 | 36 |

The original H summary includes this excerpt.

```text
2 protected defect DEF, 34 TPC in GPC-disabled rows
```

Expected wording after the change, illustrated with the same values.

```text
2 protected defect DEF, 34 TPC in GPC-disabled rows (DEF counted separately)
```

For an independent offline check, use six slots per GPC on these AD102 records. Count the union of DEFECTIVE and DISABLE_CP within the disabled rows only. Adding the global DEF count would be unsafe because it can include cells in active GPCs.

```python
# Python 3.10+. Only nonzero marker words are listed, keyed by physical GPC.
def remaining(mask, defective, cp):
    marked = sum((defective.get(g, 0) | cp.get(g, 0)).bit_count()
                 for g in range(12) if mask & (1 << g))
    return 6 * mask.bit_count() - marked

assert remaining(0x21f, {3: 32, 9: 16}, {3: 32, 9: 16}) == 34  # H
assert remaining(0x03f, {}, {}) == 36                       # S
assert remaining(1, {0: 1, 1: 4}, {0: 3}) == 4              # synthetic control
```

The patch passed `git apply --check` against the pinned source files. Four local tests passed, including byte-for-byte reconstruction of the six text changes and replay of the two archived records. These were independent offline checks. Neither upstream program was built or executed. No hardware behavior or change in topology is claimed.

AI assistance was used to prepare the wording, draft and offline checks.
