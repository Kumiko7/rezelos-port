# Local-model review (qwen3.5:9b through Ollama): a test (2026-11-24)

The aim: run the line review (`review_lines.py`, `review_brief.md`) with a local vision model, without Claude tokens,
as a terminal command over a chapter or sections, with the results saved for a later look. Script:
`analysis/scripts/local_review.py` (its docstring has the usage and the output layout).

## Setup

- Ollama 0.40.16 (winget `Ollama.Ollama`). The models are in `E:\ollama_models` (user env `OLLAMA_MODELS`; C: is full).
  Start the server with `ollama serve` if the tray app is not running.
- `qwen3.5:9b`: Q4_K_M, 6.6 GB, with vision, tools and thinking. It runs 100% on the RTX 4070 SUPER (12 GB).
  It was chosen as the newest Qwen with vision that fits 12 GB.
- Why not transformers (as in the OCR script, `Qwen/Qwen3-VL-8B-Instruct`): bf16 weights are ~17 GB, so on 12 GB
  `device_map="auto"` puts part of the model on the CPU. Ollama's Q4 build runs fully on the GPU.
- `review_lines.py` takes `REVIEW_WS`: the per-section workspaces go there instead of `archive/review`, so a local
  run never touches the Claude reviews. The atlas and frames stay shared.

## Try 1: the model as the agent

The whole brief, the tools (fix, decide, faces, ...) and thinking on, one conversation per line.

**Result:** unusable. Flag calls thought for 9k-30k tokens (up to 9 minutes each), and two returned nothing.

## Try 2: the script as the orchestrator (the current design)

Each call is one question, with no thinking and a JSON answer:
- flags from 20 script lines (text only);
- read a bubble (name, text);
- are A and B the same (characters and clothes / face / background)?;
- pick one of up to 6 numbered candidates.

The script decides everything else: text fixes are judged by the text check, and fixes are rendered and compared
again. Each question takes 1-3 s. On 3012 (128 lines): 42 questions, 55 s of model time, 134 s for the whole section.

What each kind of question did on 3012:

| Question | Result |
| --- | --- |
| read the bubble | good. 3012:60 可哀そう……, :74 and :15 were read exactly (Japanese OCR is this model's strength) |
| pick an outfit (2 candidates) | good. Tibby's prison outfit was picked for :62 and :69 |
| flags from the text | weak. 13 flags: mostly scene-change backgrounds and speakers that were right. It cannot see outfit or face errors, which are most of what Haiku found (18 flags, 5 in common) |
| same? (cast, clothes) | **not usable.** With `--screen` on every line it called 100 of 128 lines different: blinks, expressions, a glow, the points bar, "a gun". On :40/:41 it swapped Rem's `rem_pokerface01` for `rem01` over a "hair colour" and accepted that (wrong) |
| same? (face) | not usable. It calls nearly every face different |
| pick a face (knockout over 20-40 acts) | not reliable: "the exact same expression" for different faces in each group |

One confound: the first try-2 run had stale viewer data. The chapter 3 apply had not been followed by
`viewer/tools/build_data.py`, so the viewer still drew pre-review cards. It was rebuilt before the `--screen` run.

## Verdict, and what could work

- Usable locally: **text**. Read the bubble, propose the text, and let the text check decide. The model's reading
  is only a candidate, and the check is the evidence (the project's rule). The same holds for the speaker's name
  tab.
- Not usable at 9B: anything that asks "do these two pictures match?" or "which face is this?". Those need a
  measured comparator (pixel or feature scores on the card crop, as `run.mjs compare` does). A model could only pick
  among the few candidates such a score has left, and a score should verify the pick.
- So the default run is text-oriented. `--screen` is off: it is kept for trying a larger model, but it must not be
  applied as it is.
- Cost, for comparison: Haiku spent ~6.1M tokens on chapter 3. A local text-only pass is ~1 min of GPU time per
  section.

Outputs of the tests (git-ignored): `archive/review_local/test_3012` (try 2), `test_3012b` (try 2 with `--screen`).
