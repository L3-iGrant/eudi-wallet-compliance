# ETSI plug-tests batch runner

Validates every token under `<BASE_DIR>/<ORG>/<DAY_DIR>/` through the
iGrant.io engine and emits one
`<OUTPUT_BASE>/output/<DAY_DIR>/<ORG>.zip` per organisation, containing
the `Verification_of_<ORG>_<stem>.xml` reports.

By default `<OUTPUT_BASE>` is the **parent of `<BASE_DIR>`**, so for a
typical layout `etsi-eaa-plugtests/Token-Files/` the zips land at
`etsi-eaa-plugtests/output/<DAY_DIR>/` (alongside `Token-Files/`, not
inside it).

## Usage

```bash
# default: $PWD as base, today's date as <D>-Mmm, output one level up
pnpm --filter @iwc/etsi-plugtests run plugtests

# explicit base + day
pnpm --filter @iwc/etsi-plugtests run plugtests \
  /path/to/Token-Files 21-May

# explicit base + day + output base (zips go to <output_base>/output/<day>/)
pnpm --filter @iwc/etsi-plugtests run plugtests \
  /path/to/Token-Files 21-May /custom/output/base

# or via env vars
BASE_DIR=/path/to/Token-Files DAY_DIR=21-May OUTPUT_DIR=/custom/base \
  pnpm --filter @iwc/etsi-plugtests run plugtests

# or directly with tsx
tsx tools/etsi-plugtests/src/run.ts /path/to/Token-Files 21-May
```

## What it does

For each org folder under `BASE_DIR` (sorted, excluding `output/`):
1. Look for `<ORG>/<DAY_DIR>/`. Skip if absent.
2. For every `.json` / `.cbor` token in that folder, infer profile and
   tier from the filename (`SJV-*` → SD-JWT VC, `MDL-*`/`MDOC-*` → mdoc;
   `*-QEAA-*` → qeaa, `*-PuBEAA-*` → pub-eaa, else ordinary).
3. Run `runAssessment()` from `@iwc/engine`.
4. Emit a `Verification_of_<ORG>_<stem>.xml` containing
   `<VerifiedAt>` / `<Hash>` / `<Summary>` and a `<Findings>` block with
   each fail and warning linked to its public control page on
   `https://eudi-wallet-compliance.igrant.io/...`.
5. Zip the org's XMLs into `<BASE_DIR>/output/<DAY_DIR>/<ORG>.zip`.

The runtime status-list resolver (controls `EAA-5.2.10.2-01` for
SD-JWT VC, `EAA-6.2.10.2-01` for mdoc) is excluded from the summary and
findings because network reachability of the issuer's test endpoints is
not the artefact under test. Outbound HTTP is globally blocked at start
of run so a missing endpoint never hangs the batch.

## Filename conventions recognised

| Pattern                          | Profile     | Tier      |
|----------------------------------|-------------|-----------|
| `SJV-EAA-<N>.json`               | sd-jwt-vc   | ordinary  |
| `SJV-EAAN-<N>.json`              | sd-jwt-vc   | ordinary  |
| `SJV-QEAA-<N>.json`              | sd-jwt-vc   | qeaa      |
| `SJV-QEAAN-<N>.json`             | sd-jwt-vc   | qeaa      |
| `SJV-PuBEAA-<N>.json`            | sd-jwt-vc   | pub-eaa   |
| `SJV-PuBEAAN-<N>.json`           | sd-jwt-vc   | pub-eaa   |
| `MDL-EAA-<N>.cbor`               | mdoc        | ordinary  |
| `MDOC-EAA-<N>.cbor`              | mdoc        | ordinary  |
| `MDOC-QEAA-<N>.cbor`             | mdoc        | qeaa      |
| `MDOC-PuBEAA-<N>.cbor`           | mdoc        | pub-eaa   |
| `PID-SJV-<N>.json`               | sd-jwt-vc   | ordinary  |
| `PID-MDOC-<N>.cbor`              | mdoc        | ordinary  |

The mdoc loader accepts raw CBOR bytes as well as base64 and
base64url-encoded CBOR text (e.g. NAMIR's `.cbor` files).
