// Person credits in CJK scripts often lack case and word boundaries.
// Never include publisher IDs, names or URL strings in the model vector.
export function signatures({ blocks, meta, author }, training = false) {
  if (!/[一-鿿가-힣ぁ-ヿ]/.test(meta.ogTitle || meta.pageTitle || blocks.find(b => b.tag === "h1")?.text || blocks[0]?.text))
    return [];
  const names = new Map();
  // Slots 0–5 encode list membership, length, article/main containment,
  // site identity and direct evidence. Slots 6–9 record the sources:
  // profile link, reporter signature, labeled author and base candidate.
  function add(s, b, role, explicit = false) {
    for (const v of s.trim().split(/[、，,\s]+/)) {
      if (!/^[一-鿿가-힣]{2,5}$/.test(v) || /닷컴$|记者$|并摄$|记者会|^(综合报道|綜合報導|会見|表示|报道|편집부|본인|취재|오늘의|사진|이메일)$/.test(v)) continue;
      const n = names.get(v) || {value: v, x: Array(10).fill(0)};
      const x = n.x;
      x[0] |= +(b?.tag === "li");
      x[1] = v.length;
      x[2] |= +!!b?.context.inArticle;
      x[3] |= +!!b?.context.inMain;
      x[4] = +(meta.ogSiteName === v);
      x[5] |= +explicit;
      x[role] = 1;
      names.set(v,n);
    }
  }
  // Only the training set needs additional distractors. Do not let the
  // presence of a name in the original model act as negative evidence.
  if (training) {
    for (const c of author) if (c.value.length < 12) add(c.value, null, 9);
  }
  for (const b of blocks) {
    const c = b.context;
    if (b.isHidden || c.inNav || c.inAside || c.inFooter || c.inCode || c.inBlockquote ||
        c.chromeClassFlags.has("comment") || b.tag === "figcaption" || /^h\d$/.test(b.tag)) continue;
    const s = b.text;
    if (s.length < 2 || /photo|caption/i.test(b.element.attrs.class)) continue;
    // Japanese news agencies often put a short credit in parentheses.
    const dispatch = /（([一-鿿]{2,5})記者報告）/.exec(s);
    if (dispatch) add(dispatch[1], b, 7, true);
    if (s.length <= 5 && /^[一-鿿]+$/.test(s) &&
        /\/reporter\//i.test(b.element.attrs.href || b.element.find("a")?.attrs.href))
      add(s, b, 6, true);
    if (!/记者|記者|作者|著者|撰文|編譯|기자|특파원|@|報導|筆者/.test(s)) continue;
    // Leave the location out of an agency dateline.
    const report = /^（[一-鿿]{1,6}記者([一-鿿]{2,4}?)(?:台北|台中|新北|台南|高雄|[一-鿿]{2}[縣市])\d+日專?電）/.exec(s);
    if (report) add(report[1], b, 7, true);
    // A contact card or a trailing email can corroborate a reporter.
    if (/^기자/.test(s) && s.length < 60 && /\/journalist\//i.test(b.element.find("a")?.attrs.href))
      add(s.replace(/^기자 */, ""), b, 7, true);
    for (const m of s.matchAll(/(?:^|[\s=\]])([가-힣]{2,5}?)\s*(?:(?:(?:인턴|선임|전문|[가-힣]+선임|[가-힣]+닷컴) ?)?(?:기자|특파원)(?=$|\s*(?:=|메일|[\w.+-]+@))|\([\w.+-]+@)/g)) {
      add(m[1], b, 7, /@|메일|기자\s*=/.test(s) || b.tag === "li" || c.inMain || s[m.index] === "=");
    }
    // Keep Japanese family and given names together in the base path.
    const by = /^(?:撰文|作者|著者|筆者|记者|記者)\s*[:：]\s*(?:记者 )?([一-鿿]{2,5}(?:[、，, ]+[一-鿿]{2,5})*)/.exec(s);
    if (by && !/[一-鿿ぁ-ヿ]/.test(s[by[0].length]) &&
        !(/^[著筆]者|[ぁ-ヿ]/.test(s + meta.pageTitle) && by[1].includes(" "))) {
      add(by[1], b, 8, true);
      continue;
    }
    // A plain mention of a reporter in prose is not a credit.
    if (/^[一-鿿]{1,8}记者[：:]/.test(s)) continue;
    for (const m of s.matchAll(/(?:^|[（(／]) *(?:[一-鿿]{0,7}?记者|記者|編譯)[：: ]*([一-鿿]{2,5}(?:[、，, ]+[一-鿿]{2,5})*)(?=$|[）)（(；／\n])/g))
      add(m[1], b, 7, true);
    const m = /^([一-鿿]{2,4}(?: [一-鿿]{2,4})*) (?:綜合)?報導\s*[/／]/.exec(s);
    if (m) add(m[1], b, 7, true);
  }
  return [...names.values()];
}
