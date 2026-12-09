# cb-ades

A Python library that creates, augments and verifies CB-AdES (CBOR Advanced Electronic Signatures) signatures as specified in ETSI TS 119 152-1 V1.1.1. It covers the four baseline levels (B-B, B-T, B-LT, B-LTA), counter signatures and the references of annex A. Status: experiment, tested at the ETSI CB-AdES Plugtests (December 2026).

## How to use it

```bash
uv sync --all-extras
uv run pytest
uv run cb-ades sign doc.cbor --key key.pem --cert cert.pem --chain ca.pem --level B-LTA --tsa https://freetsa.org/tsr --out doc.cbades
uv run cb-ades verify doc.cbades --trust-root ca.pem
uv run cb-ades inspect doc.cbades
```

```python
import cb_ades
from cb_ades import Signer
from cb_ades.tsa import http_timestamper

signature = cb_ades.sign(payload, Signer(certificate, chain=[ca], private_key=key))
tsa = http_timestamper("https://freetsa.org/tsr")
signature.add_signature_timestamp(tsa(signature.signature_timestamp_input()))   # B-T
result = cb_ades.verify(signature.encode())
result.level, result.signing_certificate
```

`verify` checks structure, signature values and time-stamps. Certificate trust and revocation are in `cb_ades.pki` (extra `pki`, on pyhanko). For a key held elsewhere, use `cb_ades.prepare` and `prepared.finish(signature_value)`.

## Validation service

The CB-AdES module of the portal sends the signature to this service. `POST /verify` takes `{"signature": "<base64 or hex>", "trust_anchors": ["<PEM>"]}`, and optionally `certificates` (PEM, such as intermediate CAs the signature lacks; not trusted by themselves) and `documents` (`[{"name": ..., "content": "<base64>"}]`: the files a sigD references, matched by URI or file name, or the detached payload). It returns the ETSI EN 319 102-1 indication and sub-indications, the level, and one finding for each control id in `cb_ades.conformance.CONTROLS` (the same list as `packages/engine/src/checks/cb-ades-controls.json`). The service keeps no copy of the input.

```bash
uv sync --all-extras
CB_ADES_CORS_ORIGINS=http://localhost:3000 uv run uvicorn cb_ades.service:app --port 8000
# in another shell, from the repository root:
NEXT_PUBLIC_CB_ADES_URL=http://localhost:8000 pnpm --filter @iwc/web dev
```

In production the portal's nginx forwards `/api/cb-ades/` to the service (`deploy/nginx/default.conf.template`). Deployment: `deploy/cb-ades/k8s.yaml` and the `cb-ades` job of `.github/workflows/release.yml`. `CB_ADES_ALLOW_FETCHING=1` fetches missing certificates, CRLs and OCSP responses from the URLs in the signature; use it only with the egress rule of the manifest in force.

The tools for the ETSI CB-AdES Plugtests 2026 are in `plugtests/` (see its README).

## Interpretation choices

| Point | Choice |
| --- | --- |
| arcTst message imprint | The encoded CBOR array, without a byte string wrapper |
| Counter signature of a COSE_Sign1 | Context "CounterSignatureV2", the signature value in other_fields |
| Counter signature of a COSE_Signature or of a counter signature | Context "CounterSignature", the payload is the signature value of the target (RFC 9338 clause 3.3) |
| NotCertifiedItem | Encoded as the CDDL says; the prose form is read too |
| Encoding | Deterministic CBOR; received headers are kept as their bytes |
| Validation time | Now; if the path fails then, the time of the earliest sigTst. A signing certificate issued after that sigTst is not trusted |

Maintained by iGrant.io.
