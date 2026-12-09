import type { CheckFunction } from '../registry';
import CONTROL_IDS from './cb-ades-controls.json';

/**
 * The CB-AdES controls that the validation service (services/cb-ades)
 * checks. The list is cb_ades.conformance.CONTROLS; a test of the service
 * keeps the two equal.
 */
export const CB_ADES_CONTROL_IDS: readonly string[] = CONTROL_IDS;

/** A check whose verdict is the finding of the CB-AdES validation service. */
export function serviceCheck(controlId: string): CheckFunction {
  return async (evidence, _scope, extras) => {
    if (evidence.kind !== 'cb-ades') {
      return {
        controlId,
        status: 'na',
        evidenceRef: '',
        notes: 'Check applies to CB-AdES signatures only.',
      };
    }
    const finding = extras.cbAdesValidation?.controls.find((c) => c.id === controlId);
    if (!finding) {
      return {
        controlId,
        status: 'na',
        evidenceRef: '',
        notes: 'The CB-AdES validation service gave no result for this control.',
      };
    }
    return {
      controlId,
      status: finding.status,
      evidenceRef: 'cb-ades-signature',
      notes: finding.note,
    };
  };
}
