import type { ParsedEvidence } from '@iwc/shared';
import type { AssessmentScope, Verdict } from '../types';
import type { CheckExtras } from '../registry';
import { collectAllSdDigests, countPropertyDisclosures } from './_sd-digests';

const CONTROL_ID = 'EAA-5.4.1.3-01';
const EVIDENCE_REF = 'eaa-payload';

/**
 * EAA-5.4.1.3-01: A SD-JWT VC EAA shall contain one disclosure for each
 * selectively-disclosable attested attribute.
 *
 * Structural interpretation: every object-property disclosure attached
 * to the compact form must correspond to an entry in SOME `_sd` digest
 * array. Per IETF SD-JWT VC §5.2.4.1 those `_sd` arrays may live at the
 * top of the payload, nested inside any sub-object of the payload, or
 * (recursive disclosure) nested inside the VALUE of another disclosure.
 * Counts must match overall.
 *
 * Array-element disclosures (2-element decoded arrays) are not counted
 * here; the IETF SD-JWT counting rule is loose for them.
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
  const { count: sdDigestCount, paths } = collectAllSdDigests(payload, disclosures);
  if (disclosures.length === 0 && sdDigestCount === 0) {
    return {
      controlId: CONTROL_ID,
      status: 'na',
      evidenceRef: EVIDENCE_REF,
      notes: 'No disclosures and no _sd digests; rule applies only when SD is exercised.',
    };
  }
  const propertyDisclosureCount = countPropertyDisclosures(disclosures);
  if (propertyDisclosureCount === sdDigestCount) {
    return {
      controlId: CONTROL_ID,
      status: 'pass',
      evidenceRef: EVIDENCE_REF,
      notes:
        `${propertyDisclosureCount} object-property disclosure(s) match ${sdDigestCount} _sd digest(s) across ${paths.length} _sd array(s) (${paths.join(', ') || '<root>'}).`,
    };
  }
  return {
    controlId: CONTROL_ID,
    status: 'warn',
    evidenceRef: EVIDENCE_REF,
    notes:
      `${propertyDisclosureCount} object-property disclosure(s) but ${sdDigestCount} _sd digest(s) across ${paths.length} _sd array(s) (${paths.join(', ') || '<root>'}); counts do not match. Verify each disclosure has a matching digest. Recursive (nested-in-disclosure) _sd arrays are counted.`,
  };
}

export const controlId = CONTROL_ID;
