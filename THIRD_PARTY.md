# Reference and third-party components

## OhMyKeymint UI derivation

Source: https://github.com/ITxiao6666/OhMyKeymint
Reference commit: a6afaa59d277e709c511126c62a59f736fb1f632
Upstream project: https://github.com/qwq233/OhMyKeymint
Copyright (C) 2025, 2026 James Clef <qwq233@qwq2333.top> and contributors.

OP Unlocker is an independent derivative of the UI appearance/settings portion,
modified 2026-11-27. The authors do not endorse or assume responsibility for it.
Copied and modified code: `src/webui/src/appearance.ts`, `i18n.ts`, UI-only
`SettingsView.vue` and filtered UI strings under `src/webui/public/locales/`.
Changes: independent storage/CSS keys; settings separated from KeyMint-specific
operations; a smaller layout and native scale input; local source/license links;
per-language XML catalogs converted to independently replaceable JSON dictionaries,
validated runtime loading and English fallback.
The complete corresponding modified source is included in every built module
as `webroot/corresponding-source.zip`.
It retains original readable code/catalogs and build recipes, excluding duplicate
compiled executables/shared libraries already present in the module runtime.

The retained General License Agreement v4 and Oh My Keymint License apply to
these derivative portions. See `licenses/OhMyKeymint-GLA.md` and
`licenses/OhMyKeymint-License.txt`. The original notice is preserved verbatim in
`licenses/OhMyKeymint-NOTICE.txt`. This work does not include OMK native code,
key material, attestation, spoofing, PIF or device-identity operations.

## WebUI dependencies

- miuix-vue 0.1.1, https://github.com/YuKongA/miuix-vue, Apache-2.0.
- Material Color Utilities 0.4.0, https://github.com/material-foundation/material-color-utilities,
  Google LLC, Apache-2.0.
- The reference's Monet role mapping derives from compose-miuix-ui contributors,
  Copyright 2025, Apache-2.0:
  https://github.com/compose-miuix-ui/miuix/blob/26b37993ce6073ac7cab9b986ab57352c126dc81/miuix-ui/src/commonMain/kotlin/top/yukonga/miuix/kmp/theme/MonetMapping.kt
- Vue, motion-v and their bundled runtime dependencies retain their own notices.
  Copied dependency license files are under `licenses/npm/`; exact versions and
  integrity hashes are in `src/webui/package-lock.json`.
- kernelsu-alt 3.1.2, https://github.com/KOWX712/kernelsu-alt; its published bridge
  is derived from KernelSU, is Apache-2.0, and retains its upstream source attribution.

## DTBO tools

`src/module/bin/fdtget`, `fdtput` and `mkdtimg` are freshly built from pinned AOSP
source subsets under `src/native/`. See `src/native/UPSTREAM.md` for exact
commits and URLs. `build_native.py` supplies the build recipe, using NDK
29.0.14206865, static ARM64 Android API 31 output. These replace the inherited
module's opaque tools; all required tool/library source is included in the
corresponding-source ZIP. Status checks invoke read operations only. fdtput runs only inside explicit patch jobs.
No BusyBox binary is included; shell utilities come from the KernelSU environment.

- fdtget/fdtput / Android external/dtc 1.7.0: GPL-2.0-or-later. Tool source and copyright
  notices retained under src/native/dtc; GPL text also in licenses/GPL-2.0.txt.
- libfdt: GPL-2.0-or-later OR BSD-2-Clause. Included under BSD-2-Clause when linked
  into the Apache-licensed mkdtimg. Original source notices remain intact.
- mkdtimg / Android system/libufdt: Apache-2.0. AOSP notices and Apache license
  retained in licenses and the unmodified native source subset.

Tool identity hashes are recorded in the build's SHA256SUMS.json. Host-built
variants exercise real DTBO/DTB formats; Android native execution remains a
separate device qualification step.

## JSON device-profile runtime

`src/module/bin/jq` is jq 1.8.1 with bundled Oniguruma, rebuilt as a static ARM64
Android API 31 executable using NDK 30.0.16248370. It has no dynamic interpreter
or shared-library dependency. Upstream release source:
https://github.com/jqlang/jq/releases/download/jq-1.8.1/jq-1.8.1.tar.gz
Source SHA-256: `2be64e7129cecb11d5906290eba10af694fb9e3e7f9fc208a311dc33ca837eb0`.
Build recipe: `build_jq.py`; all downloads and compilation stay under user `$TMP`.
The script pins/verifies the source archive and copies its original notices into
`licenses/jq-COPYING.txt` and `licenses/oniguruma-COPYING.txt`. jq uses the MIT
license with retained component notices; Oniguruma uses its retained BSD-style
license. No jq source changes. Final binary SHA-256 is in each
package manifest. Host fixtures use host jq; Android runtime remains unverified
for this build until a ready device can execute it.

## ABL inspection

`src/native/abl/inspect.c` is first-party, source-built with the same NDK recipe.
It supports the explicitly bounded Qualcomm v7 ELF32 ABL layout observed in the
read-only local comparison, plus bounded ELF64 XBL configuration inspection for
informational ARV display. It extracts authenticated regions, bounded numeric layout data and DER objects;
OpenSSL performs hashing and embedded-chain/signature verification. It does not
read/modify fuses or establish hardware trust. Parsed per-image layout and embedded
certificate fields are surfaced in the three-tab ABL WebUI. OEM metadata 3.0 image
ARV decoding was cross-checked against official Qualcomm Sectools 1.50.0 inspection;
the proprietary tool is not bundled. Unknown versions remain not decoded. XBL
configuration ARV never participates in the ABL version guard. No firmware images are distributed.
Host tests generate synthetic P-384 signed fixtures using Python cryptography.

## Inherited AVB signing runtime

`src/module/scripts/dtbo-patch.sh` adapts
`../charge_modules/oppad3-charge-dtbo-patcher/action.sh`; the shared DTBO helpers
have the same origin. The metadata-preserving repack, slot guards, job runner and
WebUI entry point were added for OP Unlocker. The test fixture model also derives
from that module's host checks. The original module remains unchanged.

`src/module/prebuilt_tools/` was copied byte-for-byte from that local charging
module: opaque ARM64 `avbtool` launcher, accompanying `avbtool.py`, Python 3.12
runtime/extensions, OpenSSL 3.5.2, supporting libraries, and public test RSA key.
The archive manifest records exact file identities. These inherited binary builds
have no pinned build recipe here; do not treat this provenance as a binary audit
or device qualification. Static OpenSSL archives and pkg-config metadata remain
in the local inherited tree but are excluded from release/source ZIPs; runtime
loading does not use them and they are not used to compile the new tools. ABL inspection uses the existing
OpenSSL executable for internal signature/chain checks, with the same provenance
limitations; its verification behavior has separate read-only device evidence.

- avbtool.py: Android Open Source Project, Copyright 2016, MIT-style permission
  notice retained at the top of that source file.
  https://android.googlesource.com/platform/external/avb/
- CPython 3.12: Python Software Foundation license and included component notices,
  retained in `licenses/Python-3.12-LICENSE.txt`.
  https://github.com/python/cpython/tree/3.12
- OpenSSL 3.5.2: Apache-2.0, Copyright The OpenSSL Project Authors and contributors.
  Retained notice in `licenses/OpenSSL-3.5.2-LICENSE.txt`.
  https://github.com/openssl/openssl/tree/openssl-3.5.2

The test key is public material for signing candidate image integrity; it is not
an OEM signing credential. No KeyMint/attestation key material is included.
