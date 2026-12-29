# Draft for upstream review

**ssdiag — explain complete GR and STATUS counts that match only after reordering**

On [AD103](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/237#issuecomment-8163994795) and [GA102](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/237#issuecomment-8168093897), totals agree and all in-range GPCs are enabled. There are three and two positional warnings respectively. Both sets of GR counts match the corresponding STATUS counts after sorting. The current positional warnings are valuable because the true assignment remains unresolved.

[Proposed patch](ssdiag-gr-order.patch) against [3a2144d](https://github.com/physicsdolphin/nv-uefi-unlocker/tree/3a2144d24ebd7118f0087cd62a22d58d1f9511b3) adds a contextual note for this case. It retains the original order, labels and all warnings. It requires dense indexing, complete positive values, no disabled GPC in range and the observed GR group count matching both vectors. Equal totals alone are insufficient. No additional device access is introduced.

### Verification

The [Rust replay driver](../tools/verify_gr_patch.py) accepts the pinned upstream `tools/ssdiag/main.rs` at `references/downloads/source-tree/tools/ssdiag/main.rs` and the exact patch. It copies the file to a temporary build directory and applies the patch there. It extracts the original calculation and tables, supplies plain hex formatting and an in-memory lookup of the [two field records](../references/community/gr-order.json) and [AD102 history](../experiments/gr-history.json). Unspecified words return the all-ones sentinel. Assertions concern the selected TPC counts, order note and original positional warnings. The test does not recreate the entire diagnostic or test a device.

```text
python -B tools/gr_order.py --check
python -B tools/verify_gr_patch.py
```

Rust 1.98.1 ran three original and seven patched tests successfully. All five positional warnings survived and both reordered cases gained a note. The AD102 control emitted no new note. [Full analysis](../research/gr-order.md) includes the remaining ambiguity and a count-only negative control. No issue or pull request has been submitted.
