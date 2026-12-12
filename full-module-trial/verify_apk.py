"""Audit the final signed APK independently of workdir ID maps or intermediate ZIPs."""
from collections import Counter
from pathlib import Path
import hashlib
import json
import struct
import subprocess
import sys
import zipfile
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "unified-resource-trial"))
from merge_pool import Table, U16, U32, chunks


def xml_refs(raw):
    for kind, block in chunks(raw, U16(raw, 2), len(raw)):
        h = U16(block, 2)
        if kind == 0x180:
            yield from (v for (v,) in struct.iter_unpack("<I", block[h:]))
        elif kind == 0x102:
            start, stride, count = struct.unpack_from("<HHH", block, h + 8)
            for j in range(count):
                p = h + start + stride * j + 12
                if block[p + 3] in (1, 2, 7, 8):
                    yield U32(block, p + 4)
        elif kind == 0x104 and block[h + 7] in (1, 2, 7, 8):
            yield U32(block, h + 8)


def table_refs(entry):
    pos = U16(entry, 0)
    if U16(entry, 2) & 1:
        yield U32(entry, 8)
        for j in range(U32(entry, 12)):
            off = pos + 12 * j
            yield U32(entry, off)
            if entry[off + 7] in (1, 2, 7, 8):
                yield U32(entry, off + 8)
    elif entry[pos + 3] in (1, 2, 7, 8):
        yield U32(entry, pos + 4)


def verify(apk, bt):
    for cmd in ([bt / 'apksigner', 'verify', apk], [bt / 'zipalign', '-c', '-P', '16', '4', apk]):
        subprocess.run(cmd, check=True, stdout=subprocess.PIPE)
    with apk.open('rb') as f:
        sha = hashlib.file_digest(f, 'sha256').hexdigest()
    with zipfile.ZipFile(apk) as z:
        table = Table(z.read('resources.arsc'))
        names = set(z.namelist())
        if len(names) != len(z.namelist()):
            raise ValueError('Duplicate ZIP paths')
        paths = {s for s in table.global_pool.names if s.startswith('res/')}
        if paths - names:
            raise ValueError(sorted(paths - names)[:10])
        icon = 'ks_millie_exo_icon_fastforward'
        expected = {'ks_millie_exo_' + stem + '_fastforward' for stem in
                    ['legacy_controls', 'notification', 'styled_controls_simple']}
        target, = [k for k, v in table.entries.items() if v == icon]
        counts = Counter()
        unresolved, aliases, vectors = set(), set(), set()

        def audit(refs, kind, source):
            for ref in refs:
                if ref >> 24 == 0x7f:
                    counts[kind] += 1
                    if ref not in table.entries:
                        unresolved.add((hex(ref), source))

        for (kind, config), (_, vals) in table.config.items():
            for index, raw in vals.items():
                rid = 0x7f000000 | kind << 16 | index
                name = table.entries[rid]
                audit(table_refs(raw), 'local_table_references', hex(rid))
                pos = U16(raw, 0)
                if name in expected:
                    if U16(raw, 2) & 1 or raw[pos + 3] != 1 or U32(raw, pos + 4) != target:
                        raise ValueError(('Wrong icon alias', name))
                    aliases.add(name)
                if rid == target:
                    if raw[pos + 3] != 3:
                        raise ValueError('Missing icon file')
                    vectors.add(table.global_pool.names[U32(raw, pos + 4)])
        if aliases != expected or not vectors:
            raise ValueError('Missing fast-forward resources')
        for path in vectors:
            result = subprocess.run([bt / 'aapt2', 'dump', 'xmltree', '--file', path, apk],
                                    capture_output=True, check=True)
            if result.stderr or b'E: vector' not in result.stdout:
                raise ValueError(('Invalid vector', path))
        for path in sorted(paths | {'AndroidManifest.xml'}):
            raw = z.read(path)
            if raw[:2] == b'\x03\x00' and len(raw) >= 8 and U32(raw, 4) == len(raw):
                counts['binary_xml_files'] += 1
                audit(xml_refs(raw), 'local_xml_references', path)
        if unresolved:
            raise ValueError(('Unresolved local IDs', len(unresolved), sorted(unresolved)[:10]))
        return dict(scope='Signed APK, outer resources and manifest only', sha256=sha,
                    resource_ids=len(table.entries), paths=len(paths), unresolved_local_ids=0,
                    target=hex(target), aliases=sorted(aliases), vectors=sorted(vectors), **counts)


if __name__ == '__main__':
    print(json.dumps(verify(Path(sys.argv[1]), Path(sys.argv[2]).resolve()), indent=2))
