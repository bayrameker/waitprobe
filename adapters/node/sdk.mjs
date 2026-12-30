// Exercise the real UI orchestrator against an in-process thread and run transport.
// The transport has one task per question and retains completed tasks in history.
import { StreamOrchestrator } from "@langchain/langgraph-sdk/ui"
import { collect, reply, version } from "./suite.mjs"

if (process.argv.length > 2) throw new Error("This adapter takes no arguments")

async function trial(keys, schedule) {
  const answers = new Map()
  const received = []
  const frames = []
  const pending = () => keys.filter((id) => !answers.has(id))
  const client = {
    info: async () => ({}),
    threads: {
      getState: async () => ({
        values: { messages: [] },
        checkpoint: {
          thread_id: "poster", checkpoint_id: "cp" + frames.length,
          checkpoint_ns: "", checkpoint_map: null,
        },
        next: pending(),
        tasks: keys.map((id) => ({
          id: "task-" + id, name: id, error: null, state: null, checkpoint: null,
          interrupts: answers.has(id) ? [] : [{ id, value: { question: id } }],
        })),
        created_at: null,
        parent_checkpoint: null,
      }),
    },
    runs: {
      list: async () => [],
      get: async () => ({ status: "success" }),
      async *stream(_thread, _assistant, options) {
        for (const [id, value] of Object.entries(options.command.resume)) {
          received.push([id, value])
          answers.set(id, value)
        }
        options.onRunCreated?.({ run_id: "run-" + frames.length })
        yield { event: "values", data: { messages: [] } }
      },
    },
  }

  for (let i = 0; i <= schedule.length; i++) {
    // Recreate a consumer at every observation, as on a page reload.
    const ended = Promise.withResolvers()
    const stream = new StreamOrchestrator({
      assistantId: "poster", onRunEnd: ended.resolve,
    }, {
      getClient: () => client, getAssistantId: () => "poster", getMessagesKey: () => "messages",
    })
    try {
      stream.activate()
      stream.initThreadId("poster")
      await stream.hydrationPromise
      const live = stream.interrupts.map((item) => item.id)
      const current = stream.interrupt
      const primary = [current].flat().flatMap((item) => item?.id == null ? [] : [item.id])
      const saved = (await client.threads.getState()).tasks.flatMap(
        (task) => task.interrupts.map((item) => item.id),
      )
      const done = saved.length === 0
      frames.push({
        live, primary, saved, done, received: received.splice(0),
        ...(done && { answers: Object.fromEntries(answers) }),
      })
      const batch = schedule[i]
      if (!batch) break
      if (done) return { frames, blocked: "already-done" }
      if (batch.some((id) => !live.includes(id))) return { frames, blocked: "missing-handle" }
      if (batch.length === 1 && batch[0] === live[0]) {
        await stream.respond(reply(batch[0]))
      } else {
        await stream.respondAll(Object.fromEntries(batch.map((id) => [id, reply(id)])))
      }
      const { reason } = await ended.promise
      if (reason !== "success") throw new Error("Unexpected stream end: " + reason)
    } finally {
      stream.dispose()
    }
  }
  return { frames }
}

await collect("langgraph-sdk/local-thread", version("@langchain/langgraph-sdk"), trial)
