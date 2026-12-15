#!/usr/bin/env python3
"""Read-only audit: diagnose the v7 email/SMS argument mismatch. No network calls or APK changes."""
import argparse
import hashlib
import json
import re
import subprocess
import tempfile
import zipfile
from pathlib import Path

TARGETS = {
    'classes5.dex': ['com/bytedance/edu/tutor/account/AccountServiceImpl'],
    'classes6.dex': ['com/bytedance/edu/tutor/login/viewmodel/LoginViewModel'],
    'classes9.dex': ['rp0/a', 'cp0/c'],
    'classes12.dex': ['EmailTrialUi', 'EmailAccountBridge', 'AccountConfirmationFlow'],
}

def method(smali, name):
    match = re.search(r'^\.method[^\n]*\b' + re.escape(name) + r'\([^\n]*\n.*?^\.end method', smali, flags=re.M | re.S)
    if not match:
        raise ValueError(f'Method not found: {name}')
    return match.group()

def has_string(text, value):
    return bool(re.search(r'const-string(?:/jumbo)?\s+\w+,\s+' + re.escape(json.dumps(value)), text))

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('apk', type=Path)
    ap.add_argument('--baksmali-classpath', required=True, help='Baksmali plus its dependencies, e.g. /path/to/smali/*')
    ap.add_argument('--v5-source-zip', type=Path)
    args = ap.parse_args()
    checks = {}
    with tempfile.TemporaryDirectory() as temp, zipfile.ZipFile(args.apk) as archive:
        root = Path(temp)
        sources = {}
        for dex, names in TARGETS.items():
            archive.extract(dex, root)
            out = root / dex.removesuffix('.dex')
            subprocess.run(['java', '-cp', args.baksmali_classpath, 'org.jf.baksmali.Main', 'disassemble', str(root / dex), '--classes', ','.join('L' + n + ';' for n in names), '-o', str(out)], check=True, stdout=subprocess.DEVNULL)
            for n in names:
                sources[n] = (out / (n + '.smali')).read_text()
        orig = method(sources[TARGETS['classes5.dex'][0]], 'quickLoginWithCode')
        vm = method(sources[TARGETS['classes6.dex'][0]], 'y2')
        local = method(sources['AccountConfirmationFlow'], 'submitEmail')
        ui = method(sources['EmailTrialUi'], 'lambda$dialog$10')
        bridge = method(sources['EmailAccountBridge'], 'start')
        checks['original_service_expects_mobile_and_code'] = has_string(orig, 'mobile') and has_string(orig, 'code')
        checks['original_viewmodel_expects_phoneNumber'] = has_string(vm, 'phoneNumber') and '->quickLoginWithCode(' in vm
        checks['account_request_uses_mobile_and_code'] = has_string(method(sources['rp0/a'], 'D'), 'mobile') and has_string(method(sources['rp0/a'], 'D'), 'code')
        checks['account_route_is_sms_login'] = has_string(sources['cp0/c'], '/passport/mobile/sms_login/')
        checks['email_otp_checked_locally'] = 'Ljava/security/MessageDigest;->isEqual(' in local and '->OVERSEAS_EMAIL:' in local
        checks['email_ui_forwards_same_input_values'] = '->submitEmail(Ljava/lang/String;Ljava/lang/String;)' in ui and bool(re.search(r'invoke-virtual \{v0, v1, v10, v11, v2\}, LEmailAccountBridge;->start\(', ui)) and bool(re.search(r'invoke-virtual \{v0, v10, v11\}, LAccountConfirmationFlow;->submitEmail\(', ui))
        checks['email_bridge_calls_original_sms_method'] = has_string(bridge, 'quickLoginWithCode') and 'Ljava/lang/reflect/Method;->invoke(' in bridge
    if args.v5_source_zip:
        with zipfile.ZipFile(args.v5_source_zip) as z:
            code = z.read('src/EmailAccountBridge.java').decode()
            tests = z.read('tests/BridgeTest.java').decode()
            checks['v5_source_passes_email_and_local_code'] = 'submit.invoke(service, email, code, proxy)' in code
            checks['v5_success_test_is_simulated'] = 'callback.onSuccess()' in tests and 'mock contract tests, not live login tests' in tests
    report = {'sha256': hashlib.file_digest(args.apk.open('rb'), 'sha256').hexdigest(), 'checks': checks, 'expected_mismatch_detected': all(checks.values()), 'live_login_verified': False, 'apk_modified': False, 'network_requests_sent': False}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if all(checks.values()) else 1

if __name__ == '__main__':
    raise SystemExit(main())
