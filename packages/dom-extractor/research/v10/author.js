// Candidate sources carry evidence rather than imposing a source priority.
// Aggregate repeated identities before extracting relative features.
const splitNames = /\s+(?:and|&)\s+|\s*[,;|·•]\s*/i;
const cue =
  /\b(?:(?:written|posted|published|created|edited|contributed)\s+by|author(?:s)?|by|por|par|von|autor(?:a)?|auteur)\s*:?\s+/i;
const profile =
  /\/(?:authors?|people|contributors?|profile|writers?|users?)\/|\/@[^/]+/i;
const calendar =
  /\b(?:19|20)\d{2}\b|\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+\d/i;

export function bylines(meta, root, blocks, key) {
  const heading = root.find("h1")?.nodeId;
  const lead = blocks.find(
    (b) =>
      b.tag === "p" &&
      b.wordCount > 12 &&
      !b.context.isHidden &&
      !b.context.inNav,
  )?.element.nodeId;
  const end = blocks.at(-1)?.element.nodeId || 1;
  const dates = Array.from(root.findAll("time"), (n) => n.nodeId);
  const people = new Map();
  let hasLabel = false;
  function add(s, source, n, labeled = false) {
    if (!s || s.length > 400 || /^(?:https?:|\/)/.test(s)) return;
    const context = n?.context;
    // Preserve literal names in structured metadata, including surnames
    // beginning with a preposition. Translate only visible credit labels.
    const raw = s
      .trim()
      .replace(
        /^(?:(?:written|posted|created|published|contributed)\s+by|authors?|by)\b\s*[:\-]?\s*/i,
        "",
      ).replace(/^(?:por|par|von|autor(?:a)?|auteur)\b\s*[:\-]?\s*/i,
        prefix => n && (source === 7 || source === 8 || source === 6 ||
          context.extractionClassFlags.has("byline")) ? "" : prefix);
    for (let v of raw.split(splitNames)) {
      v = v
        .replace(
          /^(?:and |& )|\s+(?:on|at)\s+(?=(?:\d|[A-Z][a-z]+\s+\d)).*$/gi,
          "",
        )
        .replace(/^[\s:·\[(]+|[\s\])]+$/g, "")
        .replace(/\s+/g, " ")
        .trim();
      if ((source === 6 || source === 7 || source === 8) &&
          /\d{1,2}h\d\d\b|\d\d:\d\d|\b(?:19|20)\d\d\b/.test(v)) continue;
      if (v.length > 110 || !/\p{L}/u.test(v)) continue;
      const k = key(v);
      let z = people.get(k);
      if (!z) {
        z = {
          value: v,
          bits: Array(23).fill(0),
          hits: 0,
          visible: 0,
          clean: 0,
          credit: 0,
          first: Infinity,
          near: Infinity,
          time: Infinity,
          prior: 0,
          comment: 0,
          by: 0,
          link: 0,
          linkedName: 0,
          sig: 0,
        };
        people.set(k, z);
      }
      if (labeled) hasLabel = z.labeled = true;
      z.bits[source] = 1;
      z.hits++;
      if (!n) continue;
      const id = n.nodeId;
      z.first = Math.min(z.first, id);
      if (heading) z.near = Math.min(z.near, Math.abs(id - heading));
      if (lead) z.prior += +(id < lead);
      for (let t = 0; t < Math.min(12, dates.length); t++)
        z.time = Math.min(z.time, Math.abs(id - dates[t]));
      if (!context.isHidden) z.visible++;
      const chrome = context.chromeClassFlags;
      if (!chrome.size && !context.inNav && !context.inFooter) z.clean++;
      if (chrome.has("comment")) z.comment++;
      if (n.tag === "a") z.link++;
      const label = n.parent?.children;
      const prev = label?.[label.indexOf(n) - 1];
      if (labeled || cue.test(s) || (typeof prev === "string" && /\b(?:by|por|par|von)\s*$/i.test(prev)))
        z.by++;
      if (profile.test(n.attrs.href)) z.linkedName++;
      if (
        labeled || context.extractionClassFlags.has("byline") ||
        context.extractionClassFlags.has("author")
      )
        z.credit++;
      if (labeled || n.attrs.rel === "author" || n.attrs.itemprop === "author") z.sig++;
    }
  }
  for (const r of meta.jsonldArticles)
    for (const v of r.authors)
      add(
        v.name,
        v.entityType === "Person" ? 0 : v.entityType === "Organization" ? 1 : 2,
      );
  for (const a of meta.metaAuthors) if (!a.isUrl) add(a.value, 3);
  if (meta.ogSiteName) add(meta.ogSiteName, 18);
  for (const n of root.order) {
    const a = n.attrs;
    if (
      n.tag === "meta" &&
      /(?:^|\s|:)author(?:\s|$)|^creator\b/i.test(
        a.itemprop || a.property || a.name,
      )
    )
      add(a.content, 9);
    if (n.tag === "h1" && a["data-author"] && !n.context.isHidden)
      add(a["data-author"], 4, n, true);
    if (n.tag === "a" && /^mailto:/i.test(a.href)) add(n.readableText(), 19, n);
    if (
      n.tag === "meta" &&
      /^(?:fediverse:creator|twitter:site|byl|byline|dc.creator.name)$/i.test(
        a.name || a.property,
      )
    )
      add(a.content, 20);
    if (
      n.tag === "a" &&
      (a.href === "/" || a.href === "./") &&
      n.context.inHeader
    )
      add(n.readableText(), 21, n);
    if (n.tag === "a" && /\bme\b/i.test(a.rel)) add(n.readableText(), 14, n);
    if (
      a.itemprop === "name" &&
      n
        .ancestors()
        .some(
          (q) =>
            q.attrs.itemprop === "author" || q.attrs.itemprop === "creator",
        )
    )
      add(a.content || n.readableText(), 15, n);
    if (
      n.tag === "img" &&
      a.alt &&
      /avatar|author|profile/i.test(a.class || a.src)
    )
      add(
        a.alt.replace(/^(?:avatar|photo|portrait)(?: of| for)?\s+/i, ""),
        16,
        n,
      );
    if (n.tag === "meta" && a.name === "twitter:creator") add(a.content, 10);
    if (a.rel === "author" || a.itemprop === "author")
      add(a.content || n.readableText(), 4, n);
    if (n.tag === "a" && profile.test(a.href)) add(n.readableText(), 5, n);
    const f = n.context.extractionClassFlags;
    if (
      /^(?:a|span|b|strong|small|address|em|i)$/.test(n.tag) &&
      (f.has("author") || f.has("byline"))
    )
      add(n.readableText(), 6, n);
    if (
      n.tag === "a" &&
      a.title &&
      /^(?:posts|articles|more)\s+by\s/i.test(a.title)
    )
      add(a.title.replace(/^.*?\bby\s+/i, ""), 11, n);
  }
  for (const b of blocks) {
    if (b.text.length > 220) continue;
    const s = b.text,
      n = b.element,
      f = b.context.extractionClassFlags;
    if (f.has("author") || f.has("byline")) add(s, 7, n);
    // Explicit credit labels can be attached to the name without whitespace.
    const label = /^(?:作者|著者|筆者|記者|记者|글쓴이|기자|작성자|автор|الكاتب|بقلم)\s*[:：]\s*([\p{L}\p{M} .’'-]{2,55})(?:$|\n|[|•])/iu.exec(s);
    if (!b.isHidden && !b.context.inNav && !b.context.inFooter &&
        !b.context.chromeClassFlags.has("comment") && !b.context.inAside &&
        !b.context.inCode && !b.context.inForm && !b.context.inBlockquote) {
      // A short Korean reporter signature can stand alone in a list
      // or be followed by the reporter's address.
      const reporter = /^([가-힣]{2,5})\s*기자(?:\s+[\w.+-]+@[\w.-]+)?$/.exec(s);
      const nearby = f.has("author") || f.has("byline") ||
        heading && Math.abs(heading - n.nodeId) < 24;
      const credit = (nearby || b.context.inHeader || !heading && !lead ||
        lead && n.nodeId < lead) && (label?.[1] || reporter?.[1]);
      if (credit && credit.trim() && !/[.!?]$/.test(credit)) {
        add(credit, 4, n, true);
        const raw = people.get(key(s));
        if (raw && !raw.bits.slice(0, 5).some(Boolean)) people.delete(key(s));
        continue;
      }
    }
    const copy =
      /(?:©|copyright)\s*(?:\(c\)\s*)?(?:\d{4}(?:\s*[-–]\s*\d{2,4})?\s*)?([\p{L}][\p{L}\p{M}\x27’ -]{1,70}?)(?:[.,|•]|\s+all rights|$)/iu.exec(
        s,
      );
    if (copy) add(copy[1], 22, n);
    // In running prose “by” frequently introduces a means or method.
    const match = cue.exec(s);
    const m =
      match &&
      (!match.index ||
        f.has("byline") ||
        f.has("author") ||
        calendar.test(s) ||
        /[|•·:—–-]\s*$/.test(s.slice(0, match.index)))
        ? match
        : null;
    if (m) {
      const rest = s.slice(m.index + m[0].length);
      // A short standalone credit ends at a line break, before contact
      // links or other header controls.
      const line = !m.index && !b.isHidden && !b.context.inNav &&
        !b.context.inFooter && !b.context.chromeClassFlags.has("comment") &&
        /^(\p{Lu}[\p{L}’'-]+(?: \p{Lu}[\p{L}’'-]+){1,3})\n/u.exec(rest);
      if (line) add(line[1], 8, n, true);
      else add(rest, 8, n);
    }
    if (b.wordCount <= 5 && b.wordCount > 1 && /^[\p{L}\p{M} .’'-]+$/u.test(s))
      add(s, 12, n);
    if (m || f.has("author") || f.has("byline") || calendar.test(s)) {
      for (const child of n.children) {
        if (typeof child === "string" && child.trim() && child.trim() !== s)
          add(child, 17, n);
      }
    }
    if ((m || f.has("author") || f.has("byline")) && calendar.test(s)) {
      const date = s.match(/(?:\d{4}\s*[-–—·|,]?\s*)([^\d]+)$/);
      if (date) add(date[1], 13, n);
    }
  }
  // A masthead link is a weak fallback. Retain it alongside a named
  // contributor only if it has independent credit evidence.
  if (hasLabel) {
    for (const [k, z] of people) {
      if (z.bits[21] && !z.by && !z.sig && !z.credit && !z.linkedName &&
          !z.bits.slice(0, 6).some(Boolean)) people.delete(k);
    }
  }
  // Prefer a byline's linked name over a longer copy including controls.
  // Restrict this to names with an explicit cue and visible credit markup.
  for (const z of people.values()) {
    if (!z.by || !z.credit || !z.link || z.near >= 24 || !z.visible || z.comment ||
        !/^[\p{L}\p{M} .’'-]{2,65}$/u.test(z.value)) continue;
    z.bits[8] = 1;
    for (const [k, other] of people) {
      if (other.by && !other.link && !other.sig && !other.bits.slice(0, 5).some(Boolean) && other.credit &&
          other.value.startsWith(z.value + " ")) people.delete(k);
    }
  }
  const all = [...people.values()],
    maxHits = all.reduce((m, v) => Math.max(m, v.hits), 1);
  const brand = key(meta.ogSiteName),
    title = key(meta.pageTitle);
  const levels = all.map((z) => z.bits.reduce((a, b) => a + b, 0)),
    maxLevels = levels.reduce((a, b) => Math.max(a, b), 0);
  const leads = all.map((z) => Math.min(z.near, z.time));
  const closest = Math.min(Infinity, ...leads);
  const earliest = all.findIndex(
    (z) => z.credit || z.by || z.sig || z.linkedName,
  );
  const count = (j) => all.reduce((n, z) => n + z.bits[j], 0);
  const c0 = count(0), c3 = count(3), c5 = count(5), c6 = count(6), c8 = count(8);
  const named = all.filter((z) => z.bits.slice(0, 5).some(Boolean)).length;
  return all.map((z, i) => {
    const s = z.value,
      k = key(s);
    const dist = (x) => (Number.isFinite(x) ? x : -1);
    return {
      value: s,
      labeled: z.labeled,
      x: [
        ...z.bits,
        leads[i] === closest,
        i === earliest,
        c0,
        c3,
        c5,
        c6,
        c8,
        z.hits,
        levels[i],
        i,
        all.length,
        s.length,
        s.split(" ").length,
        /\d/.test(s),
        /[|@/:]/.test(s),
        /^\p{Lu}/u.test(s),
        /^\p{Lu}[\p{L}’'-]+ \p{Lu}/u.test(s),
        calendar.test(s),
        k === brand,
        title.includes(k),
        z.hits / maxHits,
        levels[i] - maxLevels,
        named,
        !!brand && brand.includes(k),
        !!brand && k.includes(brand),
        /^@/.test(s),
        z.bits[18] && z.visible > 0,
        z.visible,
        z.clean,
        z.credit,
        z.comment,
        z.by,
        z.prior,
        z.link,
        z.linkedName,
        z.sig,
        dist(z.near),
        dist(z.time),
        dist(z.first),
        dist(z.first) / end,
        z.clean / z.hits,
        z.comment / z.hits,
        !!lead,
        !!heading,
        /\b(?:team|staff|editorial|editors?|news|blog|support)\b/i.test(s),
        /[.!?]$/.test(s),
        /^[\p{L}\p{M}\s.'’-]+$/u.test(s),
      ].map(Number),
    };
  });
}
