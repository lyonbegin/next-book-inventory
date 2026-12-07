# Original input audit — Pulda / Qanda
Source: conversation attachments Pulda(1).zip and Qanda(1).zip; raw ZIP and each of seven APK SHA-256 values were independently re-read and matched inventory.py. No local compilation or installation was performed.

## Original ownership
| App | ZIP bytes | APK parts | DEX | Class definitions | Native files | Service files |
|---|---:|---:|---:|---:|---:|---:|
| Pulda | 303775641 | 4 | 2 | 8386 | 8 | 2 |
| Qanda | 51177730 | 3 | 6 | 59242 | 47 | 8 |

397 common class names. Common path count: res 567, assets 2, lib 1. Different ZIP CRC sets: res 451, assets 2. Shared lib/arm64-v8a/libdatastore_shared_counter.so has identical SHA-256. Both source sets contain arm64-v8a only. Do not assume x86_64 translation compatibility.

## Service ownership preflight (DEX static analysis)
All 10 original registration names and 13 listed providers resolve to class definitions in their own source app, and each provider's original class hierarchy is assignable to the registered service type. All providers are public concrete classes. 12 have a public no-argument constructor; Pulda w8.a does not. That is an observed constructor property, not proof of an original runtime error; actual loading call path and original startup must be checked. Preserve original files unchanged; do not add a guessed registration or constructor. Both original source service tables must remain loader-local.

Pulda: w8.a -> w8.a; w8.b -> w8.b.
Qanda: ai -> ai; e06 -> er4; i53 -> y83,dx2,yl4; io.jsonwebtoken.CompressionCodec -> DeflateCompressionCodec,GzipCompressionCodec; io.jsonwebtoken.io.Deserializer -> OrgJsonDeserializer; io.jsonwebtoken.io.Serializer -> OrgJsonSerializer; mm0 -> kotlin.reflect.jvm.internal.impl.serialization.deserialization.builtins.a; vo1 -> ci.

## Gates
- Source hashes and class ownership: PASS (attachment inspection).
- Service presence and static hierarchy: PASS within this scope; call path/constructor/runtime gate remains OPEN.
- Original split installation, actual isolated original class loading, Activity/Resources/Context, Application/provider startup, JNI, storage, original screen and function tests: NOT RUN.
- Workflow #47935699515 requires exact private source ZIPs at its input release. No original transfer success or final APK is claimed.
- Existing compiled relocated DEX remains preserved; this original-byte track does not use those rewritten DEX files.
