# System Architecture & Technical Diagrams — NewsLens India

All diagrams below reflect the verified repository implementation (`src/`, `backend/`, `frontend/`, `render.yaml`, `frontend/vercel.json`).

## 1. High-Level System Architecture

```mermaid
flowchart TB
    User["User / Researcher Browser"] -->|"HTTPS"| FE["React 19 + TypeScript SPA\n(Vite 8 / Tailwind CSS 4)"]
    FE -->|"REST JSON /api/v1/*"| API["FastAPI Backend\n(Uvicorn ASGI + RFC-7807 Errors)"]

    subgraph CoreBackend["Backend & Domain Engines (src/)"]
        API --> Svc["NewsLensService (Orchestrator)"]
        API --> Integ["IntegrationManager (23 Providers)"]
        Svc --> DB["DatabaseManager (SQLite WAL + FTS5)"]
        Svc --> ML["FakeNewsScreeningModel\n(TF-IDF + LogReg v1.0)"]
        Svc --> FCR["FactCheckRetriever (BM25Plus)\n+ FactCheckSearchEngine (FTS5)"]
        Svc --> SE["StoryIntelligenceEngine"]
        Svc --> TE["TopicIntelligenceEngine"]
        Svc --> DE["DossierEngine + PDF/CSV/JSON Export"]
    end

    Integ --> RSS["15 Keyless Indian RSS Feeds"]
    Integ --> GDELT["GDELT 2.0 DOC API (RateGate)"]
    Integ -.->|"Optional API Keys"| Ext["NewsData.io / Currents / Guardian / FactCheck"]
    ML --> Artifacts["models/*.joblib + SHA-256 manifest.json"]
    FCR --> Archive["data/fact_checks.json (8 Claims)"]
```

## 2. Frontend-Backend Request & Error Flow

```mermaid
sequenceDiagram
    participant UI as React Component (TanStack Query)
    participant Axios as api.ts (Axios Client)
    participant MW as FastAPI Security & CORS Middleware
    participant Route as /api/v1 Router
    participant DB as SQLite WAL / ML Engine

    UI->>Axios: Invoke newsApi method
    Axios->>Axios: Attach X-Admin-Session if privileged POST/DELETE
    Axios->>MW: HTTP Request + Origin header
    MW->>MW: Validate CORS_ORIGINS & inject security headers
    MW->>Route: Dispatch to typed Pydantic handler
    Route->>DB: Execute parameterized query / ML inference
    alt Validation or Domain Error
        Route-->>Axios: application/problem+json (RFC-7807)
        Axios-->>UI: parseProblem() -> ErrorState / alert banner
    else 401 Unauthorized on Privileged Action
        Axios->>Axios: clearAdminSessionToken()
        Axios-->>UI: Prompt operator unlock
    else Success (200 OK)
        Route-->>Axios: APIResponse[T] JSON
        Axios-->>UI: Render typed data
    end
```

## 3. News Ingestion & Deduplication Pipeline

```mermaid
flowchart LR
    Trigger["Manual / API / Scheduled Refresh"] --> Orch["IngestionOrchestrator\n(Single-Flight Lock)"]
    Orch --> RSS["RssIngestionService\n(SSRF Guard + ETag/304 Cache)"]
    Orch --> GDELT["GdeltClient\n(Durable RateGate + Circuit Breaker)"]
    Orch -.->|"When Configured"| ND["NewsDataClient\n(Daily + 15m Budget)"]
    RSS & GDELT & ND --> Norm["NormalizedArticle\n(canonicalize_url + UTC ISO + SHA-256 ID)"]
    Norm --> Dedup["SQLite Upsert\n(articles + article_discoveries)"]
    Dedup --> FTS["FTS5 Triggers\n(trg_articles_ai/au/ad -> articles_fts)"]
    Dedup --> Tel["source_status + ingestion_runs\n(is_ingestion=True updates last_success_at)"]
```

## 4. Database Entity Relationships (SQLite Migrations `001`–`008`)

```mermaid
erDiagram
    ARTICLES ||--o{ ARTICLE_DISCOVERIES : "discovered_by"
    ARTICLES ||--o{ STORY_CLUSTER_ARTICLES : "belongs_to"
    STORY_CLUSTERS ||--o{ STORY_CLUSTER_ARTICLES : "contains"
    STORY_CLUSTERS ||--o{ TOPIC_STORY_CLUSTERS : "tagged_in"
    TOPICS ||--o{ TOPIC_ARTICLES : "references"
    TOPICS ||--o{ TOPIC_STORY_CLUSTERS : "groups"
    ARTICLES ||--o{ TOPIC_ARTICLES : "associated_with"
    ARTICLES {
        TEXT id PK
        TEXT title
        TEXT url
        TEXT publisher
        TEXT published_at
        TEXT ingested_at
        TEXT source_type
        TEXT origin
    }
    SOURCE_STATUS {
        TEXT source_name PK
        TEXT status
        TEXT last_attempt_at
        TEXT last_attempt_status
        TEXT last_successful_refresh_at
        INTEGER items_fetched
    }
    PROVIDER_REQUEST_LOG {
        INTEGER id PK
        TEXT provider_id
        TEXT requested_at
        INTEGER status_code
        TEXT outcome
        INTEGER credits_consumed
    }
    INVESTIGATIONS {
        TEXT investigation_id PK
        TEXT source_type
        TEXT source_id
        TEXT dossier_json
    }
```

## 5. ML Training & Inference Pipeline

```mermaid
flowchart LR
    subgraph Training["Offline Training & Audit (src/ml/train.py, audit.py)"]
        TSV["LIAR TSVs (QUOTE_NONE)\ntrain=10,269 valid=1,284 test=1,283"] --> Clean["clean_text() + Zero-Leakage Dedup\ntrain=10,248 valid=1,277 test=1,278"]
        Clean --> VecFit["TfidfVectorizer\n(word 1-2, 10k vocab, sublinear_tf)"]
        VecFit --> LRFit["LogisticRegression\n(C=1.0, balanced, seed=42)"]
        LRFit --> Manifest["models/*.joblib + SHA-256 manifest.json"]
    end

    subgraph Runtime["Online Inference (src/ml/predict.py)"]
        In["Submitted Text"] --> LenCheck{"len(tokens) < 2?"}
        LenCheck -- "Yes" --> Short["status: short_input (uncertain)"]
        LenCheck -- "No" --> TF["Transform with verified Vectorizer"]
        TF --> NNZ{"X.nnz == 0?"}
        NNZ -- "Yes" --> OOV["status: insufficient_signal (0.5)"]
        NNZ -- "No" --> Prob["predict_proba() + |p1-p0| < 0.15 check"]
        Prob --> Out["Score + Uncertain Flag + Top Tokens + Domain Note"]
    end
```

## 6. Fact-Check Retrieval Workflow

```mermaid
flowchart LR
    Claim["Article / Claim Query"] --> CleanQ["clean_text() + Tokenization"]
    CleanQ --> BM25["FactCheckRetriever (BM25Plus)\ndata/fact_checks.json (8 claims)"]
    CleanQ --> FTSFC["FactCheckSearchEngine (FTS5)\nfact_check_claims_fts"]
    BM25 & FTSFC --> Merge["Ranked Matches + Similarity Threshold"]
    Merge -->|"Hit"| Match["Return Verdict, Fact-Checker, Source URL"]
    Merge -->|"No Hit"| Empty["NO_MATCH (0% false-positive rate on distractors)"]
```

## 7. Authentication & Administrative Authorization Flow

```mermaid
sequenceDiagram
    participant Op as Operator Browser
    participant Mem as api.ts In-Memory Token
    participant Auth as POST / DELETE /api/v1/admin/session
    participant Guard as verify_admin_access()

    Op->>Auth: Enter ADMIN_API_KEY -> POST /admin/session (X-Admin-Key)
    Auth->>Guard: hmac.compare_digest(provided, ADMIN_API_KEY)
    alt Valid Key
        Auth-->>Op: 200 OK { access_token, expires_in_seconds: 900 }
        Op->>Mem: Store token in JS memory only (never localStorage)
        Op->>Guard: POST /integrations/{id}/diagnose (X-Admin-Session)
        Guard-->>Op: 200 OK Privileged Diagnostic Executed
        Op->>Auth: Click Lock -> DELETE /admin/session
        Auth-->>Op: Session Revoked -> subsequent calls 401
    else Missing Key on Prod Server
        Guard-->>Op: 503 SERVICE_UNAVAILABLE
    else Wrong / Expired Key
        Guard-->>Op: 401 UNAUTHORIZED
    end
```

## 8. Deployment Architecture (`Vercel` + `Render`)

```mermaid
flowchart LR
    Browser["Client Browser"] -->|"HTTPS Static SPA"| Vercel["Vercel CDN\n(news-lens-opal.vercel.app)\nStrict HTTPS VITE_API_BASE_URL guard"]
    Browser -->|"HTTPS CORS API Calls"| Render["Render Free Web Service\n(newslens-api-w81u.onrender.com)\nuvicorn backend.main:app"]
    Render -->|"Startup Boot"| Seed["scripts/prepare_demo_db.py\nSeeds /tmp/newslens.db from deploy/demo_snapshot.db"]
    Seed --> Mig["SQLite Migrations 001..008"]
    Render -->|"Outbound HTTP"| RSSFeeds["Keyless Indian RSS Feeds & GDELT"]
```
