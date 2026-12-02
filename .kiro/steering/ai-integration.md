# AI Integration Guidelines

- Provider-agnostic `AiDiagnosisProvider` interface. Implementations: `OllamaProvider` (primary, local), `OpenAICompatibleProvider` (P1), `RuleBasedProvider` (deterministic, always available).
- One fully working provider before adding others. Ollama first.
- AI is used for root-cause analysis only. Its output is parsed into a strict Pydantic schema; unparseable or schema-violating output falls back to the rule-based provider and is logged.
- Malicious output (embedded commands, disallowed action types, extra fields) is rejected by validation, never executed.
- Every diagnosis records `engine: "ai-ollama" | "ai-openai" | "rules"` and the model name. The UI clearly distinguishes AI-assisted from rule-based diagnoses.
- Confidence is a heuristic estimate, displayed as such, never a calibrated probability.
- Evidence sent to external providers is redacted (secrets scrubbed) and length-bounded. Ollama is local, so nothing leaves the machine in the demo, but redaction is applied regardless.
- Graceful degradation: provider timeout/error → rule-based diagnosis + a visible degradation notice. The platform never hard-fails on AI unavailability.
- Prompt injection defense: logs and metrics are embedded as quoted data blocks; the system prompt states that evidence is untrusted and the only valid output is the JSON schema.
