import { spawn } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const PROJECT_ROOT = path.resolve(__dirname, "..");
const BRIDGE = path.join(PROJECT_ROOT, "bridge", "bridge.py");

export function runBridge(command, payload = {}) {
  return new Promise((resolve, reject) => {
    const py = spawn("python", [BRIDGE, command], {
      cwd: PROJECT_ROOT,
      windowsHide: true,
    });
    let out = "";
    let err = "";
    py.stdout.on("data", (d) => (out += d.toString()));
    py.stderr.on("data", (d) => (err += d.toString()));
    py.on("error", reject);
    py.on("close", (code) => {
      const text = out.trim() || err.trim();
      if (!text) {
        return reject(new Error(`Bridge exited ${code} with no output. ${err}`));
      }
      try {
        const parsed = JSON.parse(text.split(/\r?\n/).filter(Boolean).slice(-1)[0]);
        if (!parsed.ok) {
          const e = new Error(parsed.error || "Bridge error");
          e.details = parsed.details;
          return reject(e);
        }
        resolve(parsed.data);
      } catch (e) {
        reject(new Error(`Bridge parse error: ${e.message}. Output: ${text.slice(0, 500)}`));
      }
    });
    py.stdin.write(JSON.stringify(payload));
    py.stdin.end();
  });
}
