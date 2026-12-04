// The household cap ends on a whole block (home_cut.js): the rule in its header.
const assert = require("assert");
const { trimHomeCut } = require("../home_cut.js");

// fill orders 1..n with the array each panel belongs to
const roof = (...blocks) => {
  const m = new Map(); let o = 0;
  blocks.forEach(([arr, n]) => { for (let i = 0; i < n; i++) m.set(++o, arr); });
  return m;
};
let n = 0;
const t = (name, fn) => { fn(); n++; };

t("24 Panorama Terrace: 15 + 12 sunny, then the shady array; the 28th is a lone panel", () =>
  assert.strictEqual(trimHomeCut(roof([1, 15], [2, 12], [4, 11], [3, 19]), 28), 27));
t("a run of three is trimmed", () =>
  assert.strictEqual(trimHomeCut(roof([1, 25], [2, 10]), 28), 25));
t("a run of four stays", () =>
  assert.strictEqual(trimHomeCut(roof([1, 24], [2, 10]), 28), null));
t("the cut ending a block stays", () =>
  assert.strictEqual(trimHomeCut(roof([1, 28], [2, 10]), 28), null));
t("one array across the cap stays", () =>
  assert.strictEqual(trimHomeCut(roof([1, 40]), 28), null));
t("a small whole block inside the cap stays", () =>
  assert.strictEqual(trimHomeCut(roof([1, 25], [2, 3], [3, 10]), 28), null));
t("a roof of exactly the cap stays", () =>
  assert.strictEqual(trimHomeCut(roof([1, 26], [2, 2]), 28), null));
t("panels not loaded yet: undecided", () => {
  const m = roof([1, 26], [2, 10]); m.delete(27);
  assert.strictEqual(trimHomeCut(m, 28), null);
});
console.log(`home cut: ${n} checks passed`);
