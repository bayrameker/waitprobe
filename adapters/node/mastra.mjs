import { mkdtemp, rm } from "node:fs/promises"
import { tmpdir } from "node:os"
import { join } from "node:path"
import { parseArgs } from "node:util"
import { Mastra } from "@mastra/core"
import { InMemoryStore } from "@mastra/core/storage"
import { createStep, createWorkflow, createWorkflowStateReader } from "@mastra/core/workflows"
import { z } from "zod"
import { collect, reply, version } from "./suite.mjs"

const { values } = parseArgs({
  options: {
    "time-travel": { type: "boolean" }, libsql: { type: "boolean" }, labels: { type: "boolean" },
  },
})
const method = values["time-travel"] ? "timeTravel" : "resume"
const backend = values.libsql ? "libsql" : "memory"

function poster(keys, received, entered) {
  const begin = createStep({
    id: "begin", inputSchema: z.object({}), outputSchema: z.object({}), execute: async () => ({}),
  })
  const steps = keys.map((id) => createStep({
    id,
    inputSchema: z.object({}),
    outputSchema: z.object({ value: z.string() }),
    resumeSchema: z.object({ value: z.string() }),
    suspendSchema: z.object({ field: z.string() }),
    execute: async ({ resumeData, suspend }) => {
      entered.push(id)
      if (resumeData === undefined) {
        return values.labels
          ? suspend({ field: id }, { resumeLabel: reply(id) })
          : suspend({ field: id })
      }
      received.push([id, resumeData.value])
      return resumeData
    },
  }))
  const flow = createWorkflow({
    id: "poster", inputSchema: z.object({}), outputSchema: z.any(),
  }).then(begin)
  // The one-key projection is a flat control with identical step code.
  return (keys.length === 1 ? flow.then(steps[0]) : flow.parallel(steps)).commit()
}

async function trial(keys, schedule) {
  if (schedule.some((batch) => batch.length !== 1)) throw new Error("Use single replies")
  if (method === "timeTravel" && schedule.length !== 1) throw new Error("Use --depth 1")
  if (keys.includes("begin")) throw new Error("The first step reserves the key 'begin'")
  const received = []
  const entered = []
  const dir = values.libsql ? await mkdtemp(join(tmpdir(), "waitprobe-")) : null
  let storage
  try {
    storage = dir
      ? new (await import("@mastra/libsql")).LibSQLStore({
          id: "local", url: "file:" + join(dir, "poster.db"),
        })
      : new InMemoryStore({ id: "local" })
    const app = new Mastra({
      workflows: { poster: poster(keys, received, entered) }, storage, logger: false,
    })
    const workflow = app.getWorkflow("poster")
    const run = await workflow.createRun()
    const frames = []

    for (const [step] of [[], ...schedule]) {
      if (frames.at(-1)?.done) return { frames, blocked: "already-done" }
      const result = step === undefined
        ? await run.start({ inputData: {} })
        : await run[method]({ step, resumeData: { value: reply(step) } })
      if (!["success", "suspended"].includes(result.status)) {
        throw result.error ?? new Error("Unexpected status " + result.status)
      }
      const record = await workflow.getWorkflowRunById(run.runId)
      const reader = createWorkflowStateReader(record)
      const done = result.status === "success"
      const frame = {
        live: (result.suspended ?? []).map(([id]) => id).sort(),
        saved: reader.getSuspendedSteps().map((item) => item.stepId).sort(),
        received: received.splice(0).sort(),
        entered: entered.splice(0).sort(),
        done,
      }
      if (values.labels) {
        const labels = Object.entries(reader.getResumeLabels() ?? {}).map(
          ([name, target]) => [name.replace(/^reply-/, ""), target.stepId],
        )
        frame.labels = Object.fromEntries(labels.sort())
      }
      if (done) {
        const output = keys.length === 1 ? { [keys[0]]: result.result } : result.result
        frame.answers = Object.fromEntries(Object.entries(output).map(([k, v]) => [k, v.value]))
      }
      frames.push(frame)
    }
    return { frames }
  } finally {
    try {
      await storage?.close?.()
    } finally {
      if (dir) await rm(dir, { recursive: true, force: true })
    }
  }
}

const release = version("@mastra/core") + (values.libsql ? "+libsql." + version("@mastra/libsql") : "")
await collect("mastra/" + backend + "/" + method, release, trial)
