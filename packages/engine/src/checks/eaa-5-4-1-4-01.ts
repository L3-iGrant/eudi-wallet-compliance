import type { ParsedEvidence } from '@iwc/shared';
import type { AssessmentScope, Verdict } from '../types';
import type { CheckExtras } from '../registry';
import { collectAllSdDigests, countPropertyDisclosures } from './_sd-digests';

const CONTROL_ID = 'EAA-5.4.1.4-01';
const EVIDENCE_REF = 'eaa-payload';

/**
 * EAA-5.4.1.4-01: A SD-JWT VC EAA containing one or more selectively
 * disclosable attested attributes that are JSON Properties (clause 4.2.1
 * of IETF SD-JWT) shall include the `_sd` component containing their
 * disclosure digests computed as specified in clause 5.2.4.1 of IETF
 * SD-JWT.
 *
 * IETF SD-JWT §5.2.4.1 places each property-disclosure digest in an
 * `_sd` array AT THE SAME LEVEL as the claim it replaces. The `_sd`
 * array can appear at the top of the payload, nested inside any
 * intermediate JSON object, or (recursive disclosure) inside the
 * VALUE of another disclosure (a parent disclosure whose value is an
 * object carrying its own `_sd` array commits to sub-disclosures).
 *
 * Engine rule:
 *   - na   : no object-property disclosures present
 *   - fail : there are property disclosures but no `_sd` digests
 *            anywhere (payload OR inside disclosure values), OR the
 *            cumulative digest count is less than the number of
 *            property disclosures (a property disclosure without a
 *            matching digest is non-conformant)
 *   - pass : the cumulative digest count is >= property disclosure
 *            count (decoy digests, if any, push it strictly higher)
 *
 * Strict digest-by-digest matching (computing the base64url(SHA-256) of
 * each disclosure and asserting presence in some `_sd` array) is a
 * stronger check; we keep the structural one here and leave that
 * verification to the runtime resolver.
 */
export async function check(
  evidence: ParsedEvidence,
  _scope: AssessmentScope,
  _extras: CheckExtras,
): Promise<Verdict> {
  if (evidence.kind !== 'sd-jwt-vc') {
    return {
      controlId: CONTROL_ID,
      status: 'na',
      evidenceRef: '',
      notes: 'Check applies to SD-JWT VC evidence only.',
    };
  }
  const { payload, disclosures } = evidence.parsed;
  const propertyDisclosureCount = countPropertyDisclosures(disclosures);
  if (propertyDisclosureCount === 0) {
    return {
      controlId: CONTROL_ID,
      status: 'na',
      evidenceRef: EVIDENCE_REF,
      notes:
        'No object-property disclosures; rule applies only when JSON properties are selectively disclosed.',
    };
  }

  const { count: digestCount, paths } = collectAllSdDigests(payload, disclosures);
  if (digestCount === 0) {
    return {
      controlId: CONTROL_ID,
      status: 'fail',
      evidenceRef: EVIDENCE_REF,
      notes:
        `${propertyDisclosureCount} object-property disclosure(s) present but no _sd array appears anywhere (top-level, nested in the payload, or nested inside a disclosure value). ` +
        `Each property disclosure digest must appear in an _sd array at the same level as the claim it replaces (IETF SD-JWT VC §5.2.4.1; recursive disclosures may carry the _sd array inside a parent disclosure value).`,
    };
  }
  if (digestCount < propertyDisclosureCount) {
    return {
      controlId: CONTROL_ID,
      status: 'fail',
      evidenceRef: EVIDENCE_REF,
      notes:
        `${propertyDisclosureCount} object-property disclosure(s) present, but only ${digestCount} _sd digest(s) found across the payload and disclosure values (at ${paths.join(', ') || '(none)'}). ` +
        `Each property disclosure digest must appear in an _sd array at the same level as the claim it replaces (IETF SD-JWT VC §5.2.4.1). _sd arrays inside disclosure values (recursive disclosure) are counted.`,
    };
  }
  return {
    controlId: CONTROL_ID,
    status: 'pass',
    evidenceRef: EVIDENCE_REF,
    notes: `${digestCount} _sd digest(s) across ${paths.length} _sd array(s) cover ${propertyDisclosureCount} object-property disclosure(s).`,
  };
}

export const controlId = CONTROL_ID;
