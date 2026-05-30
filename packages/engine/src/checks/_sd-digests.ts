/**
 * Shared helper for the SD-JWT VC `_sd` counting controls.
 *
 * IETF SD-JWT VC §5.2.4.1 places each property-disclosure digest in an
 * `_sd` array AT THE SAME LEVEL as the claim it replaces. The `_sd`
 * array can appear:
 *   - at the top of the JWS payload, or
 *   - nested inside any sub-object of the payload, or
 *   - inside the VALUE of another disclosure — that's the recursive
 *     disclosure pattern, where the parent disclosure's value is an
 *     object carrying an `_sd` array that commits to sub-disclosures.
 *
 * collectAllSdDigests walks all three places: the payload tree, plus
 * every disclosure's value tree, and returns the cumulative digest
 * count along with dotted paths for failure messages. Disclosure
 * values are surfaced under a synthetic `disclosure[k]` path so the
 * reader can tell payload digests from nested-in-disclosure digests.
 */

export function collectAllSdDigests(
  payload: Record<string, unknown>,
  disclosures: ReadonlyArray<string>,
): { count: number; paths: string[] } {
  let count = 0;
  const paths: string[] = [];

  function walk(node: unknown, path: string): void {
    if (node === null || node === undefined) return;
    if (Array.isArray(node)) {
      for (let i = 0; i < node.length; i++) walk(node[i], `${path}[${i}]`);
      return;
    }
    if (typeof node !== 'object') return;
    const rec = node as Record<string, unknown>;
    const sd = rec['_sd'];
    if (Array.isArray(sd) && sd.length > 0) {
      count += sd.filter((x) => typeof x === 'string' && x.length > 0).length;
      paths.push(path || '<root>');
    }
    for (const [k, v] of Object.entries(rec)) {
      if (k === '_sd' || k === '_sd_alg') continue;
      walk(v, path ? `${path}.${k}` : k);
    }
  }

  walk(payload, '');

  // Recursive disclosure: walk into each disclosure's value too. A
  // 3-element disclosure is [salt, claim_name, value]; a 2-element one
  // is [salt, value]. The value may itself carry _sd arrays.
  for (let i = 0; i < disclosures.length; i++) {
    const d = disclosures[i];
    if (typeof d !== 'string' || d.length === 0) continue;
    let decoded: unknown;
    try {
      decoded = JSON.parse(base64UrlDecodeToString(d));
    } catch {
      continue;
    }
    if (!Array.isArray(decoded)) continue;
    let value: unknown;
    if (decoded.length === 3) value = decoded[2];
    else if (decoded.length === 2) value = decoded[1];
    else continue;
    walk(value, `disclosure[${i}]`);
  }

  return { count, paths };
}

export function countPropertyDisclosures(disclosures: ReadonlyArray<string>): number {
  return disclosures.filter((d) => {
    try {
      const decoded = JSON.parse(base64UrlDecodeToString(d));
      return Array.isArray(decoded) && decoded.length === 3;
    } catch {
      return false;
    }
  }).length;
}

export function base64UrlDecodeToString(s: string): string {
  const padded = s.replace(/-/g, '+').replace(/_/g, '/');
  const padLength = (4 - (padded.length % 4)) % 4;
  const base64 = padded + '='.repeat(padLength);
  if (typeof atob === 'function') return atob(base64);
  return Buffer.from(base64, 'base64').toString('binary');
}
