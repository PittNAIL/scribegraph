Precomputed data for the ScribeGraph demo. Only public ACI-Bench data (CC BY 4.0) and four made-up therapy sessions
are included; no real patient data. Attribution and licences: NOTICE.md.

  aci_test1/                    ACI-Bench test set 1, Qwen2.5-32B, per encounter (40)
    manifest.json               dataset, model, judges
    encounters.jsonl            eid, idx, dataset, turns, dialogue, gold_note (reference note)
    scribegraph/<eid>.json      ScribeGraph graph: nodes (incl. clinical statements), relations, statement edges, meta
    kosmos/<eid>.json           KOSMOS graph: nodes and typed relations
    notes.jsonl                 eid -> ScribeGraph_{nodes,rels}, KOSMOS_{nodes,rels} notes
    scores.json                 pooled and per-encounter MedCon and FactEHR (gpt-oss-20B and Llama-3.3-70B judges)
    graph_quality.json          graph statistics, coverage (graph-text MedCon), faithfulness summary
    faithfulness/<system>.json  per-encounter judged graph items (Llama-3.3-70B)
    cost.json                   per encounter: LLM calls, measured tokens and seconds for both systems
  synthetic_rehab/              four made-up sessions (PT hip, PT balance, OT stroke, SLP cognition)
    sessions.json               numbered turns
    graphs/ScribeGraph/, graphs/KOSMOS/
    notes.jsonl                 scribegraph_{rels,nodes}, kosmos_{rels,nodes}
  paper_table1.json             the paper's Table 1 (note quality), Results tab
  paper_fig3.json               the paper's Figure 3 (graph quality and cost), Results tab
