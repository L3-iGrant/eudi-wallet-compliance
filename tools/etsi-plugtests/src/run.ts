#!/usr/bin/env tsx
/**
 * ETSI plug-tests batch runner.
 *
 * For every <BASE_DIR>/<ORG>/<DAY_DIR>/<token-file>, validates the token
 * through the iGrant.io engine (with outbound HTTP suppressed so the
 * status-list resolver never blocks on the network), then writes one
 * <BASE_DIR>/output/<DAY_DIR>/<ORG>.zip containing every
 * Verification_of_<ORG>_<stem>.xml for that org. No loose XML files are
 * left behind.
 *
 * Usage:
 *   pnpm --filter @iwc/etsi-plugtests run plugtests [base_dir] [day_dir]
 *   # or
 *   tsx tools/etsi-plugtests/src/run.ts [base_dir] [day_dir]
 *
 * Defaults:
 *   base_dir = $PWD (CWD when invoked)
 *   day_dir  = today's date as <D>-Mmm (e.g. 21-May)
 *
 * The status-list resolver controls (EAA-5.2.10.2-01 and EAA-6.2.10.2-01)
 * are excluded from the summary and findings since network reachability
 * of issuer endpoints is not the artefact under test.
 */

// IMPORTANT: short-circuit outbound HTTP before importing any engine code so
// the status-list resolver never blocks on a real network call.
globalThis.fetch = (async () => {
  throw new Error('outbound fetch blocked by etsi-plugtests-batch');
}) as typeof globalThis.fetch;

import {
  readFileSync,
  readdirSync,
  writeFileSync,
  mkdirSync,
  rmSync,
  existsSync,
} from 'node:fs';
import { join, basename, extname, dirname } from 'node:path';
import { createHash } from 'node:crypto';
import { spawnSync } from 'node:child_process';

import { loadAllControls } from '@iwc/controls';
import { controlIdToSlug } from '@iwc/shared';
import { runAssessment } from '@iwc/engine';
import type { AssessmentScope, Evidence } from '@iwc/engine';

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
function defaultDayDir(): string {
  const d = new Date();
  return `${d.getDate()}-${MONTHS[d.getMonth()]}`;
}

const argBase = process.argv[2];
const argDay = process.argv[3];
const argOut = process.argv[4];
const BASE_DIR = argBase ?? process.env.BASE_DIR ?? process.cwd();
const DAY_DIR = argDay ?? process.env.DAY_DIR ?? defaultDayDir();
// Zips go to <OUTPUT_BASE>/output/<DAY_DIR>. By default OUTPUT_BASE is the
// parent of BASE_DIR (so for .../etsi-eaa-plugtests/Token-Files the zips
// land at .../etsi-eaa-plugtests/output/<DAY_DIR>/). Override with an
// explicit third argument or OUTPUT_DIR env var.
const OUTPUT_BASE = argOut ?? process.env.OUTPUT_DIR ?? dirname(BASE_DIR);
const OUTPUT_ROOT = join(OUTPUT_BASE, 'output', DAY_DIR);

const CONTROLS_BASE_URL =
  'https://eudi-wallet-compliance.igrant.io/modules/eaa-conformance/controls';

const SKIPPED_CONTROL_IDS = new Set(['EAA-5.2.10.2-01', 'EAA-6.2.10.2-01']);

type Tier = 'ordinary' | 'qeaa' | 'pub-eaa';
type Profile = 'sd-jwt-vc' | 'mdoc';

function classify(name: string): { profile: Profile; tier: Tier; category: string } {
  const m1 = name.match(/^(SJV|MDL|MDOC)-([A-Za-z]+)-(\d+)\.(json|cbor)$/);
  if (m1 && m1[1] && m1[2]) {
    const kind = m1[1].toUpperCase();
    const cat = m1[2].toUpperCase();
    const profile: Profile = kind === 'SJV' ? 'sd-jwt-vc' : 'mdoc';
    const tier: Tier = cat.startsWith('PUBEAA')
      ? 'pub-eaa'
      : cat.startsWith('QEAA')
      ? 'qeaa'
      : 'ordinary';
    return { profile, tier, category: cat };
  }
  const m2 = name.match(/^PID-(SJV|MDOC)-(\d+)\.(json|cbor)$/);
  if (m2 && m2[1]) {
    const profile: Profile = m2[1].toUpperCase() === 'SJV' ? 'sd-jwt-vc' : 'mdoc';
    return { profile, tier: 'ordinary', category: 'PID' };
  }
  throw new Error(`bad token name: ${name}`);
}

function verdictTag(passes: number, fails: number): 'VALID' | 'INVALID' | 'INDETERMINATE' {
  if (fails > 0) return 'INVALID';
  if (passes > 0) return 'VALID';
  return 'INDETERMINATE';
}

function sha1Colon(buf: Buffer): string {
  const hex = createHash('sha1').update(buf).digest('hex').toUpperCase();
  return hex.match(/.{2}/g)!.join(':');
}

function xmlEscape(s: string): string {
  return s
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function controlHref(controlId: string): string {
  return `${CONTROLS_BASE_URL}/${controlIdToSlug(controlId)}/`;
}

function mdocEvidence(raw: Buffer): string {
  const head = raw.slice(0, 256).toString('utf8');
  const looksBase64Std = /^[A-Za-z0-9+/=\s]+$/.test(head) && head.length > 0;
  const looksBase64Url = /^[A-Za-z0-9\-_=\s]+$/.test(head) && head.length > 0;
  if (looksBase64Std || looksBase64Url) {
    const text = raw.toString('utf8').replace(/\s+/g, '');
    const std = text.replace(/-/g, '+').replace(/_/g, '/');
    const padLen = (4 - (std.length % 4)) % 4;
    const padded = std + '='.repeat(padLen);
    return Buffer.from(padded, 'base64').toString('base64');
  }
  return raw.toString('base64');
}

async function main(): Promise<void> {
  if (!existsSync(BASE_DIR)) {
    console.error(`BASE_DIR does not exist: ${BASE_DIR}`);
    process.exit(2);
  }
  const controls = await loadAllControls();
  const orgs = readdirSync(BASE_DIR, { withFileTypes: true })
    .filter((e) => e.isDirectory() && e.name !== 'output' && !e.name.startsWith('.'))
    .map((e) => e.name)
    .sort();

  mkdirSync(OUTPUT_ROOT, { recursive: true });

  const summary: Array<{
    org: string;
    files: number;
    valid: number;
    invalid: number;
    zip: string;
  }> = [];

  for (const org of orgs) {
    const dir = join(BASE_DIR, org, DAY_DIR);
    if (!existsSync(dir)) continue;

    const files = readdirSync(dir)
      .filter((f) => f.endsWith('.json') || f.endsWith('.cbor'))
      .sort();
    if (files.length === 0) continue;

    const staging = join(OUTPUT_ROOT, `.${org}-staging`);
    rmSync(staging, { recursive: true, force: true });
    mkdirSync(staging, { recursive: true });

    let valid = 0;
    let invalid = 0;
    for (const file of files) {
      const ext = extname(file);
      const stem = basename(file, ext);
      const { profile, tier } = classify(file);
      const raw = readFileSync(join(dir, file));
      const evidence: Evidence =
        profile === 'sd-jwt-vc'
          ? { eaaPayload: raw.toString('utf8').trim() }
          : { eaaPayload: mdocEvidence(raw) };
      const scope: AssessmentScope = {
        module: 'eaa-conformance',
        profile: [profile],
        role: ['issuer', 'verifier'],
        tier,
      };

      const result = await runAssessment(controls, evidence, scope);
      const verdicts = result.verdicts.filter(
        (v) => !SKIPPED_CONTROL_IDS.has(v.controlId),
      );
      const pass = verdicts.filter((v) => v.status === 'pass').length;
      const fail = verdicts.filter((v) => v.status === 'fail').length;
      const warn = verdicts.filter((v) => v.status === 'warn').length;
      const na = verdicts.filter((v) => v.status === 'na').length;

      const tag = verdictTag(pass, fail);
      if (tag === 'VALID') valid += 1;
      else if (tag === 'INVALID') invalid += 1;

      const verifiedAt = new Date().toISOString();
      const hash = sha1Colon(raw);

      const fails = verdicts.filter((v) => v.status === 'fail');
      const warns = verdicts.filter((v) => v.status === 'warn');
      const findingLines: string[] = [];
      for (const v of fails) {
        findingLines.push(
          `    <Fail controlId="${xmlEscape(v.controlId)}" href="${xmlEscape(controlHref(v.controlId))}">${xmlEscape(v.notes ?? '')}</Fail>`,
        );
      }
      for (const v of warns) {
        findingLines.push(
          `    <Warn controlId="${xmlEscape(v.controlId)}" href="${xmlEscape(controlHref(v.controlId))}">${xmlEscape(v.notes ?? '')}</Warn>`,
        );
      }
      const findingsBlock = findingLines.length
        ? `  <Findings>\n${findingLines.join('\n')}\n  </Findings>\n`
        : `  <Findings/>\n`;

      const xmlNote =
        '<!-- Status-list URL resolution (EAA-5.2.10.2-01 / EAA-6.2.10.2-01) was excluded from this report. -->';

      const xml =
        `<?xml version="1.0" encoding="UTF-8"?>\n` +
        `<${tag}>\n` +
        `  ${xmlNote}\n` +
        `  <VerifiedAt>${verifiedAt}</VerifiedAt>\n` +
        `  <Hash>${hash}</Hash>\n` +
        `  <Summary pass="${pass}" fail="${fail}" warn="${warn}" na="${na}"/>\n` +
        findingsBlock +
        `</${tag}>\n`;

      writeFileSync(
        join(staging, `Verification_of_${org}_${stem}.xml`),
        xml,
        'utf8',
      );
    }

    const zipPath = join(OUTPUT_ROOT, `${org}.zip`);
    rmSync(zipPath, { force: true });
    const res = spawnSync(
      'zip',
      ['-jq', zipPath, ...readdirSync(staging).map((f) => join(staging, f))],
      { stdio: 'inherit' },
    );
    rmSync(staging, { recursive: true, force: true });
    if (res.status !== 0) throw new Error(`zip failed for ${org}`);

    summary.push({ org, files: files.length, valid, invalid, zip: zipPath });
    console.log(
      `[plugtests] ${org}/${DAY_DIR}  files=${files.length}  valid=${valid}  invalid=${invalid}  -> ${basename(zipPath)}`,
    );
  }

  console.log('\n=== SUMMARY ===');
  console.log(`base:       ${BASE_DIR}`);
  console.log(`day folder: ${DAY_DIR}`);
  console.log(`output:     ${OUTPUT_ROOT}`);
  const total = summary.reduce(
    (acc, s) => ({
      files: acc.files + s.files,
      valid: acc.valid + s.valid,
      invalid: acc.invalid + s.invalid,
      orgs: acc.orgs + 1,
    }),
    { files: 0, valid: 0, invalid: 0, orgs: 0 },
  );
  console.log(
    `orgs processed: ${total.orgs}  files: ${total.files}  valid: ${total.valid}  invalid: ${total.invalid}`,
  );
  if (summary.length === 0) {
    console.error(
      `No org/<${DAY_DIR}>/ subfolders found under ${BASE_DIR}. ` +
        `Set the second argument or DAY_DIR env var to the correct day folder.`,
    );
    process.exit(3);
  }
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
