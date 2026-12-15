# Hippo 5.6.1 original — five-tool read-only verification

## Scope and provenance

- Original APK SHA-256: `cd374725f33a7754c8c840747578c68e743193f59f7f075cfe9bfb8ea3225baa`
- v7 APK SHA-256: `14e806a440f0809c6e79068436ded808caef127cd6e053eaa4cd142591d339c9`
- Original index SQLite: quick_check=ok; 94,727 classes, 635,617 defined methods, 258,857 defined fields, 2,129,026 direct call sites.
- Pinned tool export: [run 49453170031](https://github.com/lyonbegin/next-book-inventory/actions/runs/49453170031), [artifact 16839660954](https://github.com/lyonbegin/next-book-inventory/actions/runs/49453170031/artifacts/16839660954). Exported 53 files verified by SHA-256 and installed locally. No APK or account data was uploaded.

## Execution result

| Tool | Version | Result | Actual local scope |
|---|---|---|---|
| AAPT2 | 2.19-11948202 | completed | Original and v7 binary Manifest dump identical; package/version 5.6.1 unchanged |
| Apktool | 2.12.1 | completed | Original and v7 resource decode; 2,830 XML files each, decoded Manifest identical |
| Androguard | 4.1.3 | completed | All 11 original DEX class/method/field inventory; all 4,272 code-bearing methods in 3 selected namespaces analyzed for CFG |
| JADX | 1.5.3 | completed with warnings | 6 selected original account/login classes decompiled; some warning/error markers, therefore verified against Smali |
| Diffoscope | 259 | difference detected (exit 1) | Local compare of affected original/v7 DEX directories; three changed DEX and two added DEX. Report is not published because it may include proprietary data and sensitive embedded values. |

Baksmali 2.5.2 was additionally run for all classes in original classes2/5/6/9.dex.

## Function and variable coverage

| Namespace | Classes | Methods | Code methods | Fields | Invoke sites | CFG blocks | CFG edges | Register operand mentions | Field accesses |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Account | 156 | 830 | 740 | 277 | 2498 | 2022 | 1750 | 11712 | 1048 |
| Login | 466 | 3148 | 3140 | 1312 | 11803 | 10085 | 9976 | 57918 | 5317 |
| Registration models | 35 | 392 | 392 | 76 | 541 | 972 | 832 | 4230 | 621 |
| Total | 657 | 4370 | 4272 | 1665 | 14842 | 13079 | 12558 | 73860 | 6986 |

CFG errors: 0. Remaining 98 declarations have no code to disassemble; this does not mean unresolved methods. The original index and independently computed Smali/Androguard counts agree for relevant classes, methods, field definitions, call sites, field accesses and conditional branches. Instruction counting itself differs by 7 across the two parsers; no equivalence beyond those reported metrics is asserted.

## Authentication contract findings

- The original app initializes visitor mode separately before authentication.
- Guest UID and registered UID are distinct account-service roles. The post-login code accounts for the possibility that both are equal, but this equality is not itself authentication.
- A successful account-service response is required before the normal authenticated onboarding branch. New-user information is parsed in the account response, and registration-time/grade selection are subsequent profile checks.
- Local email OTP verification in v7 is not equivalent to account-server approval. A guest UID identifies the visitor; it does not substitute for an account authentication credential.
- This audit does not modify APKs, emulate account-server success, create accounts, send network requests, or verify live registration.

## Reproducible CFG audit

```bash
python -m pip install androguard==4.1.3
python tools/hippo/androguard_cfg_audit.py /path/to/original.apk --output cfg_result.json
```

Scope limits: static basic blocks and register operand/field access counts, not complete interprocedural def-use/alias/taint reconstruction, not runtime execution. JADX output covers 6 key classes, not all 657 classes. For full Java source reconstruction, a separate authorized source-based analysis would be necessary.
