import { describe, it, expect, vi, beforeEach } from 'vitest';
import type { AssessmentResult, AssessmentScope, Evidence } from '@iwc/engine';

const runAssessmentMock = vi.fn();
const saveReportMock = vi.fn();
const loadAllControlsSyncMock = vi.fn(() => []);

vi.mock('@iwc/engine', () => ({
  runAssessment: runAssessmentMock,
}));

vi.mock('@iwc/controls/sync', () => ({
  loadAllControlsSync: loadAllControlsSyncMock,
}));

vi.mock('../../../lib/storage', () => ({
  reportStore: { saveReport: saveReportMock },
}));

const SCOPE: AssessmentScope = {
  module: 'eaa-conformance',
  profile: ['sd-jwt-vc'],
  role: ['issuer'],
  tier: 'ordinary',
};

const EVIDENCE: Evidence = { eaaPayload: 'header.payload.sig~' };

function makeResult(reportId: string, tenantId = 'public-default'): AssessmentResult {
  return {
    reportId,
    tenantId,
    scope: SCOPE,
    evidenceRefs: ['eaaPayload'],
    verdicts: [],
    summary: { pass: 0, fail: 0, warn: 0, na: 0 },
    gapAnalysis: {
      canBeQeaa: false,
      missingForQeaa: [],
      canBePubEaa: false,
      missingForPubEaa: [],
    },
    createdAt: '2026-05-01T00:00:00.000Z',
  };
}

beforeEach(() => {
  runAssessmentMock.mockReset();
  saveReportMock.mockReset();
  loadAllControlsSyncMock.mockReset();
  loadAllControlsSyncMock.mockReturnValue([]);
});

describe('runAssessmentAction', () => {
  it('passes scope, evidence, and tenantId to the engine', async () => {
    runAssessmentMock.mockResolvedValueOnce(makeResult('r-1'));
    saveReportMock.mockResolvedValueOnce(undefined);
    const { runAssessmentAction } = await import('../run-assessment');

    await runAssessmentAction(SCOPE, EVIDENCE);

    expect(runAssessmentMock).toHaveBeenCalledTimes(1);
    const [controls, evidence, scope, options] = runAssessmentMock.mock.calls[0];
    expect(controls).toEqual([]);
    expect(evidence).toBe(EVIDENCE);
    expect(scope).toBe(SCOPE);
    expect(options).toEqual({ tenantId: 'public-default' });
  });

  it('persists the result to the report store under the resolved tenant', async () => {
    const result = makeResult('r-2');
    runAssessmentMock.mockResolvedValueOnce(result);
    saveReportMock.mockResolvedValueOnce(undefined);
    const { runAssessmentAction } = await import('../run-assessment');

    await runAssessmentAction(SCOPE, EVIDENCE);

    expect(saveReportMock).toHaveBeenCalledTimes(1);
    expect(saveReportMock).toHaveBeenCalledWith('public-default', null, result);
  });

  it('returns the reportId so the caller can navigate to the report', async () => {
    runAssessmentMock.mockResolvedValueOnce(makeResult('r-3'));
    saveReportMock.mockResolvedValueOnce(undefined);
    const { runAssessmentAction } = await import('../run-assessment');

    const out = await runAssessmentAction(SCOPE, EVIDENCE);

    expect(out).toEqual({ reportId: 'r-3' });
  });

  it('sends a CB-AdES signature to the validation service and passes the result to the engine', async () => {
    const validation = { indication: 'VALID', subindications: [], notes: [], level: 'B-B', signers: 1, controls: [], tool: 'cb-ades' };
    const fetchMock = vi.fn().mockResolvedValueOnce(new Response(JSON.stringify(validation), { status: 200 }));
    vi.stubGlobal('fetch', fetchMock);
    runAssessmentMock.mockResolvedValueOnce(makeResult('r-4'));
    const { runAssessmentAction } = await import('../run-assessment');
    const scope: AssessmentScope = { ...SCOPE, module: 'cb-ades', profile: ['cb-ades'], role: ['signer'] };

    await runAssessmentAction(scope, { eaaPayload: '0oRD', issuerCert: 'PEM' });

    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe('/api/cb-ades/verify');
    expect(JSON.parse(init.body)).toEqual({ signature: '0oRD', trust_anchors: ['PEM'], certificates: [], documents: [] });
    expect(runAssessmentMock.mock.calls[0][1].cbAdesValidation).toEqual(validation);
    vi.unstubAllGlobals();
  });

  it('sends the other certificates and the signed documents of a CB-AdES signature', async () => {
    const validation = { indication: 'VALID', subindications: [], notes: [], level: 'B-B', signers: 1, controls: [], tool: 'cb-ades' };
    const fetchMock = vi.fn().mockResolvedValueOnce(new Response(JSON.stringify(validation), { status: 200 }));
    vi.stubGlobal('fetch', fetchMock);
    runAssessmentMock.mockResolvedValueOnce(makeResult('r-5'));
    const { runAssessmentAction } = await import('../run-assessment');
    const scope: AssessmentScope = { ...SCOPE, module: 'cb-ades', profile: ['cb-ades'], role: ['signer'] };
    const documents = [{ name: 'sigD1.pdf', content: 'JVBERi0=' }];

    await runAssessmentAction(scope, { eaaPayload: '0oRD', cbAdesCertificates: 'INTERMEDIATE PEM', cbAdesDocuments: documents });

    const [, init] = fetchMock.mock.calls[0];
    expect(JSON.parse(init.body)).toEqual({ signature: '0oRD', trust_anchors: [], certificates: ['INTERMEDIATE PEM'], documents });
    vi.unstubAllGlobals();
  });

  it('reports the reason when the validation service refuses the signature', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValueOnce(new Response(JSON.stringify({ detail: 'not hex or base64' }), { status: 422 })),
    );
    const { runAssessmentAction } = await import('../run-assessment');
    const scope: AssessmentScope = { ...SCOPE, module: 'cb-ades', profile: ['cb-ades'], role: ['signer'] };

    await expect(runAssessmentAction(scope, { eaaPayload: '??' })).rejects.toThrow(
      'The CB-AdES validation service refused the input: not hex or base64',
    );
    expect(runAssessmentMock).not.toHaveBeenCalled();
    vi.unstubAllGlobals();
  });
});
