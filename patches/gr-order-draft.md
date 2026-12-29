# Draft for upstream review

**ssdiag — explain complete GR and STATUS counts that match only after reordering**

On [AD103](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/237#issuecomment-8163994795) and [GA102](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/237#issuecomment-8168093897), totals agree and all in-range GPCs are enabled. There are three and two positional warnings respectively. Both sets of GR counts match the corresponding STATUS counts after sorting. The current positional warnings are valuable because the true assignment remains unresolved.

[Proposed patch](ssdiag-gr-order.patch) against [3a2144d](https://github.com/physicsdolphin/nv-uefi-unlocker/tree/3a2144d24ebd7118f0087cd62a22d58d1f9511b3) adds a contextual note for this case. It retains the original order, labels and all warnings. It requires dense indexing and complete positive active counts. The analyzer already limits the mask to the die width. The helper removes zero placeholders only at confirmed disabled slots, checks the observed GR count and compares multiplicities. Equal totals alone are insufficient. No additional device access is introduced.

### Verification

The [Rust replay driver](../tools/verify_gr_patch.py) accepts the pinned upstream `tools/ssdiag/main.rs` at `references/downloads/source-tree/tools/ssdiag/main.rs` and the exact patch. It copies the file to a temporary build directory and applies the patch there. It extracts the original calculation and tables, supplies plain hex formatting and an in-memory lookup of the [two field records](../references/community/gr-order.json) and [AD102 history](../experiments/gr-history.json). Unspecified words return the all-ones sentinel. Assertions concern the selected TPC counts, order note and original positional warnings. The test does not recreate the entire diagnostic or test a device.

```text
python -B tools/gr_order.py --check
python -B tools/verify_gr_patch.py
```

The updated run also includes [five additional reports](../references/community/gr-followup.json). Rust 1.98.1 ran eight original tests, eight patched integration tests and eight helper tests successfully. All 16 positional warnings survived. The five records with a permutation gained a note. The three controls emitted no new note. See [the initial analysis](../research/gr-order.md) and [the AD102 counterexample](../research/gr-followup.md). No issue or pull request has been submitted.

### Separate Hopper regression

The [H200 test-only patch](ssdiag-gh100-pair.patch) applies independently to the same upstream revision. It covers a case where totals match and two positions differ even at the corrected stride. The harness asserts that removing the added test restores the original source byte for byte. It then runs the test with both analyzers. The dense-order note must stay off because upstream handles Hopper separately. With this addition, Rust 1.98.1 passed nine tests on the original analyzer and seventeen with the note patch, including eight helper tests. The [comparison](../research/gr-gh100.md) explains why a hard-coded swap of slots 5 and 7 is unwarranted.
