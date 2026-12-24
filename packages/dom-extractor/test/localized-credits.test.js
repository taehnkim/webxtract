import assert from "node:assert/strict";
import test from "node:test";
import { extract } from "../dist/index.js";
import { parseDateString } from "../src/dates.js";

const title = "Notes from the regional housing survey";
const prose = "<p>" + ("This is an extended report about how engineers review infrastructure plans for neighborhoods and the city. ".repeat(6)) + "</p>";
const example = (credit, date) =>
  `<title>${title}</title><header>2026-06-15</header><article><h1>${title}</h1><p>${credit}</p><div>${date}</div>${prose}</article>`;

for (const [label, name, day] of [
  ["著者：", "田中花子", "２０２４年５月１２日"],
  ["作者：", "王芳", "2024年5月12日"],
  ["기자: ", "김지수", "2024년 5월 12일"],
  ["Автор: ", "Анна Петрова", "12 май 2024"],
  ["الكاتب: ", "أحمد سالم", "١٢ مايو ٢٠٢٤"],
  ["Von: ", "Klaus Kruger", "12. Mai 2024"],
  ["Par ", "Camille Dubois", "12 mai 2024"],
  ["Por ", "Carlos Ramos", "12 de maio de 2024"],
  ["Por ", "Carmen Díaz", "12 de mayo de 2024"],
  ["By ", "Jane Smith", "May 12, 2024"],
]) {
  test(`prefer ${day} beside the headline to a masthead clock`, async () => {
    const r = await extract(example(label + name, day));
    assert.equal(r.publishedAt, "2024-05-12");
    assert.equal(r.publishedAtRaw, day);
    assert.deepEqual(r.authors, [name]);
    assert.equal(r.title, title);
    assert.match(r.bodyText, /infrastructure plans/);
  });
}

test("localized dates preserve the original offsets and validate the day", () => {
  const raw = "تاريخ ٢٩ فبراير ٢٠٢٤";
  const parsed = parseDateString(raw);
  assert.equal(parsed.iso, "2024-02-29");
  assert.equal(raw.slice(parsed.start, parsed.end), "٢٩ فبراير ٢٠٢٤");
  assert.equal(parseDateString("٢٩ فبراير ٢٠٢٣"), null);
  assert.equal(parseDateString("2024. 12. 31.").iso, "2024-12-31");
});

test("keep machine-readable publication evidence ahead of nearby dates", async () => {
  const r = await extract('<meta property="article:published_time" content="2023-03-01">' +
    example("Par Jane Smith", "2 mars 2023"));
  assert.equal(r.publishedAt, "2023-03-01");
});

test("ignore localized author labels inside navigation", async () => {
  const r = await extract(`<nav><p>作者：王芳</p></nav><article><h1>${title}</h1>${prose}</article>`);
  assert.deepEqual(r.authors, []);
});

test("separate a date nested inside a headline", async () => {
  const r = await extract(`<article><h1><time>3 mars 2024</time><span class="title">${title}</span></h1>${prose}</article>`);
  assert.equal(r.title, title);
});

test("an explicit credit does not require a date or capitalization", async () => {
  for (const [credit, name] of [["김민수 기자", "김민수"], ["著者：山本花子<br>Blog: blog", "山本花子"], ["作者：木子", "木子"]]) {
    const html = `<title>${title}</title><article><h1>${title}</h1><p>${credit}</p>${prose}</article>`;
    for (const formats of [["text"], ["markdown"]]) {
      const doc = await extract(html, { formats });
      assert.deepEqual(doc.authors, [name]);
      assert.equal(doc.authorConfidences.length, 1);
    }
  }
});

test("prepositions in prose do not signify a byline", async () => {
  const html = `<article><h1>${title}</h1><p>Por ejemplo, una ciudad en el norte de España.</p>${prose}</article>`;
  assert.deepEqual((await extract(html)).authors, []);
});

test("a home link alone cannot displace an explicit writer credit", async () => {
  for (const [prefix, name] of [["作者：", "陈冰"], ["Автор: ", "София Смирнова"], ["작성자: ", "김지수"], ["الكاتب: ", "أحمد سالم"], ["By ", "Robert Smith"]]) {
    const html = `<header><h1><a href="/">Medical journal</a></h1><p>${prefix}${name}<br>More posts</p></header><article><h1>${title}</h1>${prose}</article>`;
    assert.deepEqual((await extract(html)).authors, [name]);
  }
});
