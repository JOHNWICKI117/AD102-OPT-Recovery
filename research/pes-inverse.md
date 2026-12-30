# Reading PES sizes from the last visits to a group

**中文摘要**　在一组明确的排序假设下，取同一 GPC 最后 p 次出现的局部 TPC 编号，排序后差分即可还原 p 个 PES 的成员数。六份归档中 33 组全部可解，反向打破同分的规则仅能解释其中 6 组。15 组有虚拟编号的记录均通过独立对照。单凭访问顺序，没有任何一组能唯一还原内部编号。本机软件分组给出的三个短组都是 1、2、2。采用另一张 AD102 记录的位置分组后，缺位仍可在每个短组的 0 或 1，不能据此认定黄色 OFF 的物理位置。

## A test using only the end of a sequence

Take the archived AD104 short row. Read its local logical TPC IDs in increasing global TPC ID, keeping only entries from this group and taking one entry per TPC. The sequence is **1, 3, 0, 2, 4**. The independent [count table](pes-index.md) gives three active PESs. The last three entries are 0, 2 and 4. Treat them as inclusive ends of consecutive ranges, starting at 0. The ranges are [0], [1,2], [3,4], with sizes **1, 2, 2**.

This inverse calculation needs no physical TPC mask and no virtual IDs. It depends on the assumptions below. All six archive sources were already known during development. This is a retrospective consistency test.

## Why the endpoints work

Let `p` be the number of nonempty PESs in one GPC, `u` a candidate internal number, `k` the exported local logical number and `q` the global TPC number. A visit means the next entry in the order table. It gives no execution time.

1. Assume each member belongs to exactly one PES and the internal IDs cover 0 through n−1. Export k by concatenating the PESs in label order, with increasing u inside each one.
2. Compare two candidates **from the same GPC**. Removing either leaves identical GPC counts. In the [SCG score](scg-order.md), the remaining distinction is whether that PES stays nonempty. With P active PESs in total, the second score field is the floor of 512 times the remaining fraction. Here P is at most 33. Keeping one more PES therefore increases that field strictly. As long as a PES has multiple members, no singleton in that GPC wins.
3. Break equal scores by choosing the lower internal number first within a GPC. Each PES then keeps its greatest u for the last phase. That member has the greatest k in its range. Exactly p members remain at the start of that phase. Sorting the last p values of k thus gives the range endpoints. Subtract the previous endpoint from each, taking the initial predecessor as −1.

Visits to other GPCs cannot change this comparison inside one GPC. It also works with more than two members per PES. The endpoint test alone is insufficient in that general case. For example, with one PES the sequence 1,0,2 ends at the correct maximum but violates the required order of the first two visits.

Under the lower-first rule, the prefix of length n−p and the suffix of length p must **each** increase in u. The [inverse solver](../tools/pes_inverse.py) tries every choice of p internal IDs for the suffix. This fixes the values in both parts. It then checks monotonicity inside the inferred ranges. Conversely, any assignment passing these checks produces exactly the observed visits, since each prefix item is still in a nonsingleton PES and each suffix item is its PES's last member. Reflecting both ID axes gives the upper-first test.

## Source evidence and limits

* In NVIDIA's embedded driver the [mask reader](https://github.com/nvidia-mirror/linux-nvgpu/blob/e2d19ad097705759f616989606ca97b8480aff8e/drivers/gpu/nvgpu/hal/gr/config/gr_config_gm20b_fusa.c#L59-L73) obtains membership separately for each PES. [Configuration](https://github.com/nvidia-mirror/linux-nvgpu/blob/e2d19ad097705759f616989606ca97b8480aff8e/drivers/gpu/nvgpu/common/gr/gr_config.c#L32-L56) stores those masks. The [candidate builder](https://github.com/nvidia-mirror/linux-nvgpu/blob/e2d19ad097705759f616989606ca97b8480aff8e/drivers/gpu/nvgpu/hal/gr/config/gr_config_gv100_fusa.c#L433-L444) combines them, then [enumerates bits below the active TPC count](https://github.com/nvidia-mirror/linux-nvgpu/blob/e2d19ad097705759f616989606ca97b8480aff8e/drivers/gpu/nvgpu/hal/gr/config/gr_config_gv100_fusa.c#L282-L319). Its [score calculation](https://github.com/nvidia-mirror/linux-nvgpu/blob/e2d19ad097705759f616989606ca97b8480aff8e/drivers/gpu/nvgpu/hal/gr/config/gr_config_gv100_fusa.c#L91-L125) considers which PES loses a member. No hardware access is used in our replay.
* [Nouveau v6.15](https://github.com/torvalds/linux/blob/v6.15/drivers/gpu/drm/nouveau/nvkm/engine/gr/gv100.c#L242-L264) keeps the first maximum. The linked nvgpu selection loop keeps the last maximum. We test the two conventions separately. The [PES conversion](https://github.com/nvidia-mirror/linux-nvgpu/blob/e2d19ad097705759f616989606ca97b8480aff8e/drivers/gpu/nvgpu/hal/gr/init/gr_init_gv11b_fusa.c#L339-L364) sums preceding PES sizes and the number of smaller IDs within the current PES. The [export path](https://github.com/nvidia-mirror/linux-nvgpu/blob/e2d19ad097705759f616989606ca97b8480aff8e/drivers/gpu/nvgpu/os/linux/ioctl_ctrl.c#L1173-L1212) shows where this conversion can occur.
* A [later NVIDIA source comment](https://github.com/LineageOS/android_kernel_nvidia_nvgpu/blob/3b3041e9cddbcff127005232972c6b0dfcc1641d/drivers/gpu/nvgpu/hal/gr/config/gr_config_gb10b_fusa.c#L571-L579) describes separate physical, logical and PES-aware virtual TPC IDs on Ampere and a further migration ID on Hopper. The [conversion call](https://github.com/LineageOS/android_kernel_nvidia_nvgpu/blob/3b3041e9cddbcff127005232972c6b0dfcc1641d/drivers/gpu/nvgpu/hal/gr/config/gr_config_gb10b_fusa.c#L194-L199) explicitly takes a virtual ID. This supports testing the desktop RM field `virtualTpcId` as u. We have no direct observation tying that field to the input masks of the desktop Ada implementation.
* [US 2023/0288471 A1, Tables I and II](https://patents.justia.com/patent/20230288471) illustrates two seven-member numberings. Assuming groups of three physical slots, the inferred PES masks in virtual space are (0x49,0x12,0x24) and (0x29,0x52,0x04). The forward conversion reproduces all 14 logical IDs. These illustrative tables give no global visit sequence, so they supply no evidence about which tie rule was used.

## Results from the six archives

The solver takes `p` from the logical count field, which agrees here with the number of active PESs after the index checks in the [preceding study](pes-index.md). It first solves for u from k. Only then does it check the reported virtual column where available. Numeric strings below list one digit per member.

| Local k visits | Groups | Inferred sizes | Possible u lists per group | Reported v in k order, where available | Inferred masks assuming u = v, hex |
|---|---:|---|---:|---|---|
| 13024 | 4 | 1,2,2 | 5 | 01324 | 01, 0a, 14 |
| 024135 | 18 | 2,2,2 | 5 | 031425 | 09, 12, 24 |
| 102 | 2 | 1,2 | 2 | 012 | 01, 06 |
| 0213 | 6 | 2,2 | 2 | 0213 | 05, 0a |
| 0231 | 1 | 2,1,1 | 3 | 0312 | 09, 02, 04 |
| 02413 | 2 | 2,2,1 | 5 | 03142 | 09, 12, 04 |

All **33 groups** admit lower-first solutions. The upper-first rule admits only six, before considering virtual IDs. None of the 33 groups uniquely determines u. All **15 groups with v**, covering 67 TPCs, admit their reported values. The other 18 groups lack that field. The masks above are inferred for the matching records with v. They are not observed hardware masks.

For a further check, the solver scores the entire device with g then u as the tie order. It recovers all 172 observed (group, k) coordinates using recorded v where available and a compatible assignment elsewhere. Choosing opposite extreme assignments also recovers all 172. The group interleaving therefore adds a consistency check while leaving internal IDs ambiguous.

## What the result says about our 66-SM card

The [local proxy](tpc-rank.md) orders adjacent SM pairs by their smaller SM ID, uses affinity as group label, and ranks CUPTI bits within each group. This translation is an assumption. Testing p from 1 through 3 leaves **only 3** in every local group. The three short groups give sizes 1,2,2, the other three give 2,2,2. No physical slot number enters this result.

Assume a common six-position assignment to ordered PES labels across the card. Each short group has one gap. There are 216 ordered triples of possible gaps before using the visit data. The [solver](../tools/pes_inverse.py) counts the possibilities under progressively stronger assumptions.

| Constraint on position-to-PES assignment | Assignments | Remaining gap triples |
|---|---:|---:|
| Derive sizes from this card's proxy alone | 90 | 96 |
| Also require the external AD102 full and short profiles | 30 | 36 |
| Use one shared assignment across all six archives, treating narrower profiles as prefixes | 2 | 15 |
| Accept the external AD102 position map 001122 on this card | 1 | 8 |

The first line follows without importing another card's map. Each gap must be in the first PES, which has two possible positions. Three distinct gap positions are therefore impossible under these assumptions. The second line fixes bit 0 as a member of that PES but leaves its partner unspecified. In the third line the surviving maps are **001122 and 011022**. In every archived mask bits 1 and 3 have identical membership. Exchanging them also transforms the first [fixed-order fit](bit-orders.md) into the second. The separately published position map selects 001122 among these two. Applying it to our card still permits every combination of gaps 0 and 1. All four levels allow three bit-0 gaps. The two historical physical layouts remain unresolved.

## A falsifiable consequence for the 4090 comparison

For the [0x37 + 0x3b profile](bit-orders.md), if the position map is 001122 and PES order is preserved, **both** short rows have sizes 2,1,2. With lower-first ties the first two visits in either row must be the set {0,3}. The middle singleton, k=2, cannot occur in those two visits. This holds for all 30 internal assignments consistent with those sizes, giving 12 possible sequences. Upper-first predicts {1,4} instead.

Under the previous group-interleaving assumptions, k=2 at global position 20 or 21 would falsify the combined lower-first, mapping and export assumptions. Among the four previously compared families only longest first satisfies both short rows under these added constraints. Its 03214 admits five internal numberings. The rotate prediction 02314 would need sizes 2,2,1. Even the same internal numbering 03124 can describe either sequence if the group sizes change. A matching order table for this board remains unavailable. This calculation does not establish a hardware implementation or a recovered TPC.

## Reproduce

    python -B tools/pes_inverse.py --check
    python -B tools/pes_inverse.py --order 13024 --pes 3
    python -B tools/pes_inverse.py --order 13024 --pes 3 --virtual 01324
    python -B -m unittest discover -s tests -p "test_pes_inverse.py"

The order is k in increasing q within a single GPC. The optional virtual list is indexed by k. Add `--last` to test the reverse tie direction. [Independent tests](../tests/test_pes_inverse.py) enumerate every visit permutation for one through six members and up to three nonempty PESs. They compare the inverse solver with direct forward selection, including impossible observations and groups with more than two members. Everything runs offline.
