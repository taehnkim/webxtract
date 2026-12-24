import { spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import { fileURLToPath } from "node:url";

const dir = new URL("../research/v10/bench/multilingual/", import.meta.url);
const script = fileURLToPath(new URL("bench.py", dir));
const local = fileURLToPath(new URL(
  process.platform === "win32" ? ".venv/Scripts/python.exe" : ".venv/bin/python",
  dir,
));
const python = process.env.BENCH_PYTHON || (existsSync(local) && local);
const flags = process.argv.slice(2);
const args = python ? [] : ["run", ...(flags.includes("--offline") ? ["--offline"] : []), "--script"];
const result = spawnSync(python || "uv", [...args, script, ...flags], { stdio: "inherit" });
if (result.error) {
  console.error(result.error.message);
  console.error("Install uv or set BENCH_PYTHON to a Python environment with the benchmark dependencies.");
}
process.exitCode = result.status ?? 1;
