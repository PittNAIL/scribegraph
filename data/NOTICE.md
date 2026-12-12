# Data notice

## ACI-Bench (data/aci_test1/)

`encounters.jsonl` contains the dialogues and reference notes of ACI-Bench test set 1 (40 encounters).
ACI-Bench is licensed under the Creative Commons Attribution 4.0 International licence (CC BY 4.0,
https://creativecommons.org/licenses/by/4.0/). The dialogues and notes are redistributed unchanged except for
splitting each dialogue into numbered turns.

> Wen-wai Yim, Yujuan Fu, Asma Ben Abacha, Neal Snider, Thomas Lin, Meliha Yetisgen. 2023.
> ACI-BENCH: a Novel Ambient Clinical Intelligence Dataset for Benchmarking Automatic Visit Note Generation.
> Scientific Data 10, 586. https://github.com/wyim/aci-bench

ACI-Bench encounters are role-played; they contain no real patient data.

The graphs, generated notes, scores and cost figures in `data/aci_test1/` are our own outputs, produced with
Qwen2.5-32B, and are released with this repository. The paper's aggregate results for Qwen2.5-72B and Qwen3-235B
are in `data/paper_table1.json` and `data/paper_fig3.json`.

## Synthetic rehab sessions (data/synthetic_rehab/)

Four made-up therapy sessions (physical therapy for a hip and for balance, occupational therapy after stroke,
speech therapy for cognition). They contain no patient data.
The authors wrote them with LLM assistance; their content is consistent with each discipline's practice framework (APTA Guide 4.0, AOTA,
ASHA) and, for the post-stroke session, strategy training. They are released with this repository.

## Not included

Pitt-Bench (private rehabilitation sessions) is protected health information and is never included in this
repository or shown in the demo.
