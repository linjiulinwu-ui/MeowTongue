export interface Entry {
  readonly glyphs: string;
  readonly meaning: string;
  readonly index: number | null;
  readonly pinyin: string;
  readonly bits: string;
  readonly codepoint?: string;
  readonly notes: string;
}

export interface Info {
  readonly sdkVersion: string;
  readonly dictionaryVersion: string;
  readonly dictionarySha256: string;
  readonly audioProfile: string;
  readonly signs: number;
  readonly words: number;
  readonly rate: number;
  readonly fontFamily: string;
}

export const info: Info;
export const entries: ReadonlyArray<Entry>;
export const words: ReadonlyArray<Entry>;
export function search(query: string, options?: {limit?: number; offset?: number}): Entry[];
export function compose(terms: readonly string[]): string;
export function identify(text: string): Entry[];
export function encode(text: string): string;
export function decode(bits: string): string;
export function pack(text: string): Uint8Array;
export function unpack(bytes: Uint8Array): string;
export function renderWav(text: string): Uint8Array;

declare const sdk: {
  info: typeof info; entries: typeof entries; words: typeof words; search: typeof search;
  compose: typeof compose; identify: typeof identify; encode: typeof encode; decode: typeof decode;
  pack: typeof pack; unpack: typeof unpack; renderWav: typeof renderWav;
};
export default sdk;
