# StudyPilot Agent Brain — Provider Evaluation

**Date:** 2027-01-02  
**Status:** Phase B research; no provider API has been called and no provider key has been created or configured.  
**Target branch:** `test/hybrid-render-railway`

## Decision summary

**First candidate for a controlled, no-paid-usage evaluation: GroqCloud with `openai/gpt-oss-20b`.** This is a provisional engineering choice, not production approval.

Why it is the best first candidate for this prototype:
- Groq documents strict JSON-Schema structured outputs for `openai/gpt-oss-20b` and `openai/gpt-oss-120b`.
- The Agent Brain architecture asks the model for a bounded structured plan; the local orchestrator, not the model, calls Remote MCP. Therefore we do not need model-native tool calling in the same request as strict structured output.
- Groq documents a Free tier and separate rate-limit views. Exact quotas must be checked for the actual organization and model; do not assume a fixed quota from another account.
- Groq says customer data is not used to train its own models. Its Trust Center says inputs and outputs may nevertheless be retained for up to 30 days by default for certain reliability/abuse purposes, unless Zero Data Retention is enabled or another exception applies.

Do not send real student data, personal information, credentials, private documents, or identifiable browsing content to a free evaluation account. Use synthetic prompts and public test pages only. Any real-data use requires an adult project owner to review the applicable agreement, data processing terms, retention controls, and legal/privacy requirements.

## Provider comparison

| Provider | Structured output fit | No-cost API position | Data/privacy note | Assessment |
|---|---|---|---|---|
| GroqCloud | Strict JSON Schema documented for selected models including GPT-OSS 20B/120B. | Free tier exists; per-model/per-account quotas must be verified in the console. Developer tier requires a payment method and is not part of this plan. | No model training on customer data stated; default reliability/abuse retention may be up to 30 days; ZDR option documented. | **First evaluation candidate**, with synthetic data and verified quota only. |
| Google Gemini API | Structured output with JSON schema and Pydantic is documented. | Free tier exists for selected models with project-specific limits. | Unpaid services may use prompts/responses to improve products and human reviewers may process them; Google says not to submit sensitive, confidential, or personal information. | Useful only for synthetic/public test data; not preferred for student data on unpaid tier. |
| OpenAI API | Structured Outputs supports schema-constrained output; refusals, incomplete responses, and business rules still need handling. | Usage-based API pricing; do not assume ChatGPT subscription includes API credits. | Review API data controls and terms before any real-data use. | Strong technical alternative if a paid budget is approved later; not selected for the zero-spend prototype. |
| Anthropic Claude API | Structured outputs and strict tool inputs are documented. | Current pricing documentation states no free API tier or self-serve trial for new accounts. | Review retention and contractual terms before use. | Technically capable, but does not meet the current no-cost constraint. |
| Mistral API | Custom structured outputs / JSON Schema are documented. | Mistral Free mode explicitly includes no API usage; API calls fail until a plan with API usage or prepaid credits is enabled. | Review plan and data terms if reconsidered. | Excluded under the current no-payment requirement. |

## Source links

- Groq structured outputs: https://console.groq.com/docs/structured-outputs
- Groq rate limits: https://console.groq.com/docs/rate-limits
- Groq customer data handling: https://console.groq.com/docs/your-data
- Groq Trust Center FAQ: https://trust.groq.com/faq
- Gemini structured output: https://ai.google.dev/gemini-api/docs/structured-output
- Gemini API pricing and free tier: https://ai.google.dev/gemini-api/docs/pricing
- Gemini API terms (unpaid services): https://ai.google.dev/gemini-api/terms
- OpenAI Structured Outputs: https://developers.openai.com/api/docs/guides/structured-outputs
- OpenAI API pricing: https://developers.openai.com/api/docs/pricing
- Anthropic structured outputs: https://platform.claude.com/docs/en/build-with-claude/structured-outputs
- Anthropic pricing and free-tier statement: https://platform.claude.com/docs/en/about-claude/pricing
- Mistral structured outputs: https://docs.mistral.ai/inference/conversations/structured-output
- Mistral free/API usage limits: https://docs.mistral.ai/admin/billing-usage/usage-limits/

## Phase B implementation gate

Before writing a provider adapter:
1. Confirm the actual no-cost quota and model availability for the selected account, without enabling billing or adding a payment method.
2. Have the adult project owner review provider age/account eligibility and terms; do not bypass age or identity requirements.
3. Confirm data handling is acceptable. For initial tests, use synthetic data only.
4. Implement the provider behind `ModelProvider.generate_plan(...)`, returning a typed `Plan`.
5. Validate every field locally with the existing deterministic policy. Provider structured output is not a security boundary.
6. Add tests for refusals, malformed/incomplete output, rate limits, timeouts, and redaction.
7. Do not call the live API until separately authorized. No key belongs in Git, Browser Hub, Remote MCP, or Egress Proxy.

## Explicitly not done

- No API request was sent to Groq, Google, OpenAI, Anthropic, or Mistral.
- No API key was created, copied, or added to any environment.
- No billing account, payment method, or paid plan was enabled.
- No Render or Railway service was created or deployed.
