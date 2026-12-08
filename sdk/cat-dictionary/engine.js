/* The build inserts the frozen manifest, dictionary and lossless PCM templates. */
function makeCatDictionary(data) {
  const rate = data.info.rate;
  const entries = data.entries.map(entry => Object.freeze(entry));
  const words = data.words.map(word => Object.freeze(word));
  const rows = [...entries, ...words];
  const glyphIndex = new Map(entries.map(entry => [entry.glyphs, entry]));
  const numberIndex = new Map(entries.map(entry => [entry.index - 1, entry]));
  const readings = new Map(entries.map(entry => [entry.glyphs, entry.pinyin.split("-")]));
  const audio = new Map();

  function identify(text) {
    if (typeof text !== "string") throw new TypeError("Expected cat glyph text");
    return Array.from(text, glyph => {
      const entry = glyphIndex.get(glyph);
      if (!entry) throw new RangeError(`Unknown cat glyph U+${glyph.codePointAt(0).toString(16).toUpperCase()}`);
      return entry;
    });
  }

  function search(query, {limit = 30, offset = 0} = {}) {
    if (typeof query !== "string") throw new TypeError("Expected a query string");
    if (!Number.isSafeInteger(limit) || !Number.isSafeInteger(offset) || limit < 0 || offset < 0) {
      throw new RangeError("limit and offset must be nonnegative integers");
    }
    const term = query.trim().toLowerCase();
    const reading = term.replace(/[\s-]/g, "");
    const bits = term.replace(/\s/g, "");
    const index = /^#?\d{1,4}$/.test(term) ? Number(term.replace("#", "")) : -1;
    const latin = /^[a-z~]+$/.test(reading);
    const matches = rows.map(entry => {
      const sound = entry.pinyin.replace(/[\s-]/g, "");
      if (entry.meaning === term || entry.glyphs === term || entry.index === index ||
          entry.bits === bits || (latin && sound === reading)) return {entry, priority: 0};
      if (entry.meaning.startsWith(term) || (latin && sound.startsWith(reading))) return {entry, priority: 1};
      if (entry.meaning.includes(term) || entry.glyphs.includes(term)) return {entry, priority: 2};
      return {entry, priority: 3};
    }).filter(item => item.priority < 3).sort((a, b) => a.priority - b.priority);
    return matches.slice(offset, offset + limit).map(item => item.entry);
  }

  function compose(terms) {
    if (!Array.isArray(terms)) throw new TypeError("Expected an array of exact Chinese dictionary terms");
    return terms.map(term => {
      const matches = rows.filter(row => row.meaning === term);
      const spellings = new Set(matches.map(row => row.glyphs));
      if (spellings.size !== 1) throw new RangeError(`Unknown or ambiguous term: ${term}`);
      return matches[0].glyphs;
    }).join("");
  }

  function encode(text) {
    return identify(text).map(entry => entry.bits).join("");
  }

  function decode(bits) {
    if (typeof bits !== "string") throw new TypeError("Expected a bit string");
    bits = bits.replace(/\s/g, "");
    if (bits.length % 12 || /[^01]/.test(bits)) throw new RangeError("Expected complete 12-bit codes");
    let text = "";
    for (let start = 0; start < bits.length; start += 12) {
      const number = parseInt(bits.slice(start, start + 12), 2);
      const entry = numberIndex.get(number);
      if (!entry) throw new RangeError(`Unassigned code: ${number}`);
      text += entry.glyphs;
    }
    return text;
  }

  function pack(text) {
    const bits = encode(text);
    const padded = bits.padEnd(Math.ceil(bits.length / 8) * 8, "0");
    return Uint8Array.from(padded.match(/.{8}/g) || [], byte => parseInt(byte, 2));
  }

  function unpack(bytes) {
    if (!(bytes instanceof Uint8Array)) throw new TypeError("Expected Uint8Array bytes");
    const bits = Array.from(bytes, byte => byte.toString(2).padStart(8, "0")).join("");
    const remainder = bits.length % 12;
    if ((remainder !== 0 && remainder !== 4) || (remainder === 4 && !bits.endsWith("0000"))) {
      throw new RangeError("Invalid 12-bit packing or padding");
    }
    return decode(remainder ? bits.slice(0, -remainder) : bits);
  }

  function pcm(syllable) {
    if (!audio.has(syllable)) {
      const encoded = data.clips[syllable];
      audio.set(syllable, Uint8Array.from(atob(encoded), char => char.charCodeAt(0)));
    }
    return audio.get(syllable);
  }

  function renderWav(text) {
    const letters = identify(text);
    if (!letters.length) throw new RangeError("Expected nonempty cat glyph text");
    const chunks = [];
    let offset = 0;
    for (const [index, entry] of letters.entries()) {
      if (index) offset += data.wordGap;
      for (const syllable of readings.get(entry.glyphs)) {
        const clip = pcm(syllable);
        chunks.push({clip, offset});
        offset += clip.length + data.gap;
      }
      offset -= data.gap;
    }
    const result = new Uint8Array(44 + offset);
    const header = new DataView(result.buffer);
    for (const [start, value] of [[0, "RIFF"], [8, "WAVE"], [12, "fmt "], [36, "data"]]) {
      for (let i = 0; i < value.length; i++) result[start + i] = value.charCodeAt(i);
    }
    for (const [start, value] of [[4, offset + 36], [16, 16], [24, rate], [28, rate * 2], [40, offset]]) {
      header.setUint32(start, value, true);
    }
    for (const [start, value] of [[20, 1], [22, 1], [32, 2], [34, 16]]) {
      header.setUint16(start, value, true);
    }
    for (const chunk of chunks) result.set(chunk.clip, 44 + chunk.offset);
    return result;
  }

  return Object.freeze({
    info: Object.freeze(data.info), entries: Object.freeze(entries), words: Object.freeze(words),
    search, compose, identify, encode, decode, pack, unpack, renderWav,
  });
}
