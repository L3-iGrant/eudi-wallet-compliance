/**
 * The service writes each note as "LABEL: text", with a "Signer n: "
 * prefix when the signature has more than one signer. The level has its
 * own row, so its note is dropped.
 */
export function noteRows(notes: string[]): [string, string][] {
  return notes.flatMap((note): [string, string][] => {
    const m = /^(Signer \d+: )?([A-Z][A-Z ]*): ([\s\S]*)$/.exec(note);
    if (!m) return [['Note', note]];
    if (m[2] === 'LEVEL') return [];
    const label = m[2].charAt(0) + m[2].slice(1).toLowerCase();
    return [[m[1] ? `${m[1].slice(0, -2)}, ${label.toLowerCase()}` : label, m[3]]];
  });
}
