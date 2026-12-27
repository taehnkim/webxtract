// JSON strings are double-quoted YAML scalars. Escape
// the remaining YAML control characters and line breaks, including NEL.
function quote(text) {
  return JSON.stringify(text).replace(/[\x7f-\x9f\u2028\u2029\ufffe\uffff]/g,
    c => "\\u" + c.charCodeAt(0).toString(16).padStart(4, "0"));
}

const fields = ["title", "author", "site", "published", "source", "domain", "language", "word_count"];
const record = value => value != null && typeof value === "object" &&
  [Object.prototype, null].includes(Object.getPrototypeOf(value));
const scalar = value => typeof value === "string" || typeof value === "boolean" || Number.isFinite(value);

function outputName(rename, key) {
  return Object.hasOwn(rename, key) ? rename[key] : key;
}

export function validateFrontmatter(option) {
  if (option === undefined || typeof option === "boolean") return;
  if (!record(option) || !Object.keys(option).length ||
      Object.keys(option).some(k => !["keys", "rename", "extra"].includes(k)))
    throw new TypeError("frontmatter must be a boolean or template");
  const { keys = fields, rename = {}, extra = {} } = option;
  if (!Array.isArray(keys) || !record(rename) || !record(extra) ||
      Object.keys(rename).some(k => !keys.includes(k)))
    throw new TypeError("Invalid frontmatter template");
  const names = new Set();
  function add(name) {
    if (typeof name !== "string" || !name.trim() || names.has(name))
      throw new TypeError("Invalid or duplicate frontmatter key");
    names.add(name);
  }
  for (const key of keys) {
    if (!fields.includes(key)) throw new TypeError("Unknown frontmatter field");
    add(outputName(rename, key));
  }
  for (const [name, value] of Object.entries(extra)) {
    add(name);
    if (!(Array.isArray(value) ? Array.from(value).every(scalar) : scalar(value)))
      throw new TypeError("Invalid frontmatter value");
  }
}

export function withFrontmatter(result, url, markdown, { keys = fields, rename = {}, extra = {} } = {}) {
  let source;
  if (url) {
    try {
      const page = new URL(url);
      if (/^https?:$/.test(page.protocol) && !page.username && !page.password)
        source = url;
    } catch {
      // A missing or invalid caller URL should not suppress the other fields.
    }
  }
  const { title, author, site, publishedAt: published, domain, language, wordCount } = result;
  const values = { title, author, site, published, source, domain, language, word_count: wordCount };
  let header = "";
  function append(name, value) {
    // Quote ambiguous YAML keys as well as punctuation and line breaks.
    const plain = /^[a-z_][\w-]*$/i.test(name) && !/^(y|n|yes|no|on|off|true|false|null)$/i.test(name);
    header += (plain ? name : quote(name)) + ": " + quote(value) + "\n";
  }
  for (const key of keys) {
    if (values[key] || values[key] === 0) append(outputName(rename, key), values[key]);
  }
  for (const [name, value] of Object.entries(extra)) append(name, value);
  return header ? "---\n" + header + "---\n\n" + markdown : markdown;
}
