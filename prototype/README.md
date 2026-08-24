# Customer-Specific Roadmap Intelligence — Prototype

**What this is:** A working prototype of the roadmap intelligence system described in `Customer-Specific Roadmap Intelligence - Solution Architecture.md`. It runs entirely on invented (but realistic) sample data so you can see, test, and hand off the logic to engineers without needing access to any live system.

**What this is NOT:** This prototype is not connected to Salesforce, Jira, Confluence, or any other real system. No customer data is used. No real API keys are required. Everything runs from the fixture files in `data/`.

---

## Quickstart — install and run in under 5 minutes

**Prerequisites:** Python 3.11 or later. Check with `python --version`.

```bash
# 1. Go to the prototype folder
cd prototype/

# 2. Install the one dependency (PyYAML) and the test runner
pip install -r requirements.txt

# 3. Run from the src/ directory
cd src/

# List the 10 pilot accounts
python -m roadmap accounts

# Generate a roadmap for account ACC-001
python -m roadmap roadmap --account ACC-001

# Export it to a Markdown file
python -m roadmap roadmap --account ACC-001 --export ../out/acc-001.md

# Show capability gaps vs segment peers
python -m roadmap gaps --account ACC-001

# Coverage report: which SKUs and initiatives are unmapped?
python -m roadmap coverage

# Review AI-suggested capability→initiative links (accept/reject)
python -m roadmap review

# Evaluate matching precision, recall, and deliberate omissions
python -m roadmap evaluate
```

**Run the tests:**
```bash
cd prototype/
python -m pytest tests/ -v
```
All 21 tests should pass with no API key required.

**Enable AI narrative generation (optional):**
```bash
export OPENAI_API_KEY=sk-...
python -m roadmap roadmap --account ACC-001
```
Without the key, the prototype falls back to deterministic keyword matching — the logic is identical; only the narrative text differs.

---

## How it works in plain language

1. **You own certain products** (SKUs) — that's recorded in Salesforce contracts and entitlements.
2. **Those products map to capabilities** — what the product actually *does* for the customer, described in plain language. This mapping lives in `data/capability_map.yaml` — the one new artefact introduced by the system.
3. **Capabilities are being advanced by Jira initiatives** — features your engineering team is building.
4. **The system joins those three facts** to produce a personalised roadmap: "This customer owns these capabilities, and here are the initiatives that will improve them."
5. **Evidence is carried inline** — every item shows which Salesforce entitlement, Jira initiative, and engagement note backs it up.
6. **AI only writes narratives** — it cannot change which items appear, their dates, or their confidence bands. Run the tests to see this guaranteed in code.

### Resolution order

Roadmap links are resolved deterministically first: active SKU entitlements are
looked up through the curated SKU→capability→initiative map. Only initiatives
with no curated path are offered to the offline/LLM suggestion layer, and every
resolved link is labelled `curated` or `suggested`. The `evaluate` command runs
the matcher against the hand-labelled fixture set in `tests/eval/`.

---

## Confidence bands

| Band | What it means |
|---|---|
| **High** | Curated human-approved link — completely trustworthy |
| **Medium** | Curated mapping exists, or a strong semantic suggestion (review required) |
| **Low** | Weak semantic suggestion (review required) — excluded from customer export |

---

## Disclosure classification

Every initiative carries one of three labels:

| Label | Who sees it |
|---|---|
| `public` | Shown in all customer-facing exports |
| `limited` | Shown to the CSM only; use `--allow-limited` flag |
| `internal` | **Never shown** — filtered before assembly, tested in `tests/test_disclosure.py` |

---

## Architecture map — which file does what

| Architecture doc section | File(s) in prototype |
|---|---|
| Section 4: Data model (11 entities) | `src/roadmap/models.py` |
| Section 3: Source system adapters | `src/roadmap/sources/base.py` (interfaces), `sources/fixtures.py` (implementation) |
| Section 4: Capability map (one new artefact) | `data/capability_map.yaml` |
| Section 4: Commercial join (entitlements) | `src/roadmap/entitlements.py` |
| Section 5: Hybrid mapping Option E | `src/roadmap/mapping.py` |
| Section 6: AI layer — propose, narrate, never assert | `src/roadmap/ai.py` |
| Section 4/6: Gap detection by set arithmetic | `src/roadmap/gaps.py` |
| Section 3/6: Disclosure classification filter | `src/roadmap/disclosure.py` |
| Section 6: Confidence bands + evidence provenance | `src/roadmap/evidence.py` |
| Section 7: Roadmap assembly | `src/roadmap/generate.py` |
| Section 7: Slide/Markdown export | `src/roadmap/export.py` |
| Section 7: CLI entrypoint | `src/roadmap/cli.py` |

---

## For engineers: how to connect real data

The entire prototype is built behind two interfaces in `src/roadmap/sources/base.py`:

- `SalesforceSource` — commercial data
- `JiraSource` — delivery data

To connect a real system, create a new file (e.g. `sources/salesforce_live.py`) that subclasses the relevant ABC and implements its methods with real API calls. Then pass an instance of your class to `generate_roadmap()` in `generate.py`. **Nothing else in the codebase changes.**

### Salesforce adapter

Create a class that extends `SalesforceSource` and implement these methods:

| Method | Salesforce object(s) | Fields needed | OAuth scope |
|---|---|---|---|
| `get_accounts()` | `Account` | `Id`, `Name`, `Segment__c`, `Region__c`, `AnnualRevenue`, `Industry`, `CSM__c`, `RenewalDate__c`, `StrategicObjectives__c` | `api` (read-only) |
| `get_contracts(account_id)` | `Contract` | `Id`, `AccountId`, `StartDate`, `EndDate`, `Status`, `TotalContractValue`, `CurrencyIsoCode` | `api` (read-only) |
| `get_entitlements(contract_id)` | `Asset` or `OrderItem` / custom entitlement object | `Id`, `ContractId`, `Product2Id`, `Quantity`, `Status`, `StartDate`, `EndDate` | `api` (read-only) |
| `get_skus()` | `Product2`, `PricebookEntry` | `Id`, `Name`, `ProductCode`, `Family`, `IsActive`, `Description`, `IsBundle__c` (custom), `IsRetired__c` (custom) | `api` (read-only) |

**Discovery action:** Confirm whether your org uses `Asset`, `OrderItem`, or a custom entitlement object for the `get_entitlements()` method — this is the first question to answer in the two-week discovery sprint.

**Recommended Salesforce API:** REST API for single-account queries; Bulk API 2.0 for initial full-data loads. See: https://developer.salesforce.com/docs/atlas.en-us.api_rest.meta/api_rest/

### Jira adapter

Create a class that extends `JiraSource` and implement these methods:

| Method | Jira REST endpoint | Fields needed | OAuth scope |
|---|---|---|---|
| `get_initiatives()` | `GET /rest/api/3/search` with JQL `issuetype = Initiative` | `id`, `key`, `summary`, `description`, `status`, `fixVersions`, `components`, `priority`, `labels`, custom field `Disclosure Classification` | `read:jira-work` |
| `get_epics(initiative_id)` | `GET /rest/api/3/search` with JQL `parent = <initiative_key>` | `id`, `key`, `summary`, `fixVersions`, `status` | `read:jira-work` |
| `get_releases()` | `GET /rest/api/3/project/{projectKey}/versions` | `id`, `name`, `releaseDate`, `released`, `archived`, `description` | `read:jira-work` |

**Discovery action:** Confirm whether `Initiative` is an issue type in your Jira instance, or whether initiatives are represented differently (e.g. as Epics at the top of the hierarchy). Also confirm whether `parent` JQL or `Epic Link` is used for your project type (classic vs next-gen).

**Note on disclosure field:** The `Disclosure Classification` field on initiatives is the most critical governance field. It must be a custom field with values `public`, `limited`, `internal`. If it doesn't exist, the discovery sprint should create it before ingestion begins.

### Confluence adapter

The `ConfluenceSource` interface in `base.py` is implemented as a no-op stub in the MVP. To wire up real Confluence narrative:

| Method | Confluence REST endpoint | OAuth scope |
|---|---|---|
| `get_page_text(page_id)` | `GET /wiki/rest/api/content/{id}?expand=body.storage` | `read:confluence-content.all` |
| `get_pages_linking_to_jira_key(jira_key)` | `GET /wiki/rest/api/search?cql=text ~ "{jira_key}"` | `read:confluence-content.all` |

**Discovery action:** Check whether your Confluence pages already use Jira issue macros. If they do, `get_pages_linking_to_jira_key` will return useful narrative context for free.

---

## What access you will need to take this to production

For a complete non-technical explanation of the access and permissions required for each system, see the section above. In summary, the production system needs **read-only** access to three systems:

1. **Salesforce** — API access (read-only) to Account, Contract, entitlement objects, and Product2. No write-back. Connected app with the `api` OAuth scope.
2. **Jira Cloud** — Read-only OAuth 2.0 app with `read:jira-work` scope. No changes to how Jira is used.
3. **Confluence Cloud** — Read-only OAuth 2.0 app with `read:confluence-content.all` scope. Optional for the MVP.

The prototype requires no credentials at all and no network access.

---

## Deliberate messiness in the fixture data

The fixtures include the data quality problems the architecture document warns about, so the coverage and reconciliation reporting has something real to find:

| Messiness | Where | How the prototype handles it |
|---|---|---|
| Retired SKU still on a contract | SKU-011 on CON-001/ACC-001 | Flagged in `warnings`, excluded from capability resolution |
| Duplicate SKU (same ProductCode) | SKU-006 and SKU-012 both `TAX-ADV-RPT` | Reported by `coverage` command |
| Initiative with no capability mapping | INIT-015 (Predictive filing calendar) | Reported as unmapped by `coverage` command |
| Un-curated capability link | INIT-003 mapped to CAP-012 with `curated: false` | Shows as Medium confidence |
| Internal initiative | INIT-014 (microservice rewrite) | Filtered before output; tested in `test_disclosure.py` |
