# NewsLens 2.0 — Dependency Audit

**Audit Date:** 2026-12-07

---

## 1. Python Dependencies

- **Runtime Manifest:** `requirements.txt` (12 core packages: `fastapi`, `uvicorn[standard]`, `pydantic`, `pydantic-settings`, `scikit-learn`, `pandas`, `numpy`, `feedparser`, `rank_bm25`, `httpx`, `requests`, `joblib`).
- **Development Manifest:** `requirements-dev.txt` (includes `-r requirements.txt` plus `pytest`, `pytest-asyncio`, `ruff`, `bandit`, `pip-audit`, `mypy`).
- **Pinned Lockfile:** `requirements-lock.txt` (exact pinned versions for deterministic installs).
- **Toolchain Declaration:** `.python-version` (`3.12`, matching `pyproject.toml` `target-version = "py312"`, `Dockerfile`, and `.github/workflows/ci.yml`).

### Vulnerability Scan (`pip-audit`)
Executed `pip-audit -r requirements.txt --progress-spinner off` on 2026-12-07:
- **Result:** `No known vulnerabilities found` (exit code 0).

---

## 2. Frontend Dependencies (`frontend/`)

- **Package Manager:** `pnpm` (lockfile: `frontend/pnpm-lock.yaml`).
- **Runtime Declaration:** `.nvmrc` (`20`, matching `.github/workflows/ci.yml` Node.js 20).
- **Key Dependencies:** React `^19.3.1`, TypeScript `~7.0.2`, Vite `^8.3.5`, `@tanstack/react-query`, `axios`, `cytoscape`, `recharts`, `lucide-react`, `tailwindcss`.
- **Quality & Test Tooling:** `oxlint`, `vitest`, `@playwright/test`.

---

## 3. Observations & Risks

1. **Unpinned Lower Bounds in `requirements.txt`:** `requirements.txt` uses `>=` floor constraints for flexibility, while `requirements-lock.txt` provides exact version pins. Production Docker builds and reproducible environments should install from `requirements-lock.txt` or pinned constraints.
2. **Scikit-learn Pickle Version Warning:** Model artifacts (`models/*.joblib`) were serialized with `scikit-learn==1.9.1`, while local test environments running `scikit-learn==1.7.2` emit `InconsistentVersionWarning` during `joblib.load()`. Re-training or pinning `scikit-learn==1.9.1` eliminates version skew.
