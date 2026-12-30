# Adapter protocol · waitprobe/1

An adapter is a trusted local executable. It reads a UTF-8 JSON object from standard input, runs a fresh independent workflow per schedule and writes one JSON object to standard output. Put logs on standard error. The checker invokes the supplied argument vector directly. It does not sandbox the adapter.

Use synthetic identifiers and values. The saved trace and embedded report retain them. Keep credentials, actual messages and customer identifiers out of the input. The fixtures need no production account.

## Request

```json
{
  "format": "waitprobe/1",
  "keys": ["paper", "ink"],
  "schedules": [
    [["paper"], ["ink"]]
  ]
}
```

Start with both questions open. For each batch, send the string `reply-` followed by the key to its intended receiver. Use the runtime's actual handles or IDs. One array means one submission. If a runtime only supports individual replies, use a single-reply suite. Splitting a simultaneous submission into consecutive operations changes the test.

The example above is also the output of the following command, ignoring whitespace.

```sh
python -m waitprobe plan --keys paper,ink --only paper,ink
```

## Response

```json
{
  "format": "waitprobe/1",
  "adapter": "example/inbox",
  "version": "1.0",
  "keys": ["paper", "ink"],
  "trials": [{
    "schedule": [["paper"], ["ink"]],
    "frames": [
      {"live":["paper","ink"], "saved":["ink","paper"], "received":[], "done":false},
      {"live":["ink"], "saved":["ink"], "received":[["paper","reply-paper"]], "done":false},
      {"live":[], "saved":[], "received":[["ink","reply-ink"]], "done":true,
       "answers":{"paper":"reply-paper","ink":"reply-ink"}}
    ]
  }]
}
```

Use stable adapter names for a particular workload, runtime interface and store. Include relevant package versions in `version`. Match the request's key, trial and batch order exactly on collection. Each trial starts with frame 0, followed by one frame per settled submission. Preserve duplicate entries for the checker.

| Field | Observation | Check |
| --- | --- | --- |
| `live` | Current pending keys returned to the caller | Each unsent question exactly once |
| `saved` | Pending keys from a separate read of the latest record | Same membership as the expected open set |
| `received` | Pairs of receiver and actual value since the previous frame | Each submitted key once, with its own value |
| `done` | Boolean terminal state | True after all keys have been submitted |
| `answers` | Terminal map from key to actual answer | Present exactly when done, with every expected pair |
| `primary` | Optional list of IDs represented by the single-question accessor | Exactly `live[:1]`, for an interface promising that alias |
| `labels` | Optional map from normalized reply label to target key | One matching label for each open question |
| `entered` | Optional list of steps entered in this round | Context only. Entry does not establish receipt |

The three optional channels are each present on every frame or absent from every frame. When possible, record receipts inside the receiver after the framework supplies its value. Deriving receipts from the outgoing request would hide a dropped or rerouted submission. A saved view may be a framework's projection over storage. State which API is used and when observation is safe in the adapter's documentation.

### Prefixes and blocked trials

An intentional prefix ends at the last requested batch. No terminal frame is needed if unsent keys remain. A blocked trial has fewer observed submissions than requested and a `blocked` field alongside its frames.

- `missing-handle` means the next submission cannot be addressed. The last observed frame is nonterminal.
- `already-done` means the run terminated before the next submission. The last observed frame is terminal.

Keep the full requested schedule. Never invent frames for an unattempted submission. A blocked trial is a finding at the next attempted step. A crash, transport error or unsupported mode should exit nonzero instead. In that case the checker treats the trace as unavailable.

### Bounds and validation

- 1–12 distinct declared keys matching `[a-z][a-z0-9_]{0,31}`. An adapter may document stricter runtime requirements.
- 1–1,000 schedules. Every schedule contains one or more nonempty batches. Use each declared key at most once per schedule. Reordering keys within a batch does not create another schedule.
- Names, versions and reply values match `[a-zA-Z0-9][a-zA-Z0-9._+/@:-]{0,99}`. Receiver keys and normalized labels use the key grammar.
- At most 128 entries per observation list or map. At most 16 MiB per JSON input. Duplicate JSON members, unknown fields, incomplete frames and observations after completion are invalid.
- The default adapter timeout is 120 seconds per invocation, configurable with `--timeout`. A reduction can invoke the adapter multiple times. Only use adapters safe to replay.

## Output for CI

`run`, `check`, `demo` and `shrink` accept `--json`. This prints a summary containing `findings`, `coverage` and `missing_coverage`. Use `--save` during collection to keep raw evidence. The summary alone cannot be replayed.

Each finding supplies `plan`, `step`, `code`, `key`, `expected` and `observed`. The plan is the full schedule. Step 0 is the initial frame. A missing key in a run-level finding is written as an empty string. See [the checker](../waitprobe/checks.py) for the complete vocabulary and [the executable example](../examples/inbox.py) for a small implementation.
