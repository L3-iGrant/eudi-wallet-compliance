import { describe, it, expect } from 'vitest';
import { noteRows } from '../cb-ades';

describe('noteRows', () => {
  it('turns each "LABEL: text" note into a sentence-case row', () => {
    expect(
      noteRows([
        'REASON: The signing certificate is not trusted: no path',
        'VALIDATION TIME: 2026-12-09T11:03:47+00:00',
      ]),
    ).toEqual([
      ['Reason', 'The signing certificate is not trusted: no path'],
      ['Validation time', '2026-12-09T11:03:47+00:00'],
    ]);
  });

  it('drops the level note, which has its own row', () => {
    expect(noteRows(['LEVEL: CB-AdES-B-LT', 'SIGNER: CN=Test'])).toEqual([
      ['Signer', 'CN=Test'],
    ]);
  });

  it('keeps the signer number and shows other text as a note', () => {
    expect(noteRows(['Signer 2: REASON: Bad value', 'free text'])).toEqual([
      ['Signer 2, reason', 'Bad value'],
      ['Note', 'free text'],
    ]);
  });
});
