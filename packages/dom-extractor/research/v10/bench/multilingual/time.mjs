// Interleave extraction at the page level. Measure neither I/O nor scoring.
import { resolve } from "node:path";
import { createHash } from "node:crypto";
import { lines } from "../../lines.mjs";

const [base, candidate, corpus] = process.argv.slice(2);
const models = await Promise.all([base, candidate].map(path => import(resolve(path))));
const pages = [];
for await (const line of lines(corpus)) {
  const { html, url, id, lang } = JSON.parse(line);
  const rank = createHash("sha256").update("wx8timing" + id).digest("hex");
  pages.push({ html, url, id, lang, rank });
}
const counts = {};
const sample = pages.sort((a,b) => a.rank.localeCompare(b.rank)).filter(({lang}) =>
  (counts[lang] = (counts[lang] || 0) + 1) <= 50);
const quantile = (xs, q = 0.5) =>
  [...xs].sort((a,b) => a-b)[Math.ceil(xs.length * q) - 1];
for (const format of ["text","markdown"]) {
  const samples = sample.map(() => [[], []]);
  async function run(i, turn, warm = false) {
    const { html, url } = sample[i];
    const options = { url, formats: [format] };
    for (let j = 0; j < 2; j++) {
      const k = (i + turn + j) & 1;
      const start = performance.now();
      await models[k].extract(html, options);
      const ms = performance.now() - start;
      if (!warm) samples[i][k].push(ms);
    }
  }
  for (let i = 0; i < 48; i++) await run(i % sample.length, 0, true);
  for (let t = 0; t < 5; t++) {
    for (let j = 0; j < sample.length; j++)
      await run(t % 2 ? sample.length - j - 1 : j, t);
  }
  const values = samples.map(times => times.map(list => quantile(list)));
  const percentiles = [0.5,0.9,0.95].map(q => [0,1].map(k =>
    quantile(values.map(row => row[k]), q)));
  console.log(JSON.stringify({ format, percentiles, values, ids: sample.map(x => x.id) }));
}
