# Deployment notes

## Portfolio preview

`promo-preview/` is a static site: publish `index.html` and `company-atlas-light.jpg` together at the same path. No build step or secrets are required. The application links in the preview currently point to `localhost:3001`; they work only on a computer running the local application. Before publishing a live demo link, replace them with the verified hosted application URL.

## Application

The included Compose configuration is for local development, not a production deployment. It starts Next.js in development mode, uses a development database password, and initializes profile databases and roles on a fresh volume; run the explicit migrations documented in the README before starting the APIs. A clean production install and public security controls have not been verified. In particular, do not expose the current setup publicly without access controls, protected credentials, abuse and spending safeguards, database backup and restore, and a tested migration procedure.

Never commit `.env`, provider keys, database passwords or database exports to this repository. OpenRouter requests can incur charges; the local application limits documented in the source are not provider-side hard billing limits.
