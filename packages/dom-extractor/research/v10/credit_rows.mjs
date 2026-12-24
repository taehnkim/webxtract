// Training uses the same candidate extractor as inference.
import { reference } from "./reference.mjs";
import { lines } from "./lines.mjs";
import { signatures } from "./signatures.js";

const { features } = await reference("features.js");
for await (const line of lines(process.argv[2])) {
  const { site, html, url, author, split, review } = JSON.parse(line);
  if (split !== "train" || !Array.isArray(author) ||
      !["named", "unsigned"].includes(review)) {
    throw Error("Expected reviewed training data");
  }
  for (const { value, x } of signatures(features(html, false, url), true)) {
    console.log(JSON.stringify([x, +author.includes(value), site]));
  }
}
