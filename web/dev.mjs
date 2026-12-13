import { spawn } from "node:child_process";
import { createRequire } from "node:module";
const args = process.argv
  .slice(2)
  .filter((x) => x !== "--strictPort")
  .map((x) => (x === "--host" ? "--hostname" : x));
const child = spawn(
  process.execPath,
  [
    createRequire(import.meta.url).resolve("next/dist/bin/next"),
    "dev",
    "--webpack",
    ...args,
  ],
  { stdio: "inherit" },
);
for (const sig of ["SIGINT", "SIGTERM"]) process.on(sig, () => child.kill(sig));
child.on("exit", (code) => (process.exitCode = code ?? 0));
