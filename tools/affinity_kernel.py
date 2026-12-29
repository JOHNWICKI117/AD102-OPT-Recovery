"""Assemble a fixed, standalone SM89 measurement kernel and verify its instructions.

Only the program generated from PROBE in this file is accepted. Static tool.
"""
import json
import os
from pathlib import Path
import re
import struct
import subprocess
from tempfile import TemporaryDirectory

from cuda_offline import ROOT, PINS, OFFLINE, stage, sha, require

# PTX lacks an affinity intrinsic. Use a second, statically decoded version
# of our own lane-ID probe, with the sole S2R source changed to SR_AFFINITY.
# This has no device interface, MMIO, other processes or driver code as input.
PROBE = b""".version 8.0
.target sm_89
.address_size 64
.visible .entry observe(.param .u64 output) {
 .reg .u32 %sm0,%sm1,%selector,%cta,%thread,%idx;
 .reg .u64 %p,%off;
 ld.param.u64 %p,[output];
 mov.u32 %cta,%ctaid.x;
 mov.u32 %thread,%tid.x;
 mad.lo.u32 %idx,%cta,32,%thread;
 mov.u32 %sm0,%smid;
 mov.u32 %selector,%laneid;
 mov.u32 %sm1,%smid;
 mul.wide.u32 %off,%idx,16;
 add.u64 %p,%p,%off;
 st.global.v4.u32 [%p],{%idx,%sm0,%selector,%sm1};
 ret;
}
"""


def compile_pair():
    stage()
    def run(exe, *args):
        tool = OFFLINE / exe
        require(sha(tool.read_bytes()) == PINS[exe][-1], 'tool digest')
        proc = subprocess.run([str(tool), *args], cwd=work, capture_output=True, timeout=30,
                              env=dict(os.environ, PATH=str(Path(os.environ['SystemRoot'])/'System32')))
        require(proc.returncode == 0, (proc.stderr+proc.stdout).decode('ascii', 'replace')[:300])
        return proc.stdout.decode('ascii').replace('\r\n', '\n')

    root = ROOT / 'build'
    root.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=root) as tmp:
        work = Path(tmp)
        (work/'read.ptx').write_bytes(PROBE)
        run('ptxas.exe', '-arch=sm_89', '-o', 'lane.cubin', 'read.ptx')
        lane = (work/'lane.cubin').read_bytes()
        before = run('nvdisasm.exe', 'lane.cubin')
        require(lane[:6] == b'\x7fELF\x02\x01' and '.text.observe' in before, 'bad sm89 binary')
        # Locate exactly one SR_LANEID read in the only executable section.
        offset = struct.unpack_from('<Q', lane, 40)[0]
        width, count = struct.unpack_from('<HH', lane, 58)
        require(width == 64 and offset + count*width <= len(lane), 'section header bounds')
        sections = [struct.unpack_from('<IIQQQQIIQQ', lane, offset+i*width) for i in range(count)]
        code = [(s[4], s[5]) for s in sections if s[2] & 4]
        require(len(code) == 1, 'unexpected executable sections')
        start, size = code[0]
        matches = re.findall(r'/\*([0-9a-fA-F]+)\*/\s+S2R\s+R\d+,\s+SR_LANEID\s*;', before)
        require(len(matches) == before.count('SR_LANEID') == 1, 'expected a single lane read')
        pc = int(matches[0], 16)
        require(pc % 16 == 0 and pc+16 <= size and start+size <= len(lane), 'instruction bounds')
        pos = start + pc
        require(lane[pos:pos+2] == b'\x19\x79' and lane[pos+9] == 0, 'unexpected SM89 S2R')
        affinity = lane[:pos+9] + bytes([28]) + lane[pos+10:]
        (work/'affinity.cubin').write_bytes(affinity)
        after = run('nvdisasm.exe', 'affinity.cubin')
        require(before.count('SR_AFFINITY') == 0 and after.count('SR_AFFINITY') == 1
                and before.replace('SR_LANEID', 'SR_AFFINITY') == after, 'instruction decode differs')
        instructions = [' '.join(x.split()) for x in after.splitlines()
                        if re.match(r'\s*/\*[\da-fA-F]+\*/\s+[A-Z]', x)]
        require(sum('STG.' in x for x in instructions) == 1, 'expected one output store')
        meta = dict(ptx_sha256=sha(PROBE), lane_sha256=sha(lane), affinity_sha256=sha(affinity),
                    sass_sha256=sha(after.encode('ascii')), instructions=instructions)
        return lane, affinity, meta


if __name__ == '__main__':
    print(json.dumps(compile_pair()[2], indent=2))
