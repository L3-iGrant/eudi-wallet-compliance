/**
 * Parser for CB-AdES signatures per ETSI TS 119 152-1 v1.1.1.
 *
 * A CB-AdES signature is a COSE_Sign1 (tag 18) or COSE_Sign (tag 98)
 * message (RFC 9052), tagged or untagged:
 *
 *   [protected_bstr, unprotected_map, payload_bstr / nil, signature(s)]
 *
 * The CB-AdES header parameters live in one "layer": the body of a
 * COSE_Sign1, or a COSE_Signature of a COSE_Sign (clause 4.4). The
 * unsigned properties are the elements of the uHeaders array (label 268)
 * in the unprotected header of that layer; each element is a byte string
 * that wraps a CBOR map with one member (clause 5.3.1).
 *
 * Only the structure is decoded. Signature values and time-stamp tokens
 * are not verified. Problems inside uHeaders do not throw: they are kept
 * in `unsignedProblems` so that checks can report them per control.
 */

import { Decoder, Tag } from 'cbor-x';
import { bytesFromString } from './mdoc';
import { ParseError } from './sd-jwt-vc';

export type CborMap = Map<unknown, unknown>;

/** Header parameter labels of RFC 9052, RFC 9360 and ETSI TS 119 152-1 table 1. */
export const CB_ADES_LABELS = {
  alg: 1,
  crit: 2,
  contentType: 3,
  kid: 4,
  cwtClaims: 15,
  x5chain: 33,
  x5t: 34,
  x5u: 35,
  x5ts: 261,
  srCms: 262,
  sigPl: 263,
  srAts: 264,
  adoTst: 265,
  sigPId: 266,
  sigD: 267,
  uHeaders: 268,
} as const;

/** The iat claim (RFC 8392) inside the CWT claims header parameter. */
export const CWT_IAT = 6;

/** Labels of the uHeaders elements (ETSI TS 119 152-1 clause 5.3.1). */
export const CB_ADES_UNSIGNED_LABELS = {
  sigTst: 1,
  valData: 2,
  arcTst: 3,
  refs: 4,
  sigRTst: 5,
  rfsTst: 6,
  sigPSt: 7,
  counterSignature: 11,
  counterSignature0: 12,
} as const;

export interface CoseLayer {
  protectedBytes: Uint8Array;
  protected: CborMap;
  unprotected: CborMap;
  signature: Uint8Array;
}

export interface UnsignedElement {
  label: unknown;
  value: unknown;
}

export interface ParsedCbAdes {
  structure: 'COSE_Sign1' | 'COSE_Sign';
  tagged: boolean;
  /** Protected and unprotected header of the message body. */
  body: Omit<CoseLayer, 'signature'>;
  /** null for a detached payload. */
  payload: Uint8Array | null;
  /**
   * The layer that carries the CB-AdES header parameters.
   * shortcut: a COSE_Sign is assessed on its first signer only; add per-signer layers when multi-signer reports are needed.
   */
  layer: CoseLayer;
  signerCount: number;
  /** The decoded uHeaders elements; undefined when uHeaders is absent. */
  unsigned?: UnsignedElement[];
  unsignedProblems: string[];
}

const SIGN1_TAG = 18;
const SIGN_TAG = 98;

const decoder = new Decoder({ mapsAsObjects: false, useRecords: false });

function decode(bytes: Uint8Array): unknown {
  return decoder.decode(bytes as Buffer);
}

function isBytes(value: unknown): value is Uint8Array {
  return value instanceof Uint8Array;
}

function decodeProtected(bstr: unknown, what: string): CborMap {
  if (!isBytes(bstr)) throw new ParseError(`${what} protected header must be a byte string`);
  if (bstr.length === 0) return new Map();
  let value: unknown;
  try {
    value = decode(bstr);
  } catch (err) {
    throw new ParseError(`${what} protected header is not CBOR: ${(err as Error).message}`);
  }
  if (!(value instanceof Map)) throw new ParseError(`${what} protected header must encode a map`);
  return value;
}

function unprotectedMap(value: unknown, what: string): CborMap {
  if (!(value instanceof Map)) throw new ParseError(`${what} unprotected header must be a map`);
  return value;
}

function decodeUnsigned(layer: CborMap): Pick<ParsedCbAdes, 'unsigned' | 'unsignedProblems'> {
  const raw = layer.get(CB_ADES_LABELS.uHeaders);
  if (raw === undefined) return { unsigned: undefined, unsignedProblems: [] };
  if (!Array.isArray(raw)) return { unsigned: [], unsignedProblems: ['uHeaders is not an array'] };
  const unsigned: UnsignedElement[] = [];
  const unsignedProblems: string[] = [];
  raw.forEach((element: unknown, i) => {
    if (!isBytes(element)) {
      unsignedProblems.push(`uHeaders element ${i} is not a byte string`);
      return;
    }
    let map: unknown;
    try {
      map = decode(element);
    } catch {
      unsignedProblems.push(`uHeaders element ${i} does not wrap valid CBOR`);
      return;
    }
    if (!(map instanceof Map) || map.size !== 1) {
      unsignedProblems.push(`uHeaders element ${i} is not a map with one member`);
      return;
    }
    const [label, value] = map.entries().next().value as [unknown, unknown];
    unsigned.push({ label, value });
  });
  return { unsigned, unsignedProblems };
}

export function parseCbAdes(input: string | Uint8Array): ParsedCbAdes {
  const bytes = typeof input === 'string' ? bytesFromString(input) : input;
  if (!isBytes(bytes) || bytes.length === 0) {
    throw new ParseError('CB-AdES input must be non-empty bytes');
  }
  let item: unknown;
  try {
    item = decode(bytes);
  } catch (err) {
    throw new ParseError(`CB-AdES CBOR could not be decoded: ${(err as Error).message}`);
  }
  let tag: number | undefined;
  if (item instanceof Tag) {
    tag = item.tag;
    if (tag !== SIGN1_TAG && tag !== SIGN_TAG) {
      throw new ParseError(`CBOR tag ${tag} is not a COSE_Sign1 (18) or COSE_Sign (98)`);
    }
    item = item.value;
  }
  if (!Array.isArray(item) || item.length !== 4) {
    throw new ParseError('A COSE signature is an array of four elements');
  }
  const [protectedBstr, unprotected, payload, last] = item as unknown[];
  if (payload !== null && !isBytes(payload)) {
    throw new ParseError('The COSE payload must be a byte string or nil');
  }
  const body = {
    protectedBytes: protectedBstr as Uint8Array,
    protected: decodeProtected(protectedBstr, 'The body'),
    unprotected: unprotectedMap(unprotected, 'The body'),
  };

  // An untagged array is a COSE_Sign1 when its last element is the signature bytes.
  if (tag === SIGN1_TAG || (tag === undefined && isBytes(last))) {
    if (!isBytes(last)) throw new ParseError('The COSE_Sign1 signature must be a byte string');
    const layer = { ...body, signature: last };
    return {
      structure: 'COSE_Sign1',
      tagged: tag !== undefined,
      body,
      payload,
      layer,
      signerCount: 1,
      ...decodeUnsigned(layer.unprotected),
    };
  }

  if (!Array.isArray(last) || last.length === 0) {
    throw new ParseError('The COSE_Sign signatures must be a non-empty array');
  }
  const first: unknown = last[0];
  if (!Array.isArray(first) || first.length !== 3 || !isBytes(first[2])) {
    throw new ParseError('A COSE_Signature is an array of three elements');
  }
  const layer = {
    protectedBytes: first[0] as Uint8Array,
    protected: decodeProtected(first[0], 'The signer'),
    unprotected: unprotectedMap(first[1], 'The signer'),
    signature: first[2] as Uint8Array,
  };
  return {
    structure: 'COSE_Sign',
    tagged: tag !== undefined,
    body,
    payload,
    layer,
    signerCount: last.length,
    ...decodeUnsigned(layer.unprotected),
  };
}
