import { readFileSync } from "node:fs"
import { createRequire } from "node:module"

const require = createRequire(import.meta.url)

export const version = (pkg) => require(pkg + "/package.json").version
export const reply = (key) => "reply-" + key

// Keep stdout for the single, complete trace. A thrown error fails the adapter.
export async function collect(adapter, release, trial) {
  const { format, keys, schedules } = JSON.parse(readFileSync(0, "utf8"))
  if (format !== "waitprobe/1") throw new Error("Expected waitprobe/1")
  const trials = []
  for (const schedule of schedules) {
    trials.push({ schedule, ...(await trial(keys, schedule)) })
  }
  process.stdout.write(JSON.stringify({ format, adapter, version: release, keys, trials }))
}
