import type { Metadata } from 'next';
import Link from 'next/link';
import { notFound } from 'next/navigation';
import {
  loadAllControls,
  loadModules,
  type Control,
  type ModuleMetadata,
} from '@iwc/controls';
import { AUTO_TESTED_IDS } from '@iwc/controls/sync';
import { ChevronRight } from '../../_components/ChevronRight';
import { HoverTooltip } from '../../_components/HoverTooltip';
import { requirementLevelTooltip } from '../../../lib/requirement-level';

interface PageProps {
  params: Promise<{ module: string }>;
}

const REVIEW_DATE = '2026-05-01';

const PROFILE_LABEL: Record<string, string> = {
  'sd-jwt-vc': 'SD-JWT VC',
  mdoc: 'mdoc',
  'cb-ades': 'CB-AdES',
};

const ROLE_LABEL: Record<string, string> = {
  issuer: 'Issuer',
  verifier: 'Verifier',
  wallet: 'Wallet',
  rp: 'Relying Party',
  qtsp: 'QTSP',
  signer: 'Signer',
  all: 'All',
};

const TIER_LABEL: Record<string, string> = {
  'ordinary-eaa': 'Ordinary EAA',
  qeaa: 'QEAA',
  'pub-eaa': 'PuB-EAA',
  all: 'All',
};

const TIER_SLUG: Record<string, string> = {
  'ordinary-eaa': 'ordinary',
  qeaa: 'qeaa',
  'pub-eaa': 'pub-eaa',
};

// Hand-written scope summary, "what's tested", and "beyond ETSI" copy keyed
// by module id. New shipped modules add an entry here.
interface ShippedCopy {
  scope: string;
  whats_tested: string[];
  beyond_etsi: string[];
  /** Text of the "Run the assessment" box; the EAA wording when absent. */
  run_assessment?: string;
}

const SHIPPED_COPY: Record<string, ShippedCopy> = {
  'eaa-conformance': {
    scope:
      'Covers the SD-JWT VC profile of Electronic Attestations of Attributes ' +
      '(EAA), with parallel coverage of cross-cutting requirements that apply ' +
      'regardless of profile. Both Issuer and Verifier roles are exercised, ' +
      'across Ordinary EAA, QEAA, and PuB-EAA tiers. Around 90 ' +
      'individually-numbered controls are extracted directly from the ' +
      'underlying ETSI specs, each linked back to its clause and page.',
    whats_tested: [
      'Every normative requirement in ETSI TS 119 472-1 clauses 4 and 5 that ' +
        'the engine can verify against an EAA artefact (payload, JOSE header, ' +
        'issuer certificate, status list, or type metadata).',
      'Cross-cutting controls in clause 4 that apply uniformly across both ' +
        'SD-JWT VC and mdoc, surfaced once in the catalogue rather than ' +
        'duplicated per profile.',
      'Tier-aware scoring: the same EAA is checked against Ordinary, QEAA, ' +
        'and PuB-EAA rule sets in a single pass, with a gap analysis for the ' +
        'tiers it would not yet meet.',
    ],
    beyond_etsi: [
      'Plain-English explanations and a curated list of common mistakes for ' +
        'every control. The ETSI specification carries the normative text ' +
        'only; the rest is iGrant.io editorial.',
      'Open-source check functions you can drop into your own CI, rather ' +
        'than only consume through a hosted assessment.',
      'A live, public catalogue page per control with stable URLs, so spec ' +
        'IDs are linkable from issue trackers, design documents, and audit ' +
        'reports.',
    ],
  },
  'cb-ades': {
    scope:
      'Covers CB-AdES, the CBOR Advanced Electronic Signatures of ETSI TS ' +
      '119 152-1: COSE_Sign1 and COSE_Sign signatures with the CB-AdES ' +
      'header parameters, the uHeaders unsigned properties, and the four ' +
      'baseline levels B-B, B-T, B-LT and B-LTA. Signer and Verifier roles ' +
      'are covered. Each control is extracted from the specification and ' +
      'linked back to its clause and page.',
    whats_tested: [
      'The structure of the COSE signature and of its header parameters: ' +
        'alg, the iat claim, the signing certificate reference (x5t, x5ts ' +
        'or x5chain), crit, sigD and the placement of uHeaders.',
      'The unsigned properties in uHeaders: each element is a wrapped map ' +
        'with one member, time-stamp containers hold RFC 3161 tokens, and ' +
        'the dependencies between sigPSt, sigPId, refs, sigRTst and rfsTst.',
      'The baseline level that the signature reaches, and the components ' +
        'that each level requires or forbids.',
      'The signature value, the time-stamp imprints, and the certificate ' +
        'chain up to the trust anchor you supply, with the result as an ' +
        'ETSI EN 319 102-1 indication. B-LT and B-LTA signatures are ' +
        'validated as EN 319 102-1 does for long-term signatures: at the ' +
        'time of their time-stamps, with the validation data they carry.',
      'Detached signatures and signatures with sigD, when you add the ' +
        'signed documents.',
    ],
    beyond_etsi: [
      'Plain-English explanations for every control, including our ' +
        'interpretation choices where the specification is open.',
      'An open-source Python library and validation service you can run in your own CI.',
      'A public catalogue page per control with a stable URL.',
      'Interoperability-tested at the ETSI CB-AdES Plugtests 2026 ' +
        '(26 October to 15 December 2026), as signer, verifier and ' +
        'augmenter.',
    ],
    run_assessment:
      'Upload a CB-AdES signature (.cbor), pick the role you are checking ' +
      'against, get a control-by-control conformance report. No login. ' +
      'Add the signed documents of a detached signature, and any ' +
      'intermediate certificates the signature does not carry. Everything ' +
      'goes to the iGrant.io validation service, which keeps no copy.',
  },
};

export async function generateStaticParams() {
  const modules = await loadModules();
  return modules.map((m) => ({ module: m.id }));
}

async function findModule(slug: string): Promise<ModuleMetadata | null> {
  const modules = await loadModules();
  return modules.find((m) => m.id === slug) ?? null;
}

export async function generateMetadata({ params }: PageProps): Promise<Metadata> {
  const { module: moduleSlug } = await params;
  const m = await findModule(moduleSlug);
  if (!m) return {};
  const url = `/modules/${m.id}/`;
  const isShipped = m.status === 'shipped';
  const description = isShipped
    ? `${m.short_description} Browse the controls catalogue and run the EUDI Wallet Self-Assessment for this module.`
    : `${m.short_description} (Module currently in development.)`;
  return {
    title: `${m.name} · EUDI Wallet Compliance · iGrant.io`,
    description,
    alternates: { canonical: url },
    openGraph: {
      title: `${m.name} · EUDI Wallet Compliance`,
      description,
      type: 'website',
      url,
    },
  };
}

interface CountsByFacet {
  total: number;
  byProfile: Map<string, number>;
  byRole: Map<string, number>;
  byTier: Map<string, number>;
  byRequirementLevel: Map<string, number>;
}

function tally(controls: Control[]): CountsByFacet {
  const counts: CountsByFacet = {
    total: controls.length,
    byProfile: new Map(),
    byRole: new Map(),
    byTier: new Map(),
    byRequirementLevel: new Map(),
  };
  for (const c of controls) {
    counts.byRequirementLevel.set(
      c.requirement_level,
      (counts.byRequirementLevel.get(c.requirement_level) ?? 0) + 1,
    );
    for (const p of c.profile) {
      counts.byProfile.set(p, (counts.byProfile.get(p) ?? 0) + 1);
    }
    for (const r of c.role) {
      counts.byRole.set(r, (counts.byRole.get(r) ?? 0) + 1);
    }
    for (const t of c.applies_to) {
      counts.byTier.set(t, (counts.byTier.get(t) ?? 0) + 1);
    }
  }
  return counts;
}

// Accent palette matches the requirement-level badges in the catalogue table
// (rose for shall, amber for should, zinc for may) so the totals on this page
// read in the same visual language as the rows they roll up.
const STATBLOCK_ACCENT = {
  rose: 'text-rose-700 dark:text-rose-400',
  amber: 'text-amber-700 dark:text-amber-400',
  zinc: 'text-zinc-700 dark:text-zinc-300',
} as const;

function StatBlock({
  label,
  value,
  hint,
  tooltip,
  accent,
}: {
  label: string;
  value: number | string;
  hint?: string;
  tooltip?: string;
  accent?: keyof typeof STATBLOCK_ACCENT;
}) {
  const valueClass = accent
    ? STATBLOCK_ACCENT[accent]
    : 'text-zinc-950 dark:text-white';
  const card = (
    <div className="block w-full rounded-lg border border-zinc-200 bg-white p-4 text-left dark:border-zinc-800 dark:bg-zinc-950">
      <p className="text-xs font-medium uppercase tracking-wider text-zinc-500 dark:text-zinc-500">
        {label}
      </p>
      <p className={`mt-1 text-2xl font-semibold ${valueClass}`}>{value}</p>
      {hint && (
        <p className="mt-1 text-xs text-zinc-500 dark:text-zinc-500">{hint}</p>
      )}
    </div>
  );
  if (!tooltip) return card;
  return (
    <HoverTooltip label={tooltip} side="bottom" className="block w-full">
      {card}
    </HoverTooltip>
  );
}

function FacetRow({
  title,
  basePath,
  entries,
  total,
  slugMap,
}: {
  title: string;
  basePath: string;
  entries: Array<{ key: string; label: string; count: number }>;
  total: number;
  slugMap?: Record<string, string>;
}) {
  return (
    <div>
      <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-500 dark:text-zinc-500">
        {title}
      </h3>
      <ul className="mt-3 flex flex-wrap gap-2">
        {entries.map((e) => {
          const slug = slugMap?.[e.key] ?? e.key;
          const href = `${basePath}/${slug}/`;
          const percent = total > 0 ? Math.round((e.count / total) * 100) : 0;
          return (
            <li key={e.key}>
              <Link
                href={href}
                className="group inline-flex items-center gap-2 rounded-full border border-zinc-200 bg-white px-3 py-1.5 text-sm text-zinc-700 transition hover:border-blue-300 hover:bg-blue-50/40 hover:text-blue-700 dark:border-zinc-800 dark:bg-zinc-950 dark:text-zinc-300 dark:hover:border-blue-700 dark:hover:bg-blue-950/30 dark:hover:text-blue-300"
              >
                <span className="font-medium">{e.label}</span>
                <span className="rounded-full bg-zinc-100 px-1.5 py-0.5 text-xs font-semibold text-zinc-600 group-hover:bg-blue-100 group-hover:text-blue-700 dark:bg-zinc-800 dark:text-zinc-400 dark:group-hover:bg-blue-900/40 dark:group-hover:text-blue-300">
                  {e.count}
                </span>
                <span className="text-xs text-zinc-400 dark:text-zinc-600">
                  {percent}%
                </span>
              </Link>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

function buildEntries(
  counts: Map<string, number>,
  labels: Record<string, string>,
  ordering: string[],
): Array<{ key: string; label: string; count: number }> {
  const known = ordering
    .filter((k) => counts.has(k))
    .map((k) => ({ key: k, label: labels[k] ?? k, count: counts.get(k) ?? 0 }));
  // Append any keys present in counts but not in `ordering`, just in case.
  for (const [k, v] of counts.entries()) {
    if (!ordering.includes(k)) {
      known.push({ key: k, label: labels[k] ?? k, count: v });
    }
  }
  return known;
}

export default async function ModulePage({ params }: PageProps) {
  const { module: moduleSlug } = await params;
  const m = await findModule(moduleSlug);
  if (!m) notFound();

  if (m.status !== 'shipped') {
    return <UpcomingModule module={m} />;
  }

  const allControls = await loadAllControls();
  const moduleControls = allControls.filter((c) => c.module === m.id);
  const counts = tally(moduleControls);
  const copy = SHIPPED_COPY[m.id];

  const profileEntries = buildEntries(counts.byProfile, PROFILE_LABEL, [
    'sd-jwt-vc',
    'mdoc',
    'cb-ades',
  ]);
  const roleEntries = buildEntries(counts.byRole, ROLE_LABEL, [
    'issuer',
    'verifier',
    'wallet',
    'rp',
    'qtsp',
    'signer',
    'all',
  ]);
  const tierEntries = buildEntries(counts.byTier, TIER_LABEL, [
    'ordinary-eaa',
    'qeaa',
    'pub-eaa',
    'all',
  ]);
  const basePath = `/modules/${m.id}`;

  return (
    <article className="mx-auto max-w-6xl px-6 py-12 sm:py-16">
      {/* Header */}
      <header>
        <p className="text-xs font-semibold uppercase tracking-[0.18em] text-blue-700 dark:text-blue-400">
          Module
          <span aria-hidden="true" className="mx-2 text-zinc-400 dark:text-zinc-600">
            ·
          </span>
          <span className="inline-flex items-center gap-1.5 text-emerald-700 dark:text-emerald-400">
            <span
              aria-hidden="true"
              className="inline-block h-1.5 w-1.5 rounded-full bg-emerald-500 dark:bg-emerald-400"
            />
            Live
          </span>
        </p>
        <h1 className="mt-4 text-balance text-3xl font-semibold tracking-tight text-zinc-950 sm:text-4xl lg:text-5xl dark:text-white">
          {m.name}
        </h1>
        <p className="mt-4 max-w-3xl text-base leading-relaxed text-zinc-600 sm:text-lg dark:text-zinc-400">
          {m.spec_sources.join(' · ')}
        </p>
      </header>

      {/* Scope */}
      <section className="grid grid-cols-1 gap-12 pt-10 lg:grid-cols-3 lg:gap-16">
        <div className="lg:col-span-2">
          <h2 className="text-xs font-semibold uppercase tracking-[0.18em] text-zinc-500 dark:text-zinc-500">
            Scope
          </h2>
          <p className="mt-3 text-base leading-relaxed text-zinc-800 dark:text-zinc-200">
            {copy?.scope ?? m.short_description}
          </p>
          <div className="mt-6 flex flex-wrap gap-x-6 gap-y-3">
            <Link
              href={`${basePath}/controls/`}
              className="inline-flex items-center text-sm font-semibold text-blue-700 hover:underline dark:text-blue-400"
            >
              Open the full controls catalogue
              <ChevronRight className="ml-1" />
            </Link>
            {m.id === 'eaa-conformance' && (
              <Link
                href={`${basePath}/reference-samples/`}
                className="inline-flex items-center text-sm font-semibold text-blue-700 hover:underline dark:text-blue-400"
              >
                Browse reference samples
                <ChevronRight className="ml-1" />
              </Link>
            )}
          </div>
        </div>
        <aside className="lg:col-span-1">
          <div className="rounded-xl border border-zinc-200 bg-zinc-50 p-5 dark:border-zinc-800 dark:bg-zinc-900/40">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-500 dark:text-zinc-500">
              Run the assessment
            </h3>
            <p className="mt-2 text-sm leading-relaxed text-zinc-700 dark:text-zinc-300">
              {copy?.run_assessment ??
                'Upload an EAA, pick the role and tier you are checking against, get a control-by-control conformance report. No login.'}
            </p>
            <Link
              href={`/eudi-wallet-compliance/self-assessment/?module=${m.id}`}
              className="mt-4 inline-flex w-full items-center justify-center rounded-md bg-zinc-900 px-4 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-zinc-800 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-600 dark:bg-white dark:text-zinc-900 dark:hover:bg-zinc-200"
            >
              Run the Self-Assessment
              <ChevronRight className="ml-1.5" />
            </Link>
          </div>
        </aside>
      </section>

      {/* Controls overview */}
      <section className="mt-16">
        <div className="flex flex-col gap-2 sm:max-w-2xl">
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-blue-700 dark:text-blue-400">
            Controls overview
          </p>
          <h2 className="text-2xl font-semibold tracking-tight text-zinc-950 sm:text-3xl dark:text-white">
            {counts.total} controls catalogued.
          </h2>
          <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">
            Each row in the catalogue links to a public, stable URL. Filter by
            profile, role, tier, or requirement level below, or open the full
            catalogue.
          </p>
        </div>

        <div className="mt-8 grid grid-cols-2 gap-3 sm:grid-cols-4">
          <StatBlock label="Total controls" value={counts.total} />
          <StatBlock
            label="Shall"
            value={counts.byRequirementLevel.get('shall') ?? 0}
            hint="Mandatory"
            tooltip={requirementLevelTooltip('shall')}
            accent="rose"
          />
          <StatBlock
            label="Should"
            value={counts.byRequirementLevel.get('should') ?? 0}
            hint="Recommended"
            tooltip={requirementLevelTooltip('should')}
            accent="amber"
          />
          <StatBlock
            label="May"
            value={counts.byRequirementLevel.get('may') ?? 0}
            hint="Optional"
            tooltip={requirementLevelTooltip('may')}
            accent="zinc"
          />
        </div>
        {(() => {
          const autoTestedSet = new Set(AUTO_TESTED_IDS);
          const autoTestedCount = moduleControls.filter((c) =>
            autoTestedSet.has(c.id),
          ).length;
          return (
            <p className="mt-4 text-sm text-zinc-600 dark:text-zinc-400">
              <span
                aria-hidden="true"
                className="mr-1.5 inline-block h-2 w-2 rounded-full bg-emerald-500 align-middle"
              />
              {autoTestedCount} of {counts.total} controls are auto-tested when
              you run an assessment. The rest are documented in the catalogue
              for reference.
            </p>
          );
        })()}

        <div className="mt-8 space-y-7">
          <FacetRow
            title="By profile"
            basePath={`${basePath}/profiles`}
            entries={profileEntries}
            total={counts.total}
          />
          <FacetRow
            title="By role"
            basePath={`${basePath}/roles`}
            entries={roleEntries}
            total={counts.total}
          />
          {tierEntries.some((e) => e.key in TIER_SLUG) && (
            <FacetRow
              title="By tier"
              basePath={`${basePath}/tiers`}
              entries={tierEntries}
              total={counts.total}
              slugMap={TIER_SLUG}
            />
          )}
        </div>

      </section>

      {/* What's tested vs. what we go beyond */}
      {copy && (
        <section className="mt-16 grid grid-cols-1 gap-8 lg:grid-cols-2">
          <div className="rounded-xl border border-zinc-200 bg-white p-6 dark:border-zinc-800 dark:bg-zinc-950">
            <p className="text-xs font-semibold uppercase tracking-[0.18em] text-emerald-700 dark:text-emerald-400">
              What we test
            </p>
            <h3 className="mt-2 text-lg font-semibold text-zinc-950 dark:text-white">
              Every normative rule, mechanically.
            </h3>
            <ul className="mt-4 space-y-3">
              {copy.whats_tested.map((s, idx) => (
                <li
                  key={idx}
                  className="flex gap-2 text-sm leading-relaxed text-zinc-700 dark:text-zinc-300"
                >
                  <span
                    aria-hidden="true"
                    className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-emerald-500"
                  />
                  {s}
                </li>
              ))}
            </ul>
          </div>
          <div className="rounded-xl border border-zinc-200 bg-white p-6 dark:border-zinc-800 dark:bg-zinc-950">
            <p className="text-xs font-semibold uppercase tracking-[0.18em] text-blue-700 dark:text-blue-400">
              What we add beyond ETSI
            </p>
            <h3 className="mt-2 text-lg font-semibold text-zinc-950 dark:text-white">
              The bits the spec leaves implicit.
            </h3>
            <ul className="mt-4 space-y-3">
              {copy.beyond_etsi.map((s, idx) => (
                <li
                  key={idx}
                  className="flex gap-2 text-sm leading-relaxed text-zinc-700 dark:text-zinc-300"
                >
                  <span
                    aria-hidden="true"
                    className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-blue-500"
                  />
                  {s}
                </li>
              ))}
            </ul>
          </div>
        </section>
      )}

      {/* Footer */}
      <footer className="mt-16 border-t border-zinc-200 pt-8 dark:border-zinc-800">
        <p className="text-xs uppercase tracking-wider text-zinc-500 dark:text-zinc-500">
          Spec sources
        </p>
        <ul className="mt-3 flex flex-wrap gap-x-4 gap-y-2 text-sm">
          {m.spec_sources.map((src) => (
            <li key={src}>
              <a
                href={specPortalLink(src)}
                target="_blank"
                rel="noopener noreferrer"
                className="text-zinc-700 hover:text-blue-700 hover:underline dark:text-zinc-300 dark:hover:text-blue-300"
              >
                {src}
                <span aria-hidden="true" className="ml-1">↗</span>
              </a>
            </li>
          ))}
        </ul>
        <p className="mt-6 text-xs text-zinc-500 dark:text-zinc-500">
          Last reviewed against the listed spec sources on {REVIEW_DATE}.
        </p>
      </footer>
    </article>
  );
}

function UpcomingModule({ module: m }: { module: ModuleMetadata }) {
  const statusLabel =
    m.status === 'in-development' ? 'In development' : 'Planned';
  return (
    <article className="mx-auto max-w-3xl px-6 py-16 sm:py-24">
      <p className="text-xs font-semibold uppercase tracking-[0.18em] text-zinc-500 dark:text-zinc-500">
        Module · {statusLabel}
      </p>
      <h1 className="mt-4 text-balance text-3xl font-semibold tracking-tight text-zinc-950 sm:text-4xl lg:text-5xl dark:text-white">
        {m.name}
      </h1>
      <p className="mt-6 text-base leading-relaxed text-zinc-700 sm:text-lg dark:text-zinc-300">
        {m.short_description}
      </p>

      <section className="mt-10 rounded-xl border border-dashed border-zinc-300 bg-zinc-50 p-6 dark:border-zinc-700 dark:bg-zinc-900/40">
        <h2 className="text-base font-semibold text-zinc-900 dark:text-zinc-100">
          Notify me when this launches
        </h2>
        <p className="mt-2 text-sm leading-relaxed text-zinc-700 dark:text-zinc-300">
          Email capture lands here in a future iteration. For now, please
          reach out to the iGrant.io team if you want to pilot this module
          ahead of public release.
        </p>
        <div className="mt-4 flex flex-col gap-2 sm:flex-row">
          <a
            href="https://wa.me/+46725082200"
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center justify-center rounded-md bg-zinc-900 px-4 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-zinc-800 dark:bg-white dark:text-zinc-900 dark:hover:bg-zinc-200"
          >
            Chat on WhatsApp
          </a>
          <a
            href="mailto:support@igrant.io"
            className="inline-flex items-center justify-center rounded-md border border-zinc-300 bg-white px-4 py-2.5 text-sm font-semibold text-zinc-900 hover:border-blue-300 hover:text-blue-700 dark:border-zinc-700 dark:bg-zinc-950 dark:text-white dark:hover:border-blue-700 dark:hover:text-blue-300"
          >
            Email support@igrant.io
          </a>
        </div>
      </section>

      <section className="mt-12 border-t border-zinc-200 pt-6 dark:border-zinc-800">
        <p className="text-xs uppercase tracking-wider text-zinc-500 dark:text-zinc-500">
          Anchored to
        </p>
        <ul className="mt-3 flex flex-wrap gap-x-4 gap-y-2 text-sm">
          {m.spec_sources.map((src) => (
            <li
              key={src}
              className="text-zinc-700 dark:text-zinc-300"
            >
              {src}
            </li>
          ))}
        </ul>
        <p className="mt-6">
          <Link
            href="/"
            className="text-sm font-semibold text-blue-700 hover:underline dark:text-blue-400"
          >
            <span aria-hidden="true" className="mr-1">&larr;</span>
            Back to all modules
          </Link>
        </p>
      </section>
    </article>
  );
}

function specPortalLink(src: string): string {
  // Best-effort linker. ETSI specs go to their portal; everything else falls
  // back to a search query so the link is never dead.
  if (/^ETSI TS \d+/.test(src)) {
    return `https://www.etsi.org/standards-search?text=${encodeURIComponent(src)}`;
  }
  if (/^ETSI EN \d+/.test(src)) {
    return `https://www.etsi.org/standards-search?text=${encodeURIComponent(src)}`;
  }
  return `https://duckduckgo.com/?q=${encodeURIComponent(src)}`;
}
