import {
  Annotation, Command, END, MemorySaver, START, StateGraph, interrupt,
} from "@langchain/langgraph"
import { collect, reply, version } from "./suite.mjs"

if (process.argv.length > 2) throw new Error("This adapter takes no arguments")

async function trial(keys, schedule) {
  const received = []
  const state = Annotation.Root(Object.fromEntries(keys.map((key) => [key, Annotation()])))
  const builder = new StateGraph(state)
  for (const key of keys) {
    const id = "ask_" + key
    builder.addNode(id, () => {
      const value = interrupt({ key })
      received.push([key, value])
      return { [key]: value }
    }).addEdge(START, id).addEdge(id, END)
  }
  const graph = builder.compile({ checkpointer: new MemorySaver() })
  const config = { configurable: { thread_id: "poster" } }
  const handles = new Map()
  const frames = []

  for (const batch of [[], ...schedule]) {
    if (frames.at(-1)?.done) return { frames, blocked: "already-done" }
    if (batch.some((key) => !handles.has(key))) return { frames, blocked: "missing-handle" }
    const resume = Object.fromEntries(batch.map((key) => [handles.get(key), reply(key)]))
    const result = await graph.invoke(batch.length ? new Command({ resume }) : {}, config)
    const snapshot = await graph.getState(config)
    const live = result.__interrupt__ ?? []
    for (const item of live) handles.set(item.value.key, item.id)
    const saved = snapshot.tasks.flatMap((task) => task.interrupts)
    const { __interrupt__, ...answers } = result
    const done = live.length === 0 && snapshot.next.length === 0
    frames.push({
      live: live.map((item) => item.value.key).sort(),
      saved: saved.map((item) => item.value.key).sort(),
      received: received.splice(0).sort(),
      done,
      ...(done && { answers }),
    })
  }
  return { frames }
}

await collect("langgraph-js/memory", version("@langchain/langgraph"), trial)
