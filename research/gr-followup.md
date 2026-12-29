# Three AD102 records rule out a shared fixed slot order

**No fixed ordering of the 12 GPC slots can reproduce even two of these three AD102 reports by skipping whole-disabled slots.** All three report 64 active TPCs in 11 groups. Their dense GR vectors are identical. Their five-TPC slots differ, and the differences force contradictory relative orders.

This is a conditional result about how to read the reports. It assumes each readable GR count describes one enabled STATUS slot and the reported counts and slot labels are reliable within each record. The systems, software states and board histories differ. The result leaves open a layout-dependent or software-dependent ordering. It does not establish which physical slot corresponds to a particular affinity label on our 2689.

| Source | Group mask | Disabled slot | Active slots with 5 TPCs | Printed warning slots |
|---|---|---|---|---|
| [A · 4090](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/237#issuecomment-8156510705) | 0x002 | 1 | 4, 7 | 0, 2, 4, 7 |
| [B · 4090](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/370#issuecomment-8174393917) | 0x400 | 10 | 2, 9 | 0, 1, 2, 9 |
| [C · 4090](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/237#issuecomment-8159115112) | 0x040 | 6 | 0, 1 | none |

The author of B already pointed out the discrepancy between GR units 0 and 1 and STATUS slots 2 and 9. The additional test here compares candidate orders across reports. Each GR vector begins with two 5s followed by nine 6s. Warnings use the GPC label assigned by the diagnostic. For example, A has dense mismatches at indices 0, 1, 3 and 6, printed as slots 0, 2, 4 and 7.

## A direct contradiction

Slots 2 and 4 remain active on both A and B. In A, slot 4 has five TPCs and slot 2 has six. Every five must precede every six to match the observed GR vector. This puts 4 before 2. B reverses the two counts and requires 2 before 4. Removing unrelated slots cannot reverse a fixed order. The same argument works for A versus C using slots 4 and 0, and B versus C using 2 and 0.

The [replay](../tools/gr_followup.py) counts admissible orders by tracking which slots have already been placed. For each candidate slot, the rank in each record is the number of already placed enabled slots in that record. The next count must agree in every record where the candidate is enabled. This calculation accepts any target vector, including unsorted vectors. A [small exhaustive control](../tests/test_gr_followup.py) checks the method on all 120 permutations of five slots.

| Records considered | Compatible full orders |
|---|---:|
| A, B or C separately | 8,709,120 each |
| A + B, A + C or B + C | 0 each |
| A + B + C | 0 |

For one record, either order of the five-TPC slots and any order of the nine six-TPC slots work. The missing slot has 12 possible insertion positions, giving 2! × 9! × 12. This test concerns GR counts on the 4090. The [previous partial order study](order-model.md) asks a different question about positions of the two OPT and one RECONF markers on 2689. Its 864 candidates cannot be eliminated by the 4090 GR counts.

## Cross-checks and scope

The [3080 control](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/368) has mask 0x10. Removing slot 4 gives 5, 5, 6, 6, 6, 6 and no positional warnings. An [additional 4080 record](https://github.com/physicsdolphin/nv-uefi-unlocker/issues/237#issuecomment-8160966353) has STATUS counts 5, 5, 6, 4, 6, 6, 6 and GR counts 4, 5, 5, 6, 6, 6, 6. This accounts for three more warnings.

All five [follow-up numeric records](../references/community/gr-followup.json) agree with increasing active counts. Together with the [first two](gr-order.md) they give seven distinct external vectors and 16 positional warnings. This selected set of public reports cannot establish a universal sorting algorithm. Equal counts also leave the order within a class undetermined. The extractor compares masked STATUS values, architecture, in-range group mask and GR counts for duplicates. Distinct vectors do not guarantee distinct hardware. A board with a nonsorted, complete GR vector would be a useful counterexample.

The [diagnostic patch](../patches/gr-order-draft.md) now handles complete dense reports with disabled groups. It only explains a count permutation and preserves every warning. The local AD102 baseline remains 66 SMs. These records do not demonstrate a yellow OPT change.

## Reproduction

```text
python -B tools/gr_followup.py --check
python -B -m unittest discover -s tests -p test_gr_followup.py
python -B tools/gr_followup.py --extract one-ssdiag-report.txt
```

The last command is optional. Use one plain-text report from the linked sources. It extracts numerical fields only, supports both array and table forms of STATUS, and selects the dense GR window containing MYINDEX/GPCID. It rejects ambiguous or incomplete inputs. The output excludes host inventories. The collection contains no diagnostic programs, firmware or original logs.

## 中文摘要

三份 AD102 4090 报告中，11 个活动组均按 5、5、其余为 6 的顺序报告。A 要求槽 4 排在槽 2 之前，B 则相反，两份报告里这两槽都处于活动状态。任意两份记录都排除了“全卡共用一个固定顺序，仅跳过整组禁用”的解释。这个反例适用于这几份 GR 记录，不能推出本机 2689 的物理坐标。原先关于 OPT/RECONF 位置的 864 种次序是另一个问题。
