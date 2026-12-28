# Memory Map

A private, local map journal for synthetic data. Pick a point, enter a title, date and notes, then optionally attach one JPEG or PNG. The journal shows the latest 500 entries. A label above the list, such as "12 memories", counts the listed entries and follows the tag filter. A saved entry can receive a photo later. A failed upload leaves the entry available for retry. **Edit** changes the title, date, notes and tags of a saved entry. Its place and photo stay the same. The app asks before it closes a form with unsaved changes, and the browser asks before a reload or a closed tab loses them. **Delete** removes an entry and its photo after a question.

## Fixes and features since the baseline

The `main` branch includes the five changes below. The `baseline-0` and `baseline-1` tags remain available for controlled trials. Use a disposable database when trying them out. Opening an existing baseline database runs migration 0002, which adds an empty tag list to each saved memory. A downgrade drops the tags.

| Change | Try it |
|---|---|
| B01 | Run `make fixtures` and add `data/fixtures/rotated.jpg` to a memory. The list and detail view follow its EXIF orientation, so it shows upright. The original file stays unchanged. |
| F01 | Save two memories with different comma-separated tags. Select a tag in the journal to filter entries and map pins, then choose All tags. The API accepts a list of strings and supports exact, case-insensitive filtering with `GET /memories?tag=sea`. |
| F04 | For a memory with a photo, call `GET /memories/1/photo/thumbnail/320` using its actual ID. Sizes 128, 320 and 640 bound the longest edge in pixels. The server generates upright JPEGs on demand and leaves the original unchanged. |
| B04 | Query `GET /memories/near?latitude=52&longitude=21&radius=0.1` for nearby points. The inclusive radius is in decimal degrees. |
| B05 | Request consecutive pages using `GET /memories?page=1&limit=2`. Rows sort by date then ID descending. |

## Run locally

Use Node 24+, npm, uv with Python 3.12 and GNU Make. Run commands at the repository root in separate terminals after installing dependencies.

```sh
npm ci --prefix web
uv sync --locked --directory api
uv sync --locked --directory media
make fixtures
```

1. Start the API with `uv run --directory api uvicorn main:app --host 127.0.0.1 --port 8000`. It upgrades the SQLite schema on startup. See [interactive API docs](http://127.0.0.1:8000/docs).
2. Start the UI with `npm --prefix web run dev` and open [Memory Map](http://127.0.0.1:5173). Vite proxies /api to the local backend. On Windows PowerShell use npm.cmd if scripts are disabled.
3. Pick a location or pan with the arrow keys and press **Pin map centre**. Try a generated photo from `data/fixtures`. Select **All memories** to reopen an entry. Press **My location** to pin where you are now: the browser asks for permission, and the location is saved only with the memory.

Local browsing uses [OpenStreetMap standard tiles](https://operations.osmfoundation.org/policies/tiles/) with attribution. The tile service sees requested map regions. Use light interactive browsing only. Set VITE_OFFLINE=1 to disable tile requests. Browser tests use this mode with a fresh database and the real Leaflet map.

## Verify

Install the single browser once with `cd web` and `npx playwright install chromium --only-shell`, then return to the root. Run `make check`. On this lab's Windows workstation `quick-check.cmd` also locates the adjacent Make and browser installations without changing global settings.

| Area | Command from its directory |
| --- | --- |
| web | npm run check |
| api | uv run pytest |
| media | uv run pytest |

Use `make e2e` to regenerate the fixtures and run only Chromium on ports 4173 and 8173. For a schema change run `uv run alembic revision --autogenerate -m "description"` in api, review the migration and exercise both directions on disposable data.

## Public mode

Public mode is for a hosted demo with made-up entries. Everyone can read, and one GitHub user can add, edit and delete after signing in. It is off unless `MEMORY_PUBLIC=1`. The API then refuses to start if any setting in [.env.example](.env.example) is missing.

- **Sign-in:** the API sends the owner to GitHub, checks the numeric GitHub ID and gives the web app a token that is valid for 8 hours. The token stays in that browser tab. Every request that is not a read needs it.
- **Storage:** the database is copied to Azure Blob Storage after each change, before the API answers. If the API cannot tell whether the copy arrived, it asks you to reload and check. Run only one copy of the API.
- **Photos:** a photo is turned upright, limited to 2048 pixels and saved again without EXIF. The original is not kept.
- **Web app:** build it with `VITE_API_URL` set to the API address and `BASE_PATH` set to its folder, for example `/memory-map/`.

The browser tests in `web/tests/public` use a stand-in for the API.

## Publish

The web app runs on GitHub Pages and the API on Azure Container Apps. `infra/setup.py` creates the Azure parts in the group `rg-memory-map`. It works only with the subscription ID in `MEMORY_AZURE_SUBSCRIPTION` in your `.env` file, and it refuses company subscriptions.

**First setup**

1. In the repo settings, create the environment `production` and allow only the branch `main`. Do this first, because Azure trusts every workflow that can use this environment. Check that `gh api repos/pufacz/memory-map/environments/production/deployment-branch-policies` lists only `main`.
2. Run `uv run infra/setup.py plan`. It only reads. Check that `gh api repos/pufacz/memory-map/actions/oidc/customization/sub` shows the same `sub_claim_prefix` as `subjectPrefix` in [main.bicep](infra/main.bicep). Azure refuses the deployment if they differ.
3. Run `uv run infra/setup.py base`. It prints the API address and a callback address.
4. Create a [GitHub OAuth app](https://github.com/settings/developers) with that callback address. Make the package `memory-map-api` public.
5. Run `uv run infra/setup.py app --commit <full commit ID on main>`. Type the client secret there and nowhere else.
6. In the repo settings, set Pages to **GitHub Actions**. Add the repository variables `API_URL`, `AZURE_CLIENT_ID`, `AZURE_TENANT_ID` and `AZURE_SUBSCRIPTION_ID`.
7. Run the latest **Publish** workflow again.

**Normal use:** merging to `main` publishes the change after CI passes. If the new API does not answer, the site is not changed.

| Need | Command |
|---|---|
| Stop the API and its costs | `uv run infra/setup.py stop` |
| Start it again | `uv run infra/setup.py start` |
| Change the client secret, or sign out everywhere | Run the `app` step again |
| Delete everything on Azure | `uv run infra/setup.py remove` |

The budget sends an email at EUR 1 and EUR 2 a month. It does not stop anything.

**Undo a change to the data:** stop the API. In the Azure portal, open the storage account, the container `journal` and the file `memories.db`. Under **Versions**, make an earlier version current, and then start the API. Restore a deleted photo in the same way. Versions are kept for 7 days.

## Boundaries and baseline

Local mode has no sign-in, so keep it on loopback. Only public mode may be reachable from the internet. SQLite and uploads live under ignored data/ or MEMORY_DATA. No client data or personal images. Photo validation limits accepted files to 8 MiB and 24 megapixels. Local mode retains original bytes including EXIF until F03. Fixtures are original drawings generated with Pillow, with synthetic GPS, timestamp and orientation. No external photos or licences are required.

The `baseline-1` tag intentionally ignores orientation (B01, rotated.jpg), reverses coordinates in GET /memories/near (B04) and skips entries on later pages (B05). The near radius uses decimal degrees. For B03 and B06 use the inert review cases in api/tests/review_cases.json. The live API rejects invalid uploads and uses server-generated storage keys. Do not deploy the baseline.

Later product changes start with GitHub issues. Keep the two baseline tags immutable.

## Golden path v1.0

The local history records the walking skeleton at `baseline-0` and adoption at `baseline-1`. Run `python scripts/gp.py report` to see the three team overlays and any drift. Compare with the independent distribution from the app root using `uv run --project ../golden-path/tools/gp gp check`.

The Web, API and Media teams share a repository so cross-area tickets can be tested and reviewed in one PR. Each owns its AGENTS.md, team instructions and team skills. Replace the local CODEOWNERS stand-in `@lab-owner` with verified owners before enabling GitHub review. Shared files change via the distribution. The issue forms capture readiness, the PR template records AI assistance and reviewers verify the tests and scope.

Keep live Copilot use on hold until P0 passes. For a future authorised CLI exercise, use `python scripts/test_writer.py "Write a regression test for the linked issue"` with the real CLI on PATH. The launcher sets GP_AGENT for hook enforcement. The security reviewer profile has read and search tools only. Guard decisions are recorded under .github/hooks/logs without prompt contents. Hook timeouts and commands executing project code can bypass these checks. Use disposable, synthetic workspaces and independent network controls.
