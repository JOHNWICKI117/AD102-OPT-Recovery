"""Offline numerical projections from two pinned papers. No download or device calls."""
from hashlib import sha256
import re
import subprocess

if __package__:
    from .gr_order import check
    from .scg_order import partition
else:
    from gr_order import check
    from scg_order import partition


def project(groups):
    check(len(groups) == 8 and all(groups), 'group count')
    labels = [None] * 132
    for group, members in enumerate(groups):
        for sm in members:
            check(type(sm) is int and 0 <= sm < 132 and labels[sm] is None, 'duplicate or invalid SM')
            labels[sm] = group
    check(None not in labels, 'missing SM')
    check(labels[::2] == labels[1::2], 'pair crosses groups')
    return ''.join(map(str, partition(labels[::2])))


def dgna(text):
    groups = []
    for line in text.splitlines():
        if line.count(',') >= 14:
            row = re.search(r'\b(\d+(?:,\s*\d+){14,})\.\s*$', line)
            check(row, 'unexpected Table 4 layout')
            groups.append([int(x) for x in row[1].split(',')])
    return project(groups)


def die_scaling(text):
    groups = []
    # Figure 3 has two columns for H200 followed by two for B200.
    # Require the whole geometry but use only the left panel.
    for line in text.splitlines():
        if re.match(r'^\s*\d+\s+\d+\s+', line):
            cols = [list(map(int, col.split())) for col in re.split(r'\s{5,}', line.strip())]
            check(len(cols) == 4 and all(5 <= len(c) <= 10 for c in cols), 'figure layout')
            if cols[0][0] % 2 == 0:
                groups.extend(cols[:2])
            else:
                check(len(groups) >= 2, 'orphan row')
                for i in range(2):
                    check(cols[i] == [x+1 for x in groups[i-2]], 'unexpected second row')
                    groups[i-2].extend(cols[i])
    return project(groups)


def verify(directory, observations):
    for gpu, extract in [('H100', dgna), ('H200', die_scaling)]:
        source = observations[gpu]
        with (directory / source['filename']).open('rb') as stream:
            pdf = stream.read(source['bytes']+1)
        check(len(pdf) == source['bytes'] and sha256(pdf).hexdigest() == source['sha256'],
              'PDF differs from pinned source')
        page = str(source['page'])
        cmd = ['pdftotext', '-f', page, '-l', page, '-layout', '-enc', 'UTF-8', '-', '-']
        text = subprocess.run(cmd, input=pdf, capture_output=True, check=True, timeout=30)
        check(extract(text.stdout.decode('utf-8')) == source['membership'], 'paper projection differs')
