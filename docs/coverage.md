# What a run covers

A schedule is an ordered list of nonempty batches. A batch has no internal order. Each key occurs at most once in a schedule. The first observation precedes all replies. Each subsequent observation follows one completed submission.

For three keys, the 13 full schedules consist of six permutations, six two-round schedules, and one all-at-once batch. They yield 44 frames, 26 distinct prefixes including the empty prefix, and eight submitted sets. Four of those sets can be reached by more than one prefix.

## Compare equal submitted sets

Suppose `paper` and `ink` have both been sent. A first path sent `paper+ink` in one submission. A second sent `paper,ink`. Both should leave `font` open. In the lagging-snapshot demo, the first saved view still contains all three questions. The second contains `ink` and `font`. Both paths eventually return the right final answers.

```sh
python -m waitprobe demo --only paper+ink,font --only paper,ink,font --html pair.html
```

Each path is first checked against the declared questions and submissions. WaitProbe also groups observations by submitted set. It reports one example pair per set when the representative states disagree. A shorter prefix is preferred, followed by lexical order. The first observation of each prefix is its representative. A repeated prefix with conflicting observations gets its own `repeat` example. Trial numbers start at 1 and frame numbers at 0.

The comparison uses multisets of live and saved questions, **cumulative** receiver/value pairs, completion status, final answers and optional label maps. List ordering, step entry counts and the choice of which pending question is displayed first may legitimately differ between paths. The optional primary check compares the selection with the live list in the same frame.

These pairs explain observed differences. They do not add findings or imply an order-dependent cause. A uniformly wrong read can produce many per-frame findings and no contrasting pair.

## Fewer complete orders for single replies

Model a submission as an edge from a set of already submitted keys `S` to `S ∪ {k}`. A single-reply order crosses one edge at each size of `S`. For `n` questions there are `n × 2^(n−1)` edges. For any one size `r` there are `n × C(n−1, r)` edges. Every cover by complete orders therefore needs at least as many orders as there are edges at the largest size layer.

WaitProbe attains that lower bound for this model.

1. Choose `r = floor((n−1)/2)` and enumerate every middle edge once.
2. Extend each path backwards from its starting set, rotating through its possible predecessors on successive visits to that set. Independently extend it forwards from the end set, rotating through successors.
3. At a set of size `j` on the lower side, all `n−j` outgoing edges are already covered by induction. At least that many visits occur, enough to choose every one of its `j` incoming edges. On the upper side the inequality reverses. This covers all edges and each full order still has its own distinct middle edge.

| Questions | All single orders | Transition cover | Single transitions |
| ---: | ---: | ---: | ---: |
| 3 | 6 | 6 | 12 |
| 4 | 24 | 12 | 32 |
| 5 | 120 | 30 | 80 |
| 6 | 720 | 60 | 192 |
| 7 | 5,040 | 140 | 448 |
| 8 | 40,320 | 280 | 1,024 |
| 9 | 362,880 | 630 | 2,304 |

```sh
python -m waitprobe demo --keys a,b,c,d,e,f,g,h,i --transitions --clean --require transitions
```

[The tests](../tests/test_schedules.py) independently construct the target edge set for each size from 1 through 9 and check equality and the number of orders. The bound assumes every question is initially available and every run is a complete single-reply permutation. It says nothing about the smallest suite for batched replies or history-dependent behavior. A defect requiring one particular earlier order may escape the smaller plan.

## Pass criteria

All coverage counts refer to **submitted inputs with recorded frames**. They do not certify delivery. A blocked attempt adds no edge. Any observed finding fails `check`, even when coverage is complete. A deliberate prefix can pass its assertions with zero completed trials. Require the coverage your build needs.

| Gate | Additional condition |
| --- | --- |
| `--require transitions` | Every previous-set and next-single-reply pair is observed. |
| `--require orders` | All complete single-reply permutations are observed. |
| `--require batches` | Every complete ordered partition is observed, including all single-reply orders. |

`compare` requires identical adapter names, declared key order, scheduled paths and optional channels. Versions may differ. Trial order and order within one simultaneous batch are ignored. It subtracts finding counts by canonical schedule, frame, code, key, expected value and observed value. A newly blocked run contributes a finding. An absent finding may just be unobserved, so review the new trace as well.

`shrink` replays the first matching issue in isolation, then tries key subsets by increasing size, retaining relative order, batch boundaries and at least one key from the triggering batch. It requires the same adapter, version, observation channels and finding signature at the projected step. It keeps the original suffix projected to the retained keys. At most eight keys are supported. This minimizes key count within those projections for a deterministic adapter. It does not search arbitrary new schedules or prove causality.
