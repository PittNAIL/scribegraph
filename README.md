---
title: ScribeGraph
emoji: 🩺
colorFrom: blue
colorTo: indigo
sdk: gradio
sdk_version: 5.9.1
app_file: space_app.py
pinned: false
license: mit
short_description: Enhanced knowledge graphs for clinical documentation
---

# ScribeGraph demo

ScribeGraph builds a clinical knowledge graph from a doctor–patient or therapist–patient conversation, one short
segment at a time, and writes the clinical note from that graph. Every node keeps the transcript turns it came from,
so each line of the note can be traced back to the graph and to what was said.

This repository holds the interactive demo for our NAACL 2027 System Demonstrations paper, *ScribeGraph: Leveraging Enhanced Knowledge Graphs for Automated Clinical Documentation in Ambient AI*. Compared with the KOSMOS graph,
ScribeGraph needs 1.2–4.7× fewer LLM calls and 6–31× fewer tokens to build the graph, its graph holds 4–20 points
more of the reference note and is more faithful to the conversation, and notes written from it reach higher F1 in all
24 comparisons. The demo shows the
per-encounter ACI-Bench results (MedCon and FactEHR) and the paper's Table 1.

| | |
|---|---|
| **Live demo** | https://huggingface.co/spaces/PittNAIL/scribegraph (direct: https://pittnail-scribegraph.hf.space) |
| **Licence** | Code: MIT ([LICENSE](LICENSE)). Data: see [data/NOTICE.md](data/NOTICE.md) |

![ScribeGraph on a made-up physical therapy session](docs/screenshots/ui_synthetic.png)

## Contents

- [Run it locally](#run-it-locally)
- [What you can do](#what-you-can-do)
- [The data](#the-data)
- [Data formats](#data-formats)
- [Link parameters](#link-parameters)
- [Project layout](#project-layout)
- [Try your own (live mode)](#try-your-own-live-mode)
- [Limitations](#limitations)
- [FAQ](#faq)

## Run it locally

Requires Python 3.10 or newer. No GPU and no LLM are needed: the demo serves precomputed results.

```bash
git clone https://github.com/PittNAIL/scribegraph.git
cd scribegraph
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --port 8000
```

Open http://localhost:8000.

On a Hugging Face **Gradio** Space (free CPU tier): the Space runs `space_app.py`, which serves this same app on port
7860 (the header at the top of this README tells the Space how to start it). Upload the repo with
`hf upload <user>/<space> . . --repo-type space --exclude ".venv/*" --exclude ".git/*" --exclude ".env"`.
This repo does that automatically: `.github/workflows/sync-hf-space.yml` uploads every push to `main` to the Space
(it needs a repository secret `HF_TOKEN` with write access). Space variables and secrets are kept.

With Docker (same image for both modes):

```bash
docker build -t scribegraph-demo .
docker run -p 7860:7860 scribegraph-demo                      # precomputed demo, http://localhost:7860
docker run -p 7860:7860 --env-file .env scribegraph-demo       # with Try your own (see below)
```

## What you can do

The page has three tabs.

**Explore** shows three linked panes: the transcript, the graph and the note.

1. Choose the data (ACI-Bench or the made-up rehab sessions) and a session.
2. Click a **note sentence**, a **graph node** or a **transcript turn**. Everything linked to it is highlighted in the
   other panes, and the graph zooms to the selected node and its neighbours.
3. Switch between **ScribeGraph** and **KOSMOS**, or choose **Compare** to see both graphs and notes, one above
   the other. Both systems were built from the same turns, so turn IDs match.
4. **Nodes + relations / Nodes only** switches between notes written from the full graph or from its nodes alone.
5. ScribeGraph graphs include **clinical statements** (gold squares): short facts the graph records (for example
   "Pt completed sit to stand 3 times"), each linked to the entities it is about.
6. On ACI-Bench, the **faithfulness** line under each graph gives how many graph items a Llama-3.3-70B judge found
   supported by the turns they cite. **Show unsupported** lists the rest; unsupported nodes have a red dashed
   outline. **Reference note** shows the human-written note.
7. The bar at the bottom gives, for this encounter, the graph metrics of the paper's Figure 3 (coverage: MedCon
   recall of the graph text; faithfulness: share of graph items supported by their cited turns; LLM calls; tokens)
   and the note F1s of Table 1 (MedCon, FactEHR with the gpt-oss-20B judge), as ScribeGraph / KOSMOS. Tokens are
   measured per encounter for both systems (prompt + generated, as reported by the model server). As in the paper,
   ScribeGraph's calls include the turn-splitting call it shares with KOSMOS (3S+2 per encounter of S segments). Synthetic sessions and your own runs show only what can be
   measured without a reference note or judge: LLM calls and tokens.
8. Drag the dividers to resize the panes; double-click a divider to reset it.

![Comparing ScribeGraph and KOSMOS](docs/screenshots/ui_split_aci.png)

**Results** shows the paper's Figure 3 as a table (graph coverage, faithfulness, LLM calls and tokens, KOSMOS vs
ScribeGraph, on ACI-Bench and Pitt-Bench with Qwen2.5-32B, Qwen2.5-72B and Qwen3-235B), then Table 1 (note quality:
MedCon and FactEHR precision / recall / F1, gpt-oss-20B judge).

![Results tab](docs/screenshots/ui_results.png)

**About** gives a short guide, the data, and the limitations.

## The data

- **ACI-Bench test set 1:** 40 role-played primary-care visits with reference notes (CC BY 4.0). Graphs and notes
  were built with Qwen2.5-32B-Instruct-AWQ. Scores shown: MedCon (UMLS 2024AA) and FactEHR with a gpt-oss-20B
  judge, as in the paper's Table 1.
- **Synthetic rehab sessions:** four made-up sessions (physical therapy for a hip and for balance, occupational
  therapy after stroke, speech therapy for cognition), with ScribeGraph and KOSMOS graphs and notes built from
  the same turns (KOSMOS's turn preprocessing, which rewrites pronouns, e.g. "you" as "the patient"). They have no
  reference notes, so no scores.
  The authors wrote them with LLM assistance, following each discipline's practice framework (APTA Guide 4.0,
  AOTA, ASHA) and, for the post-stroke session, strategy training.
- No real patient data is used anywhere in the demo. Our private rehabilitation set (Pitt-Bench) is never included.

Attribution and licences: [data/NOTICE.md](data/NOTICE.md).

## Data formats

All files are in `data/`; the app only reads them.

```
data/
  aci_test1/
    manifest.json               dataset, model, judges
    encounters.jsonl            one line per encounter: eid, idx, dataset, turns, dialogue, gold_note
    scribegraph/<eid>.json      ScribeGraph graph: nodes, relations, statement_edges, meta
    kosmos/<eid>.json           KOSMOS graph: nodes, typed relations
    notes.jsonl                 one line per encounter: ScribeGraph_{rels,nodes}, KOSMOS_{rels,nodes} notes
    scores.json                 pooled and per-encounter MedCon and FactEHR scores per note version
    graph_quality.json          graph statistics, graph-text MedCon, faithfulness summary
    faithfulness/<system>.json  every judged graph item per encounter (kind, text, turns, cited, any)
    cost.json                   per encounter: calls, measured tokens and seconds for ScribeGraph and KOSMOS
  paper_fig3.json               Figure 3 of the paper, shown on the Results tab
  paper_table1.json             Table 1 of the paper, shown on the Results tab
  synthetic_rehab/
    sessions.json               the four sessions as numbered turns
    graphs/ScribeGraph/<id>.json, graphs/KOSMOS/<id>.json
    notes.jsonl                 per session: scribegraph_rels, scribegraph_nodes, kosmos_rels, kosmos_nodes
```

**A graph node:**

```json
{"id": "n0008", "name": "walker", "type": "ACTIVITY",
 "attributes": {"device": "walker"}, "turn_ids": ["t0005", "t0015"], "mentions": ["walker"]}
```

Clinical statements are nodes with `"type": "FINDING"` (shown as clinical statements) and a `finding` field
(`basis`: stated or inferred; `about`: entity names).

**A relation:** `{"source": "n0001", "target": "n0004", "relation": "has_condition", "evidence_turn_ids": ["t0007"]}`

**A statement edge:** `{"source": "n0056", "target": "n0004", "relation": "about", "match": "exact", "evidence_turn_ids": ["t0007"]}`
(`match` is exact, alias or fuzzy).

**A turn:** `{"turn_id": "t0001", "speaker": "D", "text": "..."}` (D = clinician, P = patient).

## Link parameters

The page can open in a given state, which is useful for sharing a view or taking screenshots:

```
/?ds=aci&item=D2N088&sys=split&arm=nodes&view=gold&pick=turn:t0008&tab=explore
```

| Parameter | Values |
|---|---|
| `ds` | `aci`, `synthetic` |
| `item` | an encounter or session id, e.g. `D2N088`, `synth_PT_hip` |
| `sys` | `scribegraph`, `kosmos`, `split` |
| `arm` | `rels`, `nodes` |
| `view` | `gen`, `gold` |
| `pick` | `node:<id>` or `turn:<id>` |
| `tab` | `explore`, `results`, `about` |
| `mode` | `live` (Try your own) or `precomputed` (Paper results) |
| `job` | `<id>` reopens one of your runs (`ds=live`); `sample=<n>&run=1` loads and runs a sample |
| `shot` | `1` = figure mode for screenshots: stronger contrast, larger text, no bottom bar |

## Project layout

```
app/main.py              FastAPI server: /api/meta, /api/item/{aci|synthetic}/{id}?arm=rels|nodes
app/live/                Try your own / live mode (loaded only when live mode is on): routes, jobs, LLM client, turn parser, pipeline
app/statement_edges.py   'about' edges from clinical statements to entities
scripts/shot.mjs         exact-size screenshots and PDFs of the page (used for the paper figure)
space_app.py             launcher for a Hugging Face Gradio Space (serves the same app on port 7860)
app/linking.py           links note sentences to graph nodes by matching node names and mentions (no LLM)
app/static/index.html    the single-page interface (Cytoscape.js for the graph)
data/                    precomputed graphs, notes, scores, cost
docs/screenshots/        screenshots used here and in the paper
```

## Try your own (live mode)

Live mode adds a **Paper results / Try your own** switch. In **Try your own**, paste a conversation, pick a sample, or
load a `.txt` / `.json` file (button or drag-and-drop), and ScribeGraph builds the graph and writes the two notes on
the spot. (In code and settings this is called *live mode*: `LIVE_MODE`, `app/live/`, `/api/live`, `mode=live`.) The
graph grows segment by segment while it runs, and the bar at the bottom shows the run's LLM calls, tokens and time.

### Using it (on the demo site)

Under the transcript box, **Run with** offers two ways to run:

- **Access code**: for reviewers and invited users. Runs use our hosted model (Qwen3-Next-80B through Hugging Face;
  the paper's results use Qwen2.5-32B) with up to 20 runs per person per day. Reviewers find the code in the paper;
  others can ask the authors (moh173@pitt.edu).
- **API key**: for everyone. Choose a provider (Hugging Face, OpenRouter, OpenAI, Together AI, Groq, DeepInfra, or any
  OpenAI-compatible address), check the suggested model, paste your key, press **Test**, then **Build graph and
  note**. Runs are billed to your own account and have no daily limit. Your key is sent only with your runs, over
  HTTPS, and is never stored or logged; tick *Remember on this browser* only if you want it kept in your browser.
  Our prompts were tuned on Qwen2.5, so other models may give weaker graphs; instruct models work better than
  "thinking" models.

While a run is going, **Stop** ends it at once. The line under the button shows how many runs you have left today
(access code). *Paper results* never need a code or key.

### Running your own instance

**When it is on:** `LIVE_MODE=1` turns it on and `LIVE_MODE=0` turns it off. If `LIVE_MODE` is not set, it is on
whenever a model is configured (`LLM_BASE_URL` set to anything but `mock`). The page opens on Paper results; `DEFAULT_VIEW=live` opens on
Try your own instead. When it is off, nothing in `app/live/` is loaded
and no model is needed.

```bash
.venv/bin/pip install -r requirements-live.txt
cp .env.example .env            # then edit it
set -a; source .env; set +a
.venv/bin/uvicorn app.main:app --port 8000
```

| Variable | Meaning |
|---|---|
| `LIVE_MODE` | `1` on, `0` off; unset = on when `LLM_BASE_URL` points to a model |
| `DEFAULT_VIEW` | `precomputed` (Paper results; default) or `live` (Try your own) |
| `LLM_BASE_URL` | any OpenAI-compatible endpoint, e.g. vLLM `http://localhost:8001/v1`, OpenRouter `https://openrouter.ai/api/v1`; `mock` = replay mode: no model; the page offers only the sample sessions (no upload or paste) and replays their recorded runs |
| `LLM_MODEL`, `LLM_API_KEY` | served model name and key (`dummy` for vLLM) |
| `LIVE_ACCESS_CODE` | if set, running your own text needs this code (e.g. one printed in the paper); replaying samples in mock mode never does |
| `RUNS_PER_VIEWER`, `RUNS_PER_DAY` | daily run limits per viewer (browser id and IP) and for everyone together; default 20 and 400, 0 = no limit; counted in memory, reset at midnight UTC and on restart; failed runs are not counted |
| `MAX_JOBS`, `MAX_JOBS_OWN` | runs at the same time on our model (default 2) and with visitors' own keys (default 1); separate slots, so one kind never blocks the other |
| `OWN_RATE_LIMIT`, `OWN_RUNS_PER_HOUR` | own-key runs per visitor IP per hour (default 30) and for everyone together (default 200) |
| `RUN_TIMEOUT` | seconds before a run is stopped (default 600) |
| `DEFAULT_RUN_WITH` | tab *Try your own* opens on: `code` (access code, default) or `key` (API key); a browser with a remembered code always opens on `code` |
| `ALLOW_OWN_MODEL` | `1` (default) shows the **API key** option: visitors pick a provider (Hugging Face, OpenRouter, OpenAI, Together, Groq, DeepInfra or any OpenAI-compatible address), a model and their own API key. Those runs skip the access code and daily limits (the own-key limits below apply); the key is sent only with that run and never stored or logged. Only public `https` addresses are accepted |
| `OWN_MODEL_PRIVATE` | `1` also accepts `http` and local addresses for the **API key** option, e.g. your own vLLM; only for a local install |
| `CONTACT` | shown in the limit and access-code messages (default moh173@pitt.edu) |
| `LLM_BILL_TO` | Hugging Face router only: organization billed for the calls (sent as the `X-HF-Bill-To` header), e.g. `PittNAIL` |
| `SEG_WORKERS` | segments built in parallel (default 4) |
| `MAX_CHARS`, `RATE_LIMIT` | longest transcript (15,000); access-code runs per visitor per hour (10; 0 = no limit) |
| `LIVE_STATEMENTS` | `0` skips the clinical-statement call (faster, fewer nodes) |

**Files:** `.txt` / `.md` are read as pasted text; `.json` can be a list of turns `[{"speaker": "doctor", "text":
"..."}]`, `{"turns": [...]}` or `{"dialogue": "..."}`. Files are read in the browser and up to 2 MB.

**Input:** one turn per line, labelled `[doctor]` / `[patient]`, `Doctor:` / `Patient:` or `D:` / `P:`
(clinician, therapist, provider and nurse also count as the clinician). Lines without a label continue the previous
turn. **Session type** picks the clinical-statement prompt and note framing used in the paper: *Medical visit*
(ACI-Bench settings) or *Therapy session* (rehab settings).

**Same pipeline as the paper.** `app/live/` holds the parts of the research code that a run needs: the ScribeGraph
prompts, the graph builder and the KOSMOS graph-only note prompt without citations. Settings match the paper runs
(temperature 0, 1,800-character segments, 6,000 tokens per extraction call, 2,048 per note).

**Privacy.** On the hosted demo, transcripts are processed by a third-party inference API (Hugging Face, or the
provider of your API key) and are not stored by the demo. Pasted text goes only to the configured model, is kept in
memory for the run (dropped after 30 minutes) and is never written to disk or logged. For protected health
information, run ScribeGraph locally with your own model. With a local model (vLLM or Ollama) it never leaves your
machine. With the **API key** option, text goes to the provider you chose, under that provider's terms. Do not paste
real patient data into a public instance.

## Limitations

- **Try your own needs an access code or your own API key.** KOSMOS is not run on your text (too slow), and your
  runs have no coverage, faithfulness or scores (no reference note or judge).
- **Sentence links are string matches.** A note sentence is linked to a node when the node's name or a mention
  appears in it. The note model does not cite nodes, so some links are missed (about 85% of ACI-Bench note
  sentences get at least one link).
- **Tokens come from a rebuild.** Token counts were measured on a rebuild with the same settings, while the graphs,
  notes and scores shown are from the original run, so a few call counts differ by a retry. KOSMOS times are summed
  LLM call times from its logs, while ScribeGraph times are wall-clock build times.
- **Qwen2.5-72B and Qwen3-235B** appear only in Table 1 (Results tab); the per-encounter views use Qwen2.5-32B.

## FAQ

**Does the demo send my data anywhere?**
No. It only serves the precomputed files in `data/`. The research pipeline calls any OpenAI-compatible endpoint,
so it can also run on a local model (vLLM or Ollama) and keep clinical data on your machine.

**Why are some sentences grey?**
No graph node name was found in them, so they have no links.

**Why do some graph items show as unsupported?**
The judge did not find them in the turns the graph cites. Many are still in the transcript elsewhere (the faithfulness
line gives both numbers).

**Do you keep my API key?**
No. It is sent only with your own runs (and the Test button), over HTTPS, and is never stored or logged on the
server. It stays in your browser only if you tick *Remember on this browser*.

**How do I get an access code?**
Reviewers find it in the paper. Others can ask the authors at moh173@pitt.edu, or use their own API key.

**Why are there no scores for the rehab sessions?**
They are made up and have no reference note to compare against.
