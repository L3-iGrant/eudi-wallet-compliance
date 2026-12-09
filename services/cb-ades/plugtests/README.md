# CB-AdES Plugtests 2026

Tools for the ETSI CB-AdES Plugtests (26 October to 15 December 2026, https://signature-plugtests.etsi.org): `generate` makes IGRANT's 34 test case signatures, `report` writes our verification reports on the other participants' signatures, `augment` raises their signatures to higher levels for the augmentation tests. They use the library and are not part of it.

## How to use it

```bash
uv run python -m plugtests.generate --pki plugtests/secrets-pki   # out/IGRANT.zip, for the portal
uv run python -m plugtests.report plugtests/portal                # out/reports/*.xml
uv run python -m plugtests.augment plugtests/portal --pki plugtests/secrets-pki   # out/IGRANT-aug.zip
```

`generate` also takes `--local` (a throwaway PKI) or `--secrets FILE` (InfoCert P12 files and TSA account, see `material.py`). Each file is verified before it is written.

## Not in git

| Path | What | Where it comes from |
| --- | --- | --- |
| `secrets-pki/` | Keys and certificates of iGrant's test PKI | Made by the first `--pki` run. Hand over securely; a new root must be published again |
| `secrets-pki/public/` | Root, signer, TSA and attribute authority certificates, and the CRL | Published in the forum; root and CRL also at https://eudi-wallet-compliance.igrant.io/cb-ades/plugtests-2026/ |
| `data/Data/` | The portal's Data folder (payload, policy, InfoCert certificates) | Portal, File Explorer, Download Data |
| `data/public-*` | sigD1.pdf, sigD2.pdf, signature_creation_policy.der | https://signature-plugtests.etsi.org/api/public/ |
| `data/roots/` | Public roots some participants chain to (LuxTrust, PostSignum, Belgium Root CA6, DigiCert, Sectigo) | Their CAs' websites |
| `portal/` | All participants' files, unpacked | Portal, File Explorer, Download All |

## Reporting choices

| Case | Verdict |
| --- | --- |
| arcTst over the byte string wrapped input (the reading before 6 November) | arcTst ignored, validated at the level below, with a note |
| Signing certificate expired before the time-stamp | INDETERMINATE OUT_OF_BOUNDS_NOT_REVOKED |
| Revoked, no proof of existence before the revocation | INDETERMINATE REVOKED_NO_POE |
| x5t matches no certificate | INDETERMINATE NO_SIGNING_CERTIFICATE_FOUND |
| Policy digest wrong (the earlier 473 byte policy document is accepted) | INDETERMINATE POLICY_PROCESSING_ERROR |
| sigTst imprint wrong | INVALID HASH_FAILURE |

CB-B-LTA-5 has no srCms, following the organisers' decision in forum topic #23; the test case text has not been updated yet.

Maintained by iGrant.io.
