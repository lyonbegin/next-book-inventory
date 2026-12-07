"""Read-only APK XML/DEX ownership and cast consistency audit."""
import collections, hashlib, json, pathlib, re, struct, subprocess, sys, zipfile
apk=pathlib.Path(sys.argv[1]); bt=pathlib.Path(sys.argv[2]); ev=pathlib.Path(sys.argv[3]);ev.mkdir(parents=True,exist_ok=True)
assert len(sys.argv)==5 and sys.argv[4]=='post-patch'
prefix='hitel.kyobopair.ebook.'
def run(*a):return subprocess.run([str(x) for x in a],text=True,capture_output=True,check=True).stdout
def u32(d,p):return struct.unpack_from('<I',d,p)[0]
def classes(d):
    sn,so,tn,to,pn,po,fn,fo,mn,mo,cn,co=struct.unpack_from('<12I',d,56)
    def string(i):
        p=u32(d,so+i*4)
        while d[p]&128:p+=1
        p+=1
        return d[p:d.index(b'\0',p)].decode('utf-8','surrogatepass')
    return {string(u32(d,to+4*u32(d,co+i*32)))[1:-1].replace('/','.') for i in range(cn)}
resource=run(bt/'aapt2','dump','resources',apk)
owners=collections.defaultdict(set);rid=None
for l in resource.splitlines():
    m=re.match(r'\s*resource\s+(0x[0-9a-fA-F]{8})\b',l)
    if m:rid=int(m[1],16)
    if rid is not None:
        m=re.search(r'\(file\)\s+(res/\S+?\.xml)(?:\s|$)',l)
        if m:owners[m[1]].add(rid>>24)
findings=[]; failures=[]; scanned=0; allclasses=set()
with zipfile.ZipFile(apk) as z:
    for n in z.namelist():
        if re.fullmatch(r'classes\d*\.dex',n):allclasses.update(classes(z.read(n)))
    for n in z.namelist():
        if not re.match(r'res/(layout|navigation|xml|menu)(?:-[^/]+)?/.*\.xml$',n):continue
        try:tree=run(bt/'aapt2','dump','xmltree','--file',n,apk)
        except subprocess.CalledProcessError as e:
            failures.append({'path':n,'error':e.stderr[-300:]});continue
        scanned+=1
        for l in tree.splitlines():
            m=re.search(r'^\s*E:\s+([\w.$]+)',l)
            if not m:
                m=re.search(r'^\s*A:\s+(?:[^ ]+:)?(?:class|name|targetClass|layout_behavior)(?:\([^)]*\))?="([\w.$]+)"',l)
            if not m:continue
            name=m[1]
            if name.startswith(prefix):continue
            if name not in allclasses or prefix+name not in allclasses:continue
            own=sorted(owners.get(n,set()))
            if 128 in own or not own:
                findings.append({'path':n,'resource_packages':[hex(x) for x in own],'xml_class':name,'ebook_expected':prefix+name,'severity':'ebook_owned_collision' if own==[128] else 'ambiguous_owner'})
report={'apk_sha256':hashlib.sha256(apk.read_bytes()).hexdigest(),'classes':len(allclasses),'xml_scanned':scanned,'resource_paths_indexed':len(owners),'xml_parse_failures':failures,'findings':findings,'known_crash_detected':any(x['xml_class']=='androidx.appcompat.widget.ContentFrameLayout' and x['severity']=='ebook_owned_collision' for x in findings)}
(ev/'xml-dex-crosscheck.json').write_text(json.dumps(report,indent=2))
print('XML_DEX_SUMMARY',json.dumps({**report,'findings':findings[:60]}),flush=True)
assert scanned and len(allclasses)==55120
assert not failures, failures
assert not any(x['severity']=='ebook_owned_collision' for x in findings), 'Remaining eBook-owned XML collisions'
print('POST_PATCH_XML_GATE_PASS', 'ambiguous remaining', len(findings), flush=True)
