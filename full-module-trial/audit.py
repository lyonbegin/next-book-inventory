"""Inventory all original modules before component relocation; never prune payloads."""
import argparse, io, json, zipfile, hashlib
from pathlib import Path
from loguru import logger
logger.remove()
from androguard.core.apk import APK
from androguard.core.dex import DEX

def audit(path):
    raw = path.read_bytes()
    with zipfile.ZipFile(io.BytesIO(raw)) as outer:
        parts = [(n, outer.read(n)) for n in outer.namelist() if n.endswith('.apk')] if path.suffix == '.xapk' else [(path.name, raw)]
    result = {'input': path.name, 'sha256': hashlib.sha256(raw).hexdigest(), 'parts': []}
    for name, data in parts:
        apk = APK(data, raw=True)
        classes = set()
        for dex in apk.get_all_dex():
            classes.update(c.get_name()[1:-1].replace('/', '.') for c in DEX(dex).get_classes())
        groups = {k: getattr(apk, 'get_' + k)() for k in ('activities', 'services', 'receivers', 'providers')}
        app = apk.get_attribute_value('application', 'name')
        result['parts'].append({'name': name, 'package': apk.get_package(), 'application': app,
            'launcher': apk.get_main_activity(), 'components': groups, 'class_count': len(classes),
            'application_in_dex': app in classes,
            'components_absent_from_part_dex': {k: [n for n in v if n not in classes] for k,v in groups.items()},
            'native_libraries': [n for n in apk.get_files() if n.startswith('lib/')],
            'sha256': hashlib.sha256(data).hexdigest()})
    return result

if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('inputs', type=Path, nargs='+')
    args = p.parse_args()
    reports = []
    for path in args.inputs:
        print('AUDIT_BEGIN', path.name, flush=True)
        reports.append(audit(path))
        print('AUDIT_COMPLETE', path.name, flush=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(reports, ensure_ascii=False, indent=2))
