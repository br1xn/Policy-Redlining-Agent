## 1. Product Overview
An enterprise-grade, human-in-the-loop multi-agent system designed for in-house legal and operations teams. It ingests third-party contracts, dynamically injects internal compliance rules, and outputs surgical, risk-mitigated redlines with clear legal rationales.
---

## 2. The Tech Stack & Environment
### Backend (Python Orchestration):
* API Framework: fastapi, uvicorn (The bridge to the frontend).
* Agent Orchestration: langgraph, langchain-core (State machine execution).
* LLM Engine: langchain-google-genai (Executing the gemini-2.0-flash model).
* Observability: langfuse (Tracing agent trajectory and token latency).
* Document Parsing: pdfplumber (Extracting text while preserving paragraph boundaries).
* State Management: pydantic (Defining strict data validation for the graph state).

### Frontend (Client UI):
* **Framework**: Next.js (React) with Tailwind CSS.
* **Core UI**: Split-screen PDF viewer, stateful approval queues (Accept/Reject/Modify), and risk-level traffic light indicators.
---
 
## 3. The LangGraph Architecture (The 4 Nodes)

Node 1: Intake (Python) – Chunks the parsed PDF text into distinct clauses.
Node 2: The Scout (LLM) – Classifies the clause type (e.g., "Indemnification", "Boilerplate").
Node 3: The Drafter (LLM) – Compares classified clauses against the RISK_POLICY.md. If non-compliant, it executes a "minimal diff" rewrite.
Node 4: The Critic (LLM) – Validates the Drafter's output. If the Drafter hallucinated or broke the rules, the Critic routes the state back to the Drafter for a retry.
--

## 4. The Data State (The Graph Memory)
LangGraph will pass a single state object between the nodes, validated by Pydantic:

JSON
`{
  "document_metadata": { "party_name": "string", "contract_type": "string" },
  "current_chunk": "string",
  "clauses": [
    {
      "clause_type": "string",
      "original_text": "string",
      "proposed_redline": "string",
      "rationale": "string",
      "risk_level": "Low | Medium | High",
      "status": "pending | approved | rejected"
    }
  ]
}`
--

## 5. API Contracts

POST /api/v1/analyze
Request: multipart/form-data (The PDF).
Response: {"job_id": "uuid", "status": "processing"}
GET /api/v1/results/{job_id}
Request: Empty body.
Response: Returns the current LangGraph JSON state object (for the frontend to render the traffic-light UI).