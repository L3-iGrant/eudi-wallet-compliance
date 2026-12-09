import { runAssessment } from '@iwc/engine';
import type { AssessmentScope, CbAdesValidation, Evidence } from '@iwc/engine';
import { loadAllControlsSync } from '@iwc/controls/sync';
import { reportStore } from '../../lib/storage';
import { resolveTenant } from '../../lib/tenant';

/** The CB-AdES validation service (services/cb-ades), behind the portal's nginx. */
const CB_ADES_SERVICE = process.env.NEXT_PUBLIC_CB_ADES_URL ?? '/api/cb-ades';

/**
 * Client-side runner for the Self-Assessment.
 *
 * Note: in this codebase the static export precludes Server Actions
 * (`output: 'export'` has no server runtime). The function is therefore
 * a plain async client-side action. The contract matches what a Server
 * Action would expose (scope + evidence in, report id out) so the call
 * site is unchanged the day a server runtime joins the picture.
 *
 * CB-AdES is the exception to "everything stays in the browser": the
 * signature goes to the validation service, which keeps no copy.
 */
export async function runAssessmentAction(
  scope: AssessmentScope,
  evidence: Evidence,
): Promise<{ reportId: string }> {
  const tenantId = resolveTenant();
  const controls = loadAllControlsSync();
  const input =
    scope.module === 'cb-ades' && evidence.eaaPayload
      ? { ...evidence, cbAdesValidation: await validateCbAdes(evidence) }
      : evidence;
  const result = await runAssessment(controls, input, scope, { tenantId });
  await reportStore.saveReport(tenantId, null, result);
  return { reportId: result.reportId };
}

async function validateCbAdes(evidence: Evidence): Promise<CbAdesValidation> {
  let response: Response;
  try {
    response = await fetch(`${CB_ADES_SERVICE}/verify`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        signature: evidence.eaaPayload,
        trust_anchors: evidence.issuerCert ? [evidence.issuerCert] : [],
        certificates: evidence.cbAdesCertificates ? [evidence.cbAdesCertificates] : [],
        documents: evidence.cbAdesDocuments ?? [],
      }),
    });
  } catch {
    throw new Error('The CB-AdES validation service cannot be reached. Try again later.');
  }
  if (!response.ok) {
    const detail: unknown = await response
      .json()
      .then((body: { detail?: unknown }) => body.detail)
      .catch(() => undefined);
    throw new Error(
      typeof detail === 'string'
        ? `The CB-AdES validation service refused the input: ${detail}`
        : `The CB-AdES validation service is not available (HTTP ${response.status}). Try again later.`,
    );
  }
  return (await response.json()) as CbAdesValidation;
}
