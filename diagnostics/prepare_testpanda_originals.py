#!/usr/bin/env python3
"""Verify and prepare unmodified original split APKs from private GitHub inputs."""
import hashlib
import os
import shutil
import sys
import zipfile
from pathlib import Path

EXPECTED = {
 "qanda": {
  "base.apk": (78935937, "aa230dfd84e58a261c822dc603ae5903f51335dc488d18686304c23f36b2004c"),
  "split_config.arm64_v8a.apk": (36716350, "5f2e4af228710e5e36a9ddbf59f05f1938d059cc5c962e25446ceeafaafdc98c"),
  "split_config.xxhdpi.apk": (381799, "79955d20025d11b8f895e4f2bc74c7b5a000b396caa2e0cabaf53a7b51096c47"),
 },
 "pulda": {
  "base.apk": (283724578, "16ca4a0070491e3a90b6ebf755fccfe7586f18646624b0eb150033eba12c9b4d"),
  "split_config.arm64_v8a.apk": (71975872, "66d8fb9afbe645896a17cc710fbfb186c4897cb16cc37695509456290008f3ed"),
  "split_config.ko.apk": (29081, "9f6868a74fda7a0707d336698df9dbc65e6a0fea5d9615d70fcd9baf787895f7"),
  "split_config.xxhdpi.apk": (75202, "0fa62ad6a6db155a294c81e95a76a16a87f655e6fd9aaedd5e1375d6415965fd"),
 },
}
def verify(p, size, digest):
    if p.stat().st_size != size:
        raise RuntimeError(f"SIZE_MISMATCH {p.name}")
    with p.open("rb") as f:
        actual = hashlib.file_digest(f, "sha256").hexdigest()
    if actual != digest:
        raise RuntimeError(f"HASH_MISMATCH {p.name}: {actual}")
    if not zipfile.is_zipfile(p):
        raise RuntimeError(f"INVALID_APK {p.name}")

def prepare(root):
    lines = []
    for owner, files in EXPECTED.items():
        dest = root / owner
        dest.mkdir(parents=True, exist_ok=True)
        archives = [p for p in root.iterdir() if p.is_file() and p.name.lower() == owner + ".zip"]
        if len(archives) > 1:
            raise RuntimeError(f"DUPLICATE_SOURCE_ZIP {owner}")
        z = zipfile.ZipFile(archives[0]) if archives else None
        try:
            for name, (size, digest) in files.items():
                output = dest / name
                if not output.is_file():
                    if z is None:
                        raise RuntimeError(f"ORIGINAL_INPUT_MISSING {owner}/{name}")
                    members = [m for m in z.infolist() if not m.is_dir() and Path(m.filename).name == name]
                    if len(members) != 1 or members[0].file_size != size:
                        raise RuntimeError(f"ZIP_MEMBER_MISSING_OR_WRONG_SIZE {owner}/{name}")
                    temp = output.with_suffix(".apk.tmp")
                    with z.open(members[0]) as src, temp.open("wb") as out:
                        shutil.copyfileobj(src, out, length=1024*1024)
                    verify(temp, size, digest)
                    os.replace(temp, output)
                verify(output, size, digest)
                print(f"ORIGINAL_HASH_PASS {owner}/{name}")
                lines.append(f"{digest}  {owner}/{name}")
        finally:
            if z is not None:
                z.close()
    (root / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n")
    print("ORIGINAL_INPUTS_7_OF_7_VERIFIED")

if __name__ == "__main__":
    prepare(Path(sys.argv[1]))
