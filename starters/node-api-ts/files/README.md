# __PROJECT_NAME_TEXT__

Local JSON API with typed handlers and HTTP tests.

Requires Node.js 22.12+ and npm 10+. Setup approval installs the pinned package-lock with `npm ci --ignore-scripts --no-audit --no-fund`. No lifecycle scripts run.

For manual development after setup: `npm run build`, `npm test`, and `npm run dev`. These scripts are for the developer; frozen coordinator checks call reviewed tools directly.

Protected checks: `python .git/delivery-starter/recipe.py compile`, then `unit` and `smoke`. The reviewed browser interface is `python .git/delivery-starter/recipe.py serve --port 0`; it binds localhost, prints the actual port as JSON, and supports `/health`. Runtime output is ignored.
