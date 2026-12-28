# Audit Copilot

**Automated testing of IT General Controls, with LLM-drafted audit findings, deployed on Azure with Bicep and GitHub Actions.**

[![CI](https://github.com/Gaston202/audit-copilot/actions/workflows/ci.yml/badge.svg)](https://github.com/Gaston202/audit-copilot/actions/workflows/ci.yml)
![Python 3.13](https://img.shields.io/badge/python-3.13-blue)
![Next.js 14](https://img.shields.io/badge/next.js-14-black)
![Azure Container Apps](https://img.shields.io/badge/azure-container%20apps-0078D4)

During a financial audit, IT auditors check exports from systems such as Active Directory or SAP by hand: did leavers
keep an active account, was a change approved by the person who requested it, did backups run? Audit Copilot automates
those checks and drafts the written finding for each exception.

**The rules decide, the LLM only writes.** A deterministic, tested rule engine finds the exceptions, so results are
reproducible. The LLM then turns them into a structured finding that an auditor must edit, accept or reject.

*Built by [Ghassen Siala](https://github.com/Gaston202) during a software engineering internship and published with
permission. All data in this repository is synthetic.*

![A finding drafted by a local LLM, with its evidence and the auditor's accept and reject buttons](docs/images/finding.png)

*A real draft from `qwen3:8b` running locally: the evidence on top, the four-part finding below, and the auditor decides.*

## How it works

```mermaid
flowchart LR
    A[CSV / Excel extracts] --> B[Column mapping<br/>and validation]
    B --> C[Rule engine<br/>pandas]
    C --> D[Exceptions<br/>with evidence rows]
    D --> E[LLM draft<br/>Ollama]
    E --> F[Auditor review<br/>edit, accept, reject]
    F --> G[PDF report]
    F --> H[(Postgres<br/>audit trail)]
```

| Module | Checks |
|---|---|
| **Access management** | New accounts without a request, leavers with active accounts, unjustified super users, password policy, access rights against the role matrix |
| **Change management** | Changes without test evidence or approval, segregation of duties |
| **Computer operations** | Backup completeness and restoration evidence, incident SLA breaches |
| **IT dependencies** | Interfaces without a reconciliation control, AI-assisted review of key report configurations |

![Exceptions found by the rule engine for employees who left but still have an active account](docs/images/exceptions.png)

If no LLM is available, the app falls back to manual drafts and everything else keeps working.

## Cloud architecture

```mermaid
flowchart LR
    U[Browser] -->|HTTPS| W
    subgraph Azure
        W[Web app<br/>Next.js container] --> API[API<br/>FastAPI container]
        ACR[Container Registry] -. managed identity .-> W
        ACR -. managed identity .-> API
        KV[Key Vault] -. secret references .-> API
        API --> AI[Application Insights]
    end
    API --> DB[(Neon Postgres)]
    API --> LLM[Ollama<br/>local or cloud]
    GH[GitHub Actions] -->|OIDC, no stored secret| ACR
```

| Decision | Why |
|---|---|
| **Azure Container Apps** | Managed ingress, TLS and autoscaling without running a Kubernetes cluster. The API scales to zero. |
| **Bicep for all infrastructure** | The environment can be rebuilt from code. CI lints every template. |
| **OIDC login from GitHub Actions** | No long-lived Azure credential is stored in GitHub. |
| **Managed identities and Key Vault** | Registry passwords are disabled, and secret values never appear in the templates or images. |
| **Images tagged by commit** | A failed release can be rolled back to an exact previous image. |

The pipelines are in [`.github/workflows`](.github/workflows) and the full setup guide is in
[`infra/README.md`](infra/README.md). The deployment jobs stay skipped until you connect your own Azure subscription.

## Tech stack

| Layer | Technologies |
|---|---|
| Frontend | Next.js 14, TypeScript, Tailwind CSS |
| Backend | Python 3.13, FastAPI, pandas, SQLAlchemy 2, ReportLab |
| AI | Ollama, local (`llama3.1:8b`) or cloud, with optional redaction of personal data |
| Database | Postgres (Neon) |
| Cloud | Azure Container Apps, Container Registry, Key Vault, Application Insights, Bicep |
| Quality | pytest, ruff, ESLint, Docker Compose smoke test, Trivy, pip-audit |

## Quick start

You need Python 3.13, Node 24 and a Postgres database. [Ollama](https://ollama.com) is optional.

```bash
git clone https://github.com/Gaston202/audit-copilot.git
cd audit-copilot

# API, on http://localhost:8000/docs
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env             # set DATABASE_URL
uvicorn app.main:app --reload --port 8000

# Web app, on http://localhost:3000 (second terminal)
cd frontend
npm ci
cp .env.local.example .env.local
npm run dev
```

Sign in with the seeded demo user `auditor@itgc.local` / `auditor-demo-2026`, then upload the files from
[`backend/sample_data`](backend/sample_data). To fill the app with a complete demo engagement instead, run this from
`backend/` while the API is running with an LLM available:

```bash
python scripts/seed_demo_engagement.py
```

> The demo users and the default JWT key are for local use. Before deploying, set `AUTH_SEED_DEMO_USERS=false` and a
> random `JWT_SECRET_KEY`.

## Tests

```bash
cd backend && python -m pytest -q
cd frontend && npm run lint && npm run typecheck && npm run build
```

## Data residency

| Mode | LLM | Database | Client data leaves the machine? |
|---|---|---|---|
| **Local** | Ollama on the same host | Local Postgres | No |
| **Cloud** | Ollama Cloud | Neon Postgres | Yes. Set `REDACT_PII=true` to redact personal data before LLM calls. |
