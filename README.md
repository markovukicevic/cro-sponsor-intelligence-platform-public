# CRO Sponsor Intelligence Platform

A local MVP for exploring potential clinical research sponsors using public sources. The application links companies to clinical studies and other signals so users can review the evidence and follow links to original sources.

## Features

- Company Atlas for reviewing companies and linked studies.
- Rules-based screening that explains why a company may warrant review.
- Natural-language search over previously collected records: the model returns a structured plan that the application validates before executing a query.
- AI-assisted web discovery and sponsor-country estimation. Estimates and potential matches require human review.
- Separate cardiovascular and diabetes profiles, each with its own API service and PostgreSQL database in the local environment.

A relevant study is a research signal; it does not establish that a sponsor is seeking CRO services. This project is in development and is not a production-ready service.

## Technology

Python, FastAPI, SQLAlchemy, Alembic, Pydantic, PostgreSQL, Next.js, React, TypeScript, Tailwind CSS, Docker Compose, YAML and OpenRouter.

## Local setup

The project uses Docker Compose. Review `compose.yaml`, provide the required environment variables and database roles, and run migrations before starting profile services. Setup documentation is still being prepared. The frontend is available locally at `http://localhost:3001`, with profile routes under `/cardiovascular` and `/diabetes`.

OpenRouter features require an API key and may incur costs. Web search and model outputs should be verified against original sources.

The local portfolio preview is in `promo-preview/` and can be served with `python3 -m http.server 8765 --directory promo-preview`.
