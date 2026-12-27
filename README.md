# Wallpaper Mockup Generator

Internal app for Funky Designs. Upload a wallpaper design and get 10 room mockups, with the design placed pixel-exact and at true scale. Review them, then save Etsy and Shopify versions to Google Drive.

Start with [PLAN.md](PLAN.md). The full plan is in [docs/HANDOVER.md](docs/HANDOVER.md), working rules are in [CLAUDE.md](CLAUDE.md), and phase reports are in [docs/reports/](docs/reports/).

## Run it locally

Needs Docker Desktop, [uv](https://docs.astral.sh/uv/), and Node 26 with pnpm (HANDOVER §11 A2). The Drive commands also need the service-account key at `secrets/drive-sa.json`, and reading the Shopify shop needs `secrets/shopify.env` ([docs/SHOPIFY_PLAN.md](docs/SHOPIFY_PLAN.md), Shopify connection).

```sh
make setup          # once: Python and web packages; creates .env from .env.example
make dev            # library on http://localhost:3000, API on http://localhost:8000/health; files in ./data
                    # it opens on Workspaces: press Open on Funky Designs
make test           # Python tests (including the golden test) and the web type check
make lint
make list-mockups   # lists the Drive mockup library and checks it against the export sizes
make demo           # renders the reference demo into scripts/out/
make down
```
