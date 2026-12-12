"""Place ARM64 libraries in the installed application, preserving existing owners."""
import hashlib
import re
import zipfile

def install_libraries(host,out,parts):
    seen={}
    manifest={}
    for _,path in parts:
        with zipfile.ZipFile(path) as part:
            for item in part.infolist():
                name=item.filename
                if not re.fullmatch(r'lib/arm64-v8a/[A-Za-z0-9_.+-]+\.so',name):
                    continue
                data=part.read(item)
                if not data.startswith(b'\x7fELF\x02\x01') or data[18:20]!=b'\xb7\x00':
                    raise ValueError(('Expected AArch64 ELF',name))
                digest=hashlib.sha256(data).hexdigest()
                if name in seen:
                    if seen[name]!=digest:raise ValueError(('Conflicting Millie libraries',name))
                    continue
                seen[name]=digest
                target=name
                if name in host.NameToInfo:
                    if hashlib.sha256(host.read(name)).hexdigest()==digest:
                        manifest[name]=digest
                        print('MILLIE_NATIVE_SHARED',name)
                        continue
                    target='assets/modules/millie/native/'+name
                if target in out.NameToInfo:raise ValueError(('Duplicate library',target))
                out.writestr(target,data,compress_type=zipfile.ZIP_STORED)
                manifest[target]=digest
                print('MILLIE_NATIVE_INSTALLED',target)
    if not manifest:raise ValueError('No Millie ARM64 library found')
    return manifest
