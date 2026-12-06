"""Prepare the exact supplied DEX input archives; fail closed on missing/mismatched data."""
import pathlib,sys,hashlib,zipfile,re
root=pathlib.Path(sys.argv[1])
expected=(
    ("trip-dex-1.zip","8767c5673a03b6ae6015005f292472ee201c28ba710dac7e898d8e01d35a4c00"),
    ("trip-dex-2.zip","daea4e94fdf74bfafd8867125c3cedf72f768fe58458375f1daa6b95c68f268c"),
    ("naver-dex-1.zip","045af027a7ca3b80d0ea33b07e99bf5a46b65f0e586f76e95f528042ef97533d"),
    ("naver-dex-2.zip","e487cb62471e9bdaf08494b8ef2bf71e741583c137901b933bf0cec1106214c4"),
    ("naver-dex-3.zip","bc695e11f7c86bcde51e61ac07ca8b4425c5419615b215019c1f9725eb99c6e4"),
    ("resource-index.zip","76fa3a9b58c2e46261be34990089c50fb7d89c5cfa94ae409470e5fd6e2f6791"),
)
for n,h in expected:
    p=root/n
    assert p.is_file(), f"Missing authorized input: {n}"
    assert hashlib.sha256(p.read_bytes()).hexdigest()==h, f"Hash mismatch: {n}"
for module,count,parts in [('trip',11,2),('naver',40,3)]:
    seen=set()
    with zipfile.ZipFile(root/(module+'.apk'),'w',zipfile.ZIP_STORED) as out:
        for i in range(1,parts+1):
            with zipfile.ZipFile(root/f'{module}-dex-{i}.zip') as src:
                for n in src.namelist():
                    assert re.fullmatch(r'classes[0-9]*\.dex',n) and n not in seen,n
                    seen.add(n);out.writestr(n,src.read(n))
    assert seen=={'classes.dex',*(f'classes{i}.dex' for i in range(2,count+1))}
print('INPUTS_VERIFIED')
