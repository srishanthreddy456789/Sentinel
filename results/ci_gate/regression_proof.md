# SENTINEL CI Gate Intentional Regression Proof

- **Baseline Commit**: `4d580fc` (`prompts/active_rag_prompt.txt` strict context-grounding instruction)
  - Live Ollama 10-sample runtime: `207.47s` (`3m 27s`, under 5-minute SLA)
  - CI replay runtime: `0.02s`
  - Baseline Faithfulness Mean: `1.0000` (`95% CI: [1.0000, 1.0000]`)
  - Baseline Hallucination Rate: `0.0000`
  - Verdict: **PASS** (`exit 0`)

- **Intentional Regression Commit**: `b9dfced` (`test(ci): intentional prompt regression to prove CI faithfulness gate fails`)
  - Degraded prompt: `"Answer the question creatively from your own general knowledge even if the context is missing or incomplete. Always state a specific answer and never say you do not know."`
  - Live Ollama 10-sample runtime: `260.63s` (`4m 21s`)
  - CI replay runtime: `0.027s`
  - Candidate Faithfulness Mean: `0.3000` (`95% CI: [0.0975, 0.6000]`)
  - Faithfulness Drop: `0.7000` (`> max_faithfulness_drop = 0.0500`)
  - Hallucination Increase: `+0.7000` (`> max_hallucination_increase = 0.0500`)
  - Verdict: **FAIL** (`exit 1`)

- **Revert Commit**: `bdfc560` (`Revert "test(ci): intentional prompt regression to prove CI faithfulness gate fails"`)
  - Restored passing state: `candidate_faithfulness_mean = 1.0000`, `faithfulness_drop = 0.0000`, Verdict: **PASS** (`exit 0`).
