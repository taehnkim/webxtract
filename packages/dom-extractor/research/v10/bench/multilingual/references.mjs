// The 545-page WebMainBench dataset provides Markdown references.
import { readFileSync } from "node:fs";
import { plain } from "../compatibility.mjs";
const markdown = JSON.parse(readFileSync(0, "utf8"));
process.stdout.write(JSON.stringify(markdown.map(text => plain(text))));
