"""Offline Rust integration test of the pinned, pure topology analyzer, before and after the patch."""
from pathlib import Path
import hashlib
import json
import os
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT/'references/downloads/source-tree/tools/ssdiag/main.rs'
PATCH = ROOT/'patches/ssdiag-gr-order.patch'
SOURCE_HASH = '8efd7d03b09d67192c4ab3f969fd2ee76754da0680a6062acc124be643ce819c'
PATCH_HASH = 'ec2def272459cab82c3eebe03af7b81a7fa7e501bfec34cf6cdb31b8e6b3acf4'
FIELD_TEST = ROOT/'patches/ssdiag-gh100-pair.patch'
FIELD_HASH = 'a9a463eb5ba16022d105fc2d38c0f630cf2d32613faf7ea46046f5a7eb2ff3ba'


def read_fixed(path, pin):
    raw = path.read_bytes().replace(b'\r\n', b'\n')
    if hashlib.sha256(raw).hexdigest() != pin:
        raise ValueError('wrong snapshot or patch ' + path.name)
    return raw.decode('utf8')


def core(text):
    def span(start, stop):
        a = text.index(start)
        return text[a:text.index(stop, a)]
    return '\n'.join([
        '#![allow(dead_code)]',
        'fn hx32(v:u32) -> String { format!("{v:#010x}") }',
        *re.findall(r'^const (?:TPC_STATUS_BASE|OPT_GPC_DISABLE|OPT_GPC_DEFECTIVE): u32 = .*?;', text, re.M),
        span('fn badf_bucket(', '\n}\n') + '\n}',
        span('#[derive(Clone, Copy, Debug, PartialEq, Eq)]\nenum DieFamily', 'fn die_by_boot0('),
        span('fn die_by_boot0(', '\n}\n') + '\n}',
        span('const GR_TOPO_UNITS:', 'fn topo_word_fmt('),
        span('fn topology_family(', 'fn ring_cmd_name('),
        span('fn ring_intr0_fault_names(', 'fn decode_ring_intr0('),
        span('fn topo_tpc_order_note(' if 'fn topo_tpc_order_note(' in text else 'fn analyze_topology(',
             'fn print_topology_diag(').rstrip(),
    ])


def test_code(patched):
    samples = json.loads((ROOT/'references/community/gr-order.json').read_bytes())
    samples.extend(json.loads((ROOT/'references/community/gr-followup.json').read_bytes()))
    h = json.loads((ROOT/'experiments/gr-history.json').read_bytes())['snapshot']['gr']
    samples.append(dict(arch='AD102', boot0_hex='192000a1', gr_topo_hex=f"{h['gr_topo_word']:08x}",
                        status=h['status'], stat_gpc=h['stat_gpc'], units_words=h['units_words'],
                        reported_warnings=[]))
    cases = []
    for index, sample in enumerate(samples):
        die = sample['arch']
        if die not in ('AD102','AD103','GA102'):
            raise ValueError('unexpected fixture')
        boot, topo = [int(sample[k], 16) for k in ('boot0_hex','gr_topo_hex')]
        status, units, mask = sample['status'], sample['units_words'], sample['stat_gpc']
        warnings = sample['reported_warnings']
        if not all(type(v) is int and 0 <= v < 2**32 for v in [boot, topo, mask, *status, *units]
                   + [v for row in warnings for v in row]):
            raise ValueError('invalid fixture')
        want = [f'GR unit GPC{i} TPC_COUNT={a} != STATUS_OPT_TPC_GPC active={b}' for i, a, b in warnings]
        cases.append(f"""
#[test]
fn integrated_{die.lower()}_{index}() {{
    let status: &[u32] = &{status};
    let units: &[u32] = &{units};
    let mut words = std::collections::BTreeMap::<u32,u32>::new();
    words.insert(GR_TOPO_UNITS, {topo});
    words.insert(AMPADA_STATUS_OPT_GPC, {mask});
    for (k, &v) in status.iter().enumerate() {{
        words.insert(TPC_STATUS_BASE + 4 * k as u32, v);
    }}
    for (k, &v) in units.iter().enumerate() {{
        words.insert(GR_GPC_UNIT_BASE + GR_GPC_UNIT_STRIDE * k as u32, v);
    }}
    let report = analyze_topology(&|i| *words.get(&i).unwrap_or(&u32::MAX),
                                  {boot}, "{'ampere' if die == 'GA102' else 'ada'}");
    let observed: Vec<_> = report.warnings.iter().map(String::as_str)
        .filter(|w| w.starts_with("GR unit GPC") && w.contains("TPC_COUNT=")).collect();
    let expected: &[&str] = &{json.dumps(want)};
    assert_eq!(observed, expected);
    assert_eq!(report.status_active_tpcs, Some(units.iter().map(|v| v & 31).sum()));
    assert_eq!(report.gr_tpc_sum, report.status_active_tpcs);
    assert!(!report.status_active_tpcs_partial);
    let notes = report.notes.iter().filter(|x| x.contains("match after sorting")).count();
    assert_eq!(notes, {int(patched and bool(want))});
}}
""")
    return '\n'.join(cases)


def main():
    src = read_fixed(SOURCE, SOURCE_HASH)
    diff = read_fixed(PATCH, PATCH_HASH)
    field = read_fixed(FIELD_TEST, FIELD_HASH)
    rustc = shutil.which('rustc') or str(Path.home()/'.cargo/bin/rustc.exe')
    subprocess.run([rustc, '--version'], check=True)
    directory = ROOT/'build'
    directory.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=directory) as folder:
        tmp = Path(folder)
        target = tmp/'tools/ssdiag/main.rs'
        target.parent.mkdir(parents=True)
        target.write_bytes(src.encode('utf8'))
        # git apply can silently skip paths if invoked from a nested worktree folder.
        subprocess.run(['git', 'apply', '--no-index', '--directory='+tmp.relative_to(ROOT).as_posix(), '-'],
                       cwd=ROOT, check=True, input=field.encode('utf8'))
        with_test = target.read_text(encoding='utf8')
        start = with_test.index('    #[test]\n    fn topology_hopper_h200_observed_tpc_order()')
        end = with_test.index('    #[test]\n    fn topology_blackwell_gb20x_full_die_', start)
        if with_test[:start] + with_test[end:] != src:
            raise ValueError('field test changed the analyzer')
        field_case = with_test[start:end]
        subprocess.run(['git', 'apply', '--no-index', '--directory='+tmp.relative_to(ROOT).as_posix(), '-'],
                       cwd=ROOT, check=True, input=diff.encode('utf8'))
        changed = target.read_text(encoding='utf8')
        if changed == src or 'fn topo_tpc_order_note(' not in changed:
            raise ValueError('patch was not applied to the isolated copy')
        for label, text in [('original', src), ('patched', changed)]:
            fixture = core(text) + test_code(label == 'patched') + '\n' + field_case
            if label == 'patched':
                marker = '        assert_eq!(rep.gr_unit_stride, 0x10000);'
                if fixture.count(marker) != 1:
                    raise ValueError('ambiguous field fixture')
                fixture = fixture.replace(marker, marker +
                    '\n        assert!(!rep.notes.iter().any(|s| s.contains("match after sorting")));')
            if label == 'patched':
                extra = text[text.index('    #[test]\n    fn topo_tpc_order_ga102_and_ad103()'):
                             text.index('    #[test]\n    fn mcfg_entry_validation_matches_loader_rules()')]
                fixture += '\n' + extra
            path = tmp/(label+'.rs')
            path.write_bytes(fixture.encode('utf8'))
            exe = tmp/(label + ('.exe' if os.name == 'nt' else ''))
            print(label, flush=True)
            subprocess.run([rustc, '--edition=2021', '--test', str(path), '-o', str(exe)],
                           cwd=tmp, check=True, timeout=60)
            subprocess.run([str(exe)], cwd=tmp, check=True, timeout=10)


if __name__ == '__main__':
    main()
