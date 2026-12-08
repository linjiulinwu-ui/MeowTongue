import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFileSync} from "node:fs";
import {createRequire} from "node:module";
import cat, {search, compose} from "awlp-cat-dictionary";

const common = createRequire(import.meta.url)("awlp-cat-dictionary");
const expected = JSON.parse(readFileSync(process.argv[2], "utf8"));
const hash = bytes => createHash("sha256").update(bytes).digest("hex");
assert.deepEqual(common.info, cat.info);
assert.equal(cat.entries.length, 3000);
assert.equal(cat.words.length, 91);
assert.equal(expected.rows.length, 3091);

for (const [glyphs, bits, packedHex, pcmSha256] of expected.rows) {
  assert.equal(cat.encode(glyphs), bits);
  assert.equal(cat.decode(bits), glyphs);
  const packed = cat.pack(glyphs);
  assert.equal(Buffer.from(packed).toString("hex"), packedHex);
  assert.equal(cat.unpack(packed), glyphs);
  const wav = cat.renderWav(glyphs);
  assert.equal(Buffer.from(wav.subarray(0, 4)).toString("ascii"), "RIFF");
  assert.equal(new DataView(wav.buffer).getUint32(24, true), 24000);
  assert.equal(hash(wav.subarray(44)), pcmSha256, glyphs);
}
const text = compose(["幼猫", "猫窝", "内", "睡"]);
assert.equal(Buffer.from(common.pack(text)).toString("hex"), expected.example);
assert.equal(search("009")[0].meaning, "窝");
assert.equal(search("miau-miau-miau~")[0].meaning, "幼猫");
assert.equal(search("0000 0000 1000")[0].meaning, "窝");
assert.equal(search("猫窝")[0].glyphs.length, 2);
assert.deepEqual(search("猫", {offset: 1, limit: 2}), search("猫", {limit: 3}).slice(1));
assert.deepEqual(cat.identify(text).map(entry => entry.meaning), ["幼猫", "猫", "窝", "内", "睡"]);
assert.throws(() => cat.compose(["不存在的字"]), RangeError);
assert.throws(() => cat.pack("猫"), RangeError);
assert.throws(() => cat.decode("1"), RangeError);
assert.throws(() => cat.decode("111111111111"), RangeError);
assert.throws(() => cat.unpack(Uint8Array.of(0, 1)), RangeError);
assert.throws(() => cat.renderWav(""), RangeError);
console.log("Node ESM/CommonJS: 3091 encoded, packed and PCM records match the Python reference");
