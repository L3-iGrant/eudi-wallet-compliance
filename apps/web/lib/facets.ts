import type { Control } from '@iwc/controls';

const TIER_APPLIES_TO: Record<string, string> = {
  ordinary: 'ordinary-eaa',
  qeaa: 'qeaa',
  'pub-eaa': 'pub-eaa',
};

/** Profile pages exist only for the profiles a module's controls use. */
export function moduleHasProfile(controls: Control[], moduleId: string, profile: string): boolean {
  return controls.some((c) => c.module === moduleId && (c.profile as string[]).includes(profile));
}

/** Tier pages exist only for modules with controls bound to that tier. */
export function moduleHasTier(controls: Control[], moduleId: string, tierSlug: string): boolean {
  const appliesTo = TIER_APPLIES_TO[tierSlug];
  return controls.some(
    (c) => c.module === moduleId && (c.applies_to as string[]).includes(appliesTo ?? ''),
  );
}
