import { describe, it, expect } from 'vitest';
import { Encoder, Tag } from 'cbor-x';
import { CB_ADES_LABELS as L, ParseError, parseCbAdes, parseEvidence } from '../src';

const encoder = new Encoder({ mapsAsObjects: false, useRecords: false });
const enc = (v: unknown): Uint8Array => new Uint8Array(encoder.encode(v));

const protectedHeader = enc(new Map<number, unknown>([[L.alg, -7], [L.cwtClaims, new Map([[6, 1765000000]])]]));
const sigTst = enc(new Map([[1, new Map([[1, [new Map([[1, new Uint8Array([0x30])]])]]])]]));

function sign1(unprotected: Map<unknown, unknown>, payload: Uint8Array | null = new Uint8Array([1])): Uint8Array {
  return enc(new Tag([protectedHeader, unprotected, payload, new Uint8Array(64)], 18));
}

describe('parseCbAdes', () => {
  it('parses a tagged COSE_Sign1 and its uHeaders elements', () => {
    const parsed = parseCbAdes(sign1(new Map([[L.uHeaders, [sigTst]]])));
    expect(parsed.structure).toBe('COSE_Sign1');
    expect(parsed.tagged).toBe(true);
    expect(parsed.layer.protected.get(L.alg)).toBe(-7);
    expect(parsed.unsigned).toHaveLength(1);
    expect(parsed.unsigned?.[0]?.label).toBe(1);
    expect(parsed.unsignedProblems).toEqual([]);
  });

  it('reads the CB-AdES layer of a COSE_Sign from its first signer', () => {
    const signer = [protectedHeader, new Map(), new Uint8Array(64)];
    const parsed = parseCbAdes(enc(new Tag([new Uint8Array(0), new Map(), new Uint8Array([1]), [signer]], 98)));
    expect(parsed.structure).toBe('COSE_Sign');
    expect(parsed.signerCount).toBe(1);
    expect(parsed.layer.protected.get(L.alg)).toBe(-7);
    expect(parsed.body.protected.size).toBe(0);
  });

  it('accepts an untagged COSE_Sign1 with a detached payload', () => {
    const parsed = parseCbAdes(enc([protectedHeader, new Map(), null, new Uint8Array(64)]));
    expect(parsed.tagged).toBe(false);
    expect(parsed.payload).toBeNull();
    expect(parsed.unsigned).toBeUndefined();
  });

  it('keeps malformed uHeaders elements as problems instead of throwing', () => {
    const twoMembers = enc(new Map([[1, 0], [2, 0]]));
    const parsed = parseCbAdes(sign1(new Map([[L.uHeaders, [twoMembers, 7]]])));
    expect(parsed.unsigned).toEqual([]);
    expect(parsed.unsignedProblems).toHaveLength(2);
  });

  it('rejects CBOR that is not a COSE signature', () => {
    expect(() => parseCbAdes(enc(new Tag([1, 2, 3, 4], 24)))).toThrow(ParseError);
    expect(() => parseCbAdes(enc([1, 2, 3]))).toThrow(ParseError);
  });
});

describe('parseEvidence dispatch', () => {
  it('detects a CB-AdES signature in base64 and hex form', () => {
    const bytes = sign1(new Map());
    expect(parseEvidence(Buffer.from(bytes).toString('base64')).kind).toBe('cb-ades');
    expect(parseEvidence(Buffer.from(bytes).toString('hex')).kind).toBe('cb-ades');
  });
});
