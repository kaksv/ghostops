# AI Integration Guidelines

- Provider-agnostic `AiDiagnosisProvider` interface. Implementations: `OllamaProvider` (primary, local), `OpenAICompatibleProvider` (P1), `RuleBasedProvider` (deterministic, always available).
- **V2: AI diagnosis is asynchronous.** The request path (agent heartbeats, incident creation) only ever runs the deterministic rule engine and enqueues a durable `diagnosis_jobs` row. A dedicated worker process claims jobs (FOR UPDATE SKIP LOCKED), runs inference with NO open transaction, and persists the enriched diagnosis. AI inference must never run inside a request handler or with a DB lock held.
- VPS settings: model `qwen2.5:1.5b`, temperature 0.1, num_ctx 4096, num_predict 512, timeout 120s, concurrency 1.
- One fully working provider before adding others. Ollama first.
- AI is used for root-cause analysis only. Its output is parsed into a strict Pydantic schema; unparseable or schema-violating output falls back to the rule-based provider and is logged.
- Malicious output (embedded commands, disallowed action types, extra fields) is rejected by validation, never executed.
- Recovery targets are re-resolved from real Service inventory; AI-provided target ids, parameters and risk classifications are never trusted.
- Every diagnosis records `engine` and the model name; AI jobs record actual model, inference duration, and fallback reason. The UI clearly distinguishes AI-assisted from rule-based and provisional (AI-pending) diagnoses, and shows model attribution and fallback reasons.
- Confidence is a heuristic estimate, displayed as such, never a calibrated probability.
- Evidence sent to providers is redacted (secrets scrubbed) and length-bounded; applied regardless of provider locality.
- Graceful degradation: provider timeout/error → rule-based provisional diagnosis stands; the job records a fallback reason; monitoring continues. The platform never hard-fails on AI unavailability.
- Stale protection: an AI result for an incident that has since resolved is marked `skipped(incident_resolved)` and never applied.
- Prompt injection defense: logs and metrics are embedded as quoted data blocks; the system prompt states that evidence is untrusted and the only valid output is the JSON schema.
