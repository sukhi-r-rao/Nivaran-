// Runs scripts/build_site_data.py with the project's Python (the .venv if there is one).
// Without Python or without results/, the committed src/data/site.json is kept as it is.
import { spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../../", import.meta.url));
const script = root + "scripts/build_site_data.py";
const pythons = [root + ".venv/Scripts/python.exe", root + ".venv/bin/python", "python3", "python"];
const args = process.argv.slice(2);

if (!existsSync(root + "results")) {
  console.log("site-data: no results/ folder, keeping src/data/site.json");
  process.exit(0);
}
for (const py of pythons) {
  if (py.includes("/") && !existsSync(py)) continue;
  const r = spawnSync(py, [script, ...args], { stdio: "inherit", cwd: root });
  if (r.error) continue;
  process.exit(r.status ?? 1);
}
console.log("site-data: no Python found, keeping src/data/site.json");
