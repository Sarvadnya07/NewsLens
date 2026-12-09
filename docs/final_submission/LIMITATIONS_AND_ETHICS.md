# Limitations and Ethical Considerations — NewsLens India

## 1. Technical & Data Limitations

1. **US Political Training Domain vs. Indian Journalism:** The linguistic model (`liar-tfidf-logreg-v1.0`) was trained strictly on ~18-word US PolitiFact statements (`2007–2016`), relying heavily on American political entities (`obama`, `wisconsin`, `obamacare`) and numeric framing (`percent`, `more than`). **No Indian-news accuracy percentage is claimed**, as no open, contemporary multi-annotator verified general Indian news benchmark is bundled.
2. **Linguistic Pattern Boundary:** On `data/newslens.db` (`n = 2,959`), `52.01%` of non-ASCII regional articles (`Hindi/Marathi/Bengali`) hit `insufficient_signal` (`X.nnz == 0`), and `46.71%` of English Indian articles trigger boundary uncertainty (`margin < 0.15`).
3. **Ephemeral Render Free-Tier Persistence:** On `render.yaml` (`NEWSLENS_DB_PATH=/tmp/newslens.db`), every container boot seeds from `deploy/demo_snapshot.db` (`2,514` articles). Live articles ingested during a session **do not survive container sleep, restart, or redeploy** unless migrated to a persistent volume or managed database.
4. **In-Memory Session & Rate-Limit State:** Administrative sessions (`X-Admin-Session`) and sliding-window rate limits live in process memory (`backend/main.py`) and reset on restart or across multi-worker scaling.
5. **Small Local Fact-Check Archive & Unlabeled Clustering Ground Truth:** `data/fact_checks.json` stores `8` curated claims (expansion requires `GOOGLE_FACTCHECK_API_KEY`); Story/Topic cluster precision-recall was not evaluated against external human-labeled multi-publisher Indian event pairs.
6. **Upstream Rate Limits & Docker Verification Boundary:** Public GDELT enforces strict `429` limits; paid API-keyed providers (`NewsData`, `Currents`, `Guardian`, `Google Fact Check`) were verified offline/mocked without spending live credits; Docker container runtime could not be executed locally because Docker Desktop daemon was offline.

## 2. Ethical & Responsible AI Safeguards

- **No Automated Truth Oracles:** Every UI screening result (`AnalyzeArticlePage.tsx`) and API payload (`uncertainty_note`) explicitly states the model measures statistical linguistic patterns only and is not fact verification or judicial proof.
- **Conservative Abstention:** Uncertain (`margin < 0.15`), `< 2`-token (`short_input`), and zero-vocabulary (`insufficient_signal`) inputs refuse decisive classification rather than hallucinating confidence.
- **Secret Hygiene & Neutral Framing:** Secrets are redacted (`redact_secret`, `sanitize_text`), admin keys never touch browser `localStorage`, and multi-source syndication detection (`StoryIntelligenceEngine`) cautions readers not to mistake syndicated wire copy (`PTI`/`ANI`) for independent corroboration.
