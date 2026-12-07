"""Merge actual AAPT2 proto resource tables and referenced files, not an installable APK.
No manifest/security changes. Original app manifests remain separate.
"""
import collections, hashlib, json, os, pathlib, sys, zipfile
from frameworks.base.tools.aapt2 import Resources_pb2 as pb
from google.protobuf.descriptor import FieldDescriptor

root=pathlib.Path(sys.argv[1])
src=root/'tv-resource-proto'
out=root/'tv-resource-merged'
out.mkdir(exist_ok=True)
specs=[('tradingview','TradingView.apk',0x7f,15963,''),
       ('kiwoom_s','default.apk',0x80,9446,'ks_'),
       ('kiwoom_global','S.apk',0x81,5318,'kg_')]
merged=pb.ResourceTable()
counts=collections.Counter()
report=[]
id_map=set()
dynamic={}
files={}
def walk(msg):
    yield msg
    for field,value in msg.ListFields():
        if field.type==FieldDescriptor.TYPE_MESSAGE:
            if field.label==FieldDescriptor.LABEL_REPEATED:
                for item in value:yield from walk(item)
            else:yield from walk(value)

def entries(table):
    return {(p.package_id.id<<24)|(t.type_id.id<<16)|e.entry_id.id
            for p in table.package for t in p.type for e in t.entry}

def newpath(path,prefix):
    if not prefix:return path
    p=pathlib.PurePosixPath(path)
    assert not p.is_absolute() and '..' not in p.parts
    return str(p.with_name(prefix+p.name))

def remap(rid,pkg,known):
    if rid>>24!=0x7f:return rid
    if rid not in known:counts['references_to_absent_base_ids']+=1
    if pkg==0x7f:return rid
    counts['resource_ids_relocated']+=1
    return (rid&0xffffff)|(pkg<<24)

def rewrite(msg,pkg,known,pathmap,overlay_offset=0):
    # Source records are debug-only locations; not part of binary ARSC.
    for node in walk(msg):
        name=node.DESCRIPTOR.full_name
        if name=='aapt.pb.Source':
            if node.path_idx:counts['source_debug_indices_cleared']+=1
            node.ClearField('path_idx')
        elif name=='aapt.pb.Reference':
            node.id=remap(node.id,pkg,known)
        elif name=='aapt.pb.XmlAttribute':
            node.resource_id=remap(node.resource_id,pkg,known)
        elif name=='aapt.pb.StagedId':
            node.staged_id=remap(node.staged_id,pkg,known)
        elif name=='aapt.pb.OverlayableItem':
            node.overlayable_idx+=overlay_offset
        elif name=='aapt.pb.FileReference':
            old=node.path
            if old not in pathmap:raise ValueError('Missing file reference: '+old)
            node.path=pathmap[old]
            if node.path!=old:counts['file_references_relocated']+=1

with zipfile.ZipFile(out/'merged-resources.proto.apk','w',zipfile.ZIP_DEFLATED,allowZip64=True) as result:
    for module,name,pkg,expected,prefix in specs:
        with zipfile.ZipFile(src/(name+'.proto.apk')) as z:
            table=pb.ResourceTable.FromString(z.read('resources.pb'))
            known=entries(table)
            assert len(known)==expected and all(x>>24==0x7f for x in known), (module,len(known))
            assert len(table.package)==1,(module,'unexpected package count')
            allnames={i.filename for i in z.infolist() if not i.is_dir()}
            refs={}
            for node in walk(table):
                if node.DESCRIPTOR.full_name=='aapt.pb.FileReference':
                    refs.setdefault(node.path,set()).add(node.type)
            paths={n for n in allnames if n.startswith('res/')}|set(refs)
            assert paths<=allnames,(module,sorted(paths-allnames)[:10])
            pathmap={p:newpath(p,prefix) for p in paths}
            assert len(set(pathmap.values()))==len(pathmap)
            for p in sorted(paths):
                target=pathmap[p]
                assert target not in files, (module,target)
                data=z.read(p)
                if 3 in refs.get(p,set()):
                    xml=pb.XmlNode.FromString(data)
                    assert xml.HasField('element'),(module,p,'invalid proto XML')
                    rewrite(xml,pkg,known,pathmap)
                    data=xml.SerializeToString()
                    counts['compiled_xml_relinked']+=1
                result.writestr(target,data)
                files[target]=hashlib.sha256(data).hexdigest()
            table.package[0].package_id.id=pkg
            rewrite(table,pkg,known,pathmap,len(merged.overlayable))
            current=entries(table)
            assert len(current)==expected and not id_map&current
            id_map|=current
            merged.package.extend(table.package)
            merged.overlayable.extend(table.overlayable)
            for tool in table.tool_fingerprint:
                if tool not in merged.tool_fingerprint:merged.tool_fingerprint.add().CopyFrom(tool)
            for ref in table.dynamic_ref_table:
                key=ref.package_id.id
                previous=dynamic.get(key)
                if previous is not None and previous!=ref.package_name:
                    raise ValueError('Conflicting dynamic reference package mapping: '+str(key))
                if previous is None:
                    dynamic[key]=ref.package_name
                    merged.dynamic_ref_table.add().CopyFrom(ref)
            manifest=z.read('AndroidManifest.xml')
            (out/(module+'.original-manifest.pb')).write_bytes(manifest)
            if module=='tradingview':
                # Converter requires a manifest. Keep original unchanged solely for resource intermediate.
                result.writestr('AndroidManifest.xml',manifest)
            report.append({'module':module,'package_id':hex(pkg),'entries':len(current),'resource_files':len(paths),'file_refs':len(refs)})
            print('RESOURCE_PACKAGE_MERGED',json.dumps(report[-1]),flush=True)
    assert len(id_map)==30727
    result.writestr('resources.pb',merged.SerializeToString())
summary={'modules':report,'merged_entries':len(id_map),'merged_files':len(files),'counts':dict(counts),'resource_table_merged':True,'manifest_merged':False,'apk_built':False}
(out/'merge-report.json').write_text(json.dumps(summary,indent=2))
(out/'resource-ids.json').write_text(json.dumps(sorted(id_map)))
print('RESOURCE_PROTO_TABLE_MERGED',json.dumps(summary),flush=True)
