# CRO Sponsor Intelligence Platform

A portfolio MVP for exploring potential clinical research sponsors using public data. It brings companies, clinical studies and other signals into a review interface, with links back to their sources.

The project explores a CRO business-development question: how can a team find companies worth researching and understand the evidence behind each result?

## Live demo

Explore the hosted portfolio demo and try AI Search with the available collected data:

- [Cardiovascular](https://cro-sip.markovu.com/cardiovascular)
- [Metabolic Diseases & Diabetes](https://cro-sip.markovu.com/diabetes)

The platform is under active development. The hosted demo and this public source snapshot may differ as development continues.

## What the application does

- **Company Atlas** brings together companies found in registry records and through web discovery. Where available, it links a company to relevant studies and screening details.
- **Rules-based screening** presents reasons a company may warrant review. A linked or recruiting study is a research signal, not proof that a company needs CRO services.
- **AI Search** interprets English questions over previously collected records. The model returns a structured search plan; the backend validates it and builds a controlled database query. AI Search does not perform live web searches.
- **AI-assisted discovery** uses OpenRouter Web Search to help find company websites and estimate missing sponsor countries. Estimates and company classifications require verification.
- **Therapeutic profiles** separate cardiovascular and diabetes data into profile-specific databases and API processes. The databases share a local PostgreSQL instance.

## Research domains

Cardiovascular and Metabolic Diseases & Diabetes are the currently implemented profiles. New profiles can be configured through YAML, with domain-specific search terms, sources and screening criteria. Additional profiles require integration and validation before use. The planned coverage comprises 15 domains:

| | | |
| --- | --- | --- |
| Cardiology | Neurology | Metabolic Diseases & Diabetes |
| Oncology | Immunology | Respiratory Diseases |
| Infectious Diseases | Gastroenterology | Nephrology |
| Dermatology | Ophthalmology | Psychiatry |
| Women’s Health | Pediatrics | Medical Devices |

## Architecture

```text
Public sources ──> Python collectors ──> PostgreSQL databases
                                             │
Questions ──> AI search plan ──> validation ──> FastAPI
                                             │
                                  Next.js / React interface
```

ClinicalTrials.gov, CORDIS, EIB, TED and selected company sources provide different types of records. The interface links results to available source evidence. OpenRouter is used for language interpretation and web-assisted discovery; filtering and buyer-fit screening use application logic.

**Stack:** Python, FastAPI, SQLAlchemy, Alembic, Pydantic, PostgreSQL, Next.js, React, TypeScript, Tailwind CSS, Docker Compose, YAML and OpenRouter.

## Portfolio preview

The presentation page lives in [`promo-preview/`](promo-preview/). To view it locally, run from the repository root:

```bash
python3 -m http.server 8765 --directory promo-preview
```

Open [http://localhost:8765](http://localhost:8765). Links to the application expect a separately configured local instance at `http://localhost:3001`.

## Running the application

Docker Compose is required. From a fresh clone, create a local environment file and generate two independent database passwords (the commands below use hexadecimal values so they are safe in database URLs):

```bash
cp .env.example .env
```

Generate two passwords with `openssl rand -hex 24` and replace the two example values in `.env`. Leave the optional provider keys empty for an initial smoke test.

```bash
docker compose up -d --wait db
docker compose build api api_diabetes web
docker compose run --rm --no-deps api alembic upgrade head
docker compose run --rm --no-deps api_diabetes alembic upgrade head
docker compose up -d --wait api api_diabetes web
```

Open [Cardiovascular](http://localhost:3001/cardiovascular) or [Metabolic Diseases & Diabetes](http://localhost:3001/diabetes). The initial databases are empty; collect source records from the dashboard when ready. The initialization script creates profile databases and roles only on a fresh PostgreSQL volume. Existing installations must provision them separately; preserve existing data.

OpenRouter-dependent functionality needs an API key and can incur usage costs. The optional `country_lookup_diabetes` service can be started explicitly after reviewing its configuration and spending controls. See [deployment notes](DEPLOYMENT.md) for hosting limitations.

## Scope and limitations

Data can be incomplete, stale or estimated. Model-suggested country evidence is not always independently verified, and outputs need human review. The platform is under development; this repository is a development snapshot, and the hosted instance is intended for demonstration rather than production use.

## License

The project code is available under the [MIT License](LICENSE). Third-party dependencies and source data retain their respective terms.
