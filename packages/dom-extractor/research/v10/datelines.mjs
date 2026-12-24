// Emit visible date candidates from the same parser as production.
// Input must be a training split. Never use missing dates as negatives.
import { reference } from "./reference.mjs";
import { lines } from "./lines.mjs";
const { features } = await reference("features.js");
for await (const line of lines(process.argv[2])) {
  const { html, url, site, gold } = JSON.parse(line);
  if (!gold) continue;
  if (!site || !/^\d{4}-\d\d-\d\d$/.test(gold)) throw Error("Expected a site and ISO day");
  const { date } = features(html, false, url);
  if (!date.some(c => c.value === gold)) continue;
  for (const c of date) {
    if (c.x.length !== 51 || !c.x.every(Number.isFinite)) throw Error("Bad date input");
    console.log(JSON.stringify([c.x, +(c.value === gold), site]));
  }
}
