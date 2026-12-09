import { readFile } from 'node:fs/promises';
import { describe, it, expect } from 'vitest';
import { loadAllControls } from '@iwc/controls';
import { runAssessment } from '../../src';
import { CB_ADES_CONTROL_IDS } from '../../src/checks/cb-ades';
import type { AssessmentScope, CbAdesValidation } from '../../src/types';

const scope: AssessmentScope = {
  module: 'cb-ades',
  profile: ['cb-ades'],
  role: ['signer', 'verifier'],
  tier: 'ordinary',
};

const validation: CbAdesValidation = {
  indication: 'INVALID',
  subindications: ['FORMAT_FAILURE'],
  notes: ['REASON: The unprotected header contains members other than uHeaders'],
  level: null,
  signers: 1,
  controls: [
    { id: 'CB-AdES-4.4-01', status: 'fail', note: 'The unprotected header has kid' },
    { id: 'CB-AdES-5.1.2-01', status: 'pass', note: 'alg -7 is in the protected header' },
  ],
  tool: 'test',
};

async function signature(): Promise<string> {
  const bytes = await readFile(new URL('./__fixtures__/cb-ades/b-b.cbor', import.meta.url));
  return bytes.toString('base64');
}

describe('CB-AdES checks from the validation service', () => {
  it('every service control is in the catalogue', async () => {
    const ids = new Set((await loadAllControls()).map((c) => c.id));
    expect(CB_ADES_CONTROL_IDS.filter((id) => !ids.has(id))).toEqual([]);
  });

  it('copies the findings and the overall result into the report', async () => {
    const result = await runAssessment(
      await loadAllControls(),
      { eaaPayload: await signature(), cbAdesValidation: validation },
      scope,
    );
    const verdicts = new Map(result.verdicts.map((v) => [v.controlId, v]));
    expect(verdicts.get('CB-AdES-4.4-01')).toMatchObject({ status: 'fail', notes: 'The unprotected header has kid' });
    expect(verdicts.get('CB-AdES-5.1.2-01')?.status).toBe('pass');
    expect(verdicts.get('CB-AdES-6.3-23')).toMatchObject({ status: 'na' });
    expect(result.validation).toMatchObject({ indication: 'INVALID', subindications: ['FORMAT_FAILURE'] });
    expect(result.validation).not.toHaveProperty('controls', expect.anything());
    expect(result.evidenceRefs).toEqual(['eaaPayload']);
  });

  it('gives na for every control without a service result', async () => {
    const result = await runAssessment(await loadAllControls(), { eaaPayload: await signature() }, scope);
    const service = result.verdicts.filter((v) => CB_ADES_CONTROL_IDS.includes(v.controlId));
    expect(service.length).toBe(CB_ADES_CONTROL_IDS.length);
    expect(service.every((v) => v.status === 'na')).toBe(true);
    expect(result.validation).toBeUndefined();
  });
});
