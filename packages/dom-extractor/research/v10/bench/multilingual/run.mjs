// Run either a frozen baseline or a candidate. Fail the run on any extraction error.
import { resolve } from "node:path";
import { lines } from "../../lines.mjs";
const [bundle, corpus] = process.argv.slice(2);
const { extract } = await import(resolve(bundle));
for await (const line of lines(corpus)) {
  const { id, url, html } = JSON.parse(line);
  const { bodyText: b, title: t, authors: a, publishedAt: d } =
    await extract(html, { url, formats: ["text"] });
  console.log(JSON.stringify({ id, b, t, a, d }));
}
