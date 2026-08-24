# Customer-Specific Roadmap Intelligence

*An end-to-end solution architecture for generating customer-specific product roadmaps from existing Salesforce, Jira and Confluence assets.*

Prepared by Niall Kiernan, Senior Director — LOB Functional, Taxamo Product Management. 21 August 2026. Audience: Customer Success leadership, Product Management, Enterprise Architecture and Data Governance.

## Basis of this document

This design is written against the systems named in the brief — Salesforce, Jira, Confluence and Customer Success engagement records — and against the architectural patterns those platforms normally expose. It has not yet been validated against a live inventory of the tenant's objects, projects, spaces or APIs, so every statement about what data exists today is a hypothesis to be confirmed during the two-week discovery described in the MVP plan. Where a specific field, project convention or integration is named, treat it as the thing to go and check rather than as an established fact. No customer names, revenue figures, SKU codes or release dates appear anywhere in this document.

## 1. Executive Summary

Customer Success Representatives are being asked to answer a question that no single system can answer: what has this customer bought, what are they about to buy, what have we already promised them, and what is actually coming. The evidence is spread across commercial records in Salesforce, delivery records in Jira, and narrative product strategy in Confluence. Reassembling it by hand takes hours per account, produces answers that differ from representative to representative, and ages badly the moment a release slips. The cost is not only effort; it is the credibility risk of telling a customer something the roadmap no longer supports.

The recommended solution introduces a thin semantic layer — a product capability model — between the commercial catalogue and the delivery backlog, and drives an assisted generation experience on top of it. A SKU is mapped to the capabilities it entitles; capabilities are mapped to the Jira initiatives and Confluence documents that advance them; and the customer's entitlement set therefore resolves automatically into a filtered, evidenced roadmap. Nothing about this requires Jira to be restructured, and nothing requires the commercial catalogue to bend to engineering's project taxonomy. The two models are allowed to evolve independently, joined by a layer that is small enough to be governed by hand and stable enough to survive reorganisation on either side.

Artificial intelligence is used deliberately and narrowly. It proposes candidate mappings, drafts the customer-facing narrative and summarises engagement history; it does not decide entitlement, invent dates, or publish anything a human has not seen. Every assertion in a generated roadmap carries its source system, the record identifiers behind it, and a confidence band derived from how the link was established — deterministic join, curated mapping, or semantic inference. That distinction is the difference between a tool Customer Success trusts and one they quietly stop using.

An eight-week minimum viable implementation is achievable using assets that already exist. It covers a bounded set of the highest-revenue SKUs, a hand-curated capability map, read-only extracts from the three source systems, and a generated slide deck the representative reviews before it reaches a customer. From there the roadmap moves through automation of the mapping maintenance loop and finally to predictive intelligence — surfacing which roadmap items are most likely to matter to which accounts, and when to raise them.

## 2. Current State Assessment

The existing-data-first principle is not a preference here; it is the only route to a defensible delivery timeline. Salesforce, Jira and Confluence between them already hold every fact the target experience needs. What is missing is not data but the join. Before any new store is proposed, the inventory below should be confirmed field by field, because the answer to "does a product catalogue already exist" determines whether the mapping layer is a fortnight of curation or a quarter of data remediation.

| System | Data expected to exist today | Role in the target solution |
| --- | --- | --- |
| Salesforce — commercial core | Account, Contract, Order/Order Product, Asset, Product2 and PricebookEntry, Opportunity and OpportunityLineItem | System of record for who owns what and what is in pipeline; source of the SKU list |
| Salesforce — engagement | Success plans, case history, activity and call notes, renewal records, churn-risk flags | Evidence that a capability was discussed with the customer; input to gap detection |
| Jira — delivery | Projects, Initiative/Epic/Story hierarchy, fix versions, release dates, components, labels, status | System of record for what is planned and when it is expected |
| Confluence — strategy | Product vision, strategy pages, PRDs, release plans, roadmap pages, page labels and Jira macros | Narrative context, customer-value language, and an existing page-to-issue link graph |
| Product catalogue | Salesforce Product2 plus, in most organisations, a separate pricing or packaging spreadsheet held by Product Operations | Candidate master for product and SKU identity; reconciliation is the first discovery task |
| Licensing and provisioning | Entitlement or provisioning records in the product platform, often more accurate than the CRM | Reconciliation source where sold and provisioned entitlements disagree |
| Microsoft 365 | Account team channels, meeting notes and transcripts, QBR decks in SharePoint | Secondary evidence of what has been discussed; also the delivery surface for the generated deck |
| Existing integrations | Salesforce REST and Bulk APIs, Jira Cloud REST v3, Confluence Cloud REST, existing CRM-to-Jira connectors | All extraction runs on these; no new integration platform is required for the MVP |

Three questions decide the shape of the build, and all three can be answered in days rather than weeks. First, does Salesforce Product2 hold the complete, current SKU list, or is the authoritative packaging held outside the CRM? If it is complete, Salesforce becomes the commercial system of record and no new catalogue is built. Second, do Jira projects already carry product ownership metadata — a component scheme, a product field, or a stable project-per-product convention? Where they do, a portion of the mapping is free. Third, do Confluence pages already reference Jira initiatives through issue macros or explicit keys? That existing link graph is usually the single most valuable and least appreciated asset in the estate, because it supplies narrative for delivery items at no curation cost.

The realistic gaps are equally predictable. Jira hierarchies are inconsistent across product lines because they were built by different teams at different times. Retired and duplicate SKUs persist in the catalogue long after they stop being sold. Roadmap dates live in a mix of fix versions, custom fields and free text on Confluence pages. None of these block the MVP; all of them argue against any design that depends on a direct SKU-to-Jira-project join.

## 3. Target Architecture

The architecture is a five-layer pipeline with a governed semantic model at its centre. Read from left to right in a diagram: three source systems feed an ingestion layer; the ingestion layer lands raw extracts in a data layer; the data layer resolves entities and applies the capability model to produce a joined roadmap graph; an AI service layer proposes mappings and generates narrative from that graph; and a thin user interface presents the result inside the tools Customer Success already uses. Every arrow is read-only from the source systems. Nothing in this design writes back to Salesforce, Jira or Confluence, which removes an entire category of governance objection from the delivery path.

| Layer | Components | Responsibility |
| --- | --- | --- |
| Source systems | Salesforce, Jira, Confluence, licensing or provisioning platform, Microsoft 365 engagement content | Remain the systems of record; unchanged by this programme |
| Ingestion | Scheduled API extracts (Salesforce Bulk, Jira REST, Confluence REST), incremental by modified date, with a per-source watermark | Pull only the objects the model needs; carry record IDs and last-modified stamps for lineage |
| Data layer | Raw landing zone, conformed entity tables, the capability map, a link table of evidenced relationships, and a vector index over roadmap and strategy text | Entity resolution, deduplication, capability mapping, and storage of every link with its provenance and confidence |
| AI services | Embedding and retrieval service, mapping-suggestion service, narrative generation, summarisation of engagement notes | Propose, rank and explain; never the sole authority for an entitlement or a date |
| Experience | Account roadmap view, evidence drill-down, review-and-approve step, generated slide export | Select an account, review the generated roadmap, approve or correct, export for the customer conversation |
| Governance | Mapping stewardship workflow, audit log of generated outputs, confidentiality classification on roadmap items | Controls which roadmap items may be shown externally and records who approved what |

One control deserves to be called out separately because it is the thing most likely to cause harm if omitted. Not every roadmap item is externally shareable. Each initiative therefore carries a disclosure classification — committed, planned, exploratory, or internal-only — and the generation service refuses to place anything below the approved threshold into a customer-facing artefact. Dates follow the same discipline: quarters and release trains are shown, specific sprint dates are not, and any item whose delivery confidence is low is described as under consideration rather than planned.

## 4. Data Model

The model has eleven core entities across three domains. The commercial domain describes what the customer has bought or may buy. The delivery domain describes what is being built and when. The capability entity is the single bridge between them, and it is the only entity in the model that is created and maintained by this programme rather than inherited from a source system. Keeping that bridge narrow is the central design decision: one governed table, not a second product catalogue.

| Entity | System of record | Key relationships |
| --- | --- | --- |
| Customer | Salesforce | Parent of one or more Accounts; carries strategic objectives captured in the success plan |
| Account | Salesforce | Holds Contracts, Opportunities and engagement records; the entry point for the whole experience |
| Contract | Salesforce | Belongs to an Account; contains Entitlement lines and a renewal date |
| Entitlement | Salesforce, reconciled against provisioning | Links a Contract to a SKU with quantity, term and status; the factual basis of "what they own" |
| SKU | Salesforce Product2 / PricebookEntry | Sellable unit; rolls up to a Product and resolves to a set of Capabilities |
| Product | Salesforce, curated | Commercial grouping of SKUs; owned by a named product manager |
| Capability | New — the capability model | Many-to-many with SKU and with Initiative; the only bridge between commerce and delivery |
| Initiative | Jira | Advances one or more Capabilities; parent of Epics; carries a disclosure classification |
| Epic | Jira | Child of an Initiative; assigned to a Release through its fix version |
| Release | Jira fix versions and release plans | Supplies the timeline; expressed externally as a quarter, never a sprint date |
| Roadmap item | Derived | The customer-facing projection of an Initiative for one Account, with evidence, confidence and narrative |

Two supporting structures make the model work in practice. The first is an evidence link table: every relationship that is not a native foreign key — SKU to Capability, Capability to Initiative, Initiative to Confluence page, engagement note to Capability — is stored as a row carrying the source record identifiers, the method that created it, a confidence score, the steward who approved it, and the date. The second is a Confluence reference index built from existing Jira issue macros and inline issue keys, which supplies narrative for delivery items without any manual curation. Together they mean that any statement in a generated roadmap can be traced to its origin in a single query, which is what makes the output auditable rather than merely plausible.

Gap detection falls straight out of the model. Take the set of capabilities the account is entitled to, subtract it from the set of capabilities its peers in the same segment hold, or from the set referenced in the account's own discussions and open opportunities, and the remainder is the gap list. Each gap is then matched to the roadmap initiatives that would close it, which turns a static roadmap into a conversation about the customer's own objectives.

## 5. Mapping Strategy

This is the part of the design that determines whether the solution survives its second year. Five approaches were considered. They are not mutually exclusive; four of them are stages on the way to the fifth, and the recommendation is to build the hybrid deliberately rather than to arrive at it accidentally after two failed attempts.

### Option A — Direct SKU to product mapping

The simplest approach maps each Salesforce SKU straight to a Jira project or product component, and treats everything in that project as the customer's roadmap. It can be stood up in days where a clean project-per-product convention exists, and it is trivially explainable: the customer owns SKU X, project Y serves SKU X, here is project Y's roadmap. That is its entire case, and it is a real one for a first demonstration.

The problem is structural rather than technical. Jira project structures are created by engineering to organise delivery, and commercial SKUs are created by product marketing to organise revenue; the two are shaped by different forces and reorganise on different cycles. A single project routinely serves several SKUs, a bundled SKU spans many projects, and a platform project underpins everything without belonging to any SKU at all. Each reorganisation on either side silently breaks the mapping, and because the breakage is silent it is discovered by a customer rather than by a steward. Accuracy is acceptable for narrow single-product accounts and poor for bundled or platform-heavy ones; maintenance is low in effort but high in vigilance; scalability is weak because the mapping table grows with the product of two independently churning taxonomies. Recommended only as a throwaway proof of concept.

### Option B — SKU to capability to initiative mapping

Here a capability layer is inserted between the two worlds. A capability is a customer-meaningful unit of functionality expressed in the language a Customer Success Representative would use in a conversation — not a Jira component and not a price-book line. Each SKU declares the capabilities it entitles; each Jira initiative declares the capabilities it advances. The join between commerce and delivery is then made twice against a stable middle, rather than once against a moving target.

The benefit is durability. Capabilities change far more slowly than either SKUs or Jira projects, because they describe what the product does rather than how it is sold or how it is built. Repackaging a bundle touches only the SKU-to-capability side; a Jira reorganisation touches only the initiative side; neither propagates. The layer is also directly useful beyond this programme, since the same taxonomy serves pricing analysis, competitive comparison and win-loss reporting. The cost is that the taxonomy must be created and then curated: a first pass of roughly one hundred to two hundred capabilities is typically enough to cover a portfolio, and it requires product managers to agree on names, which is a governance exercise as much as a data one. Accuracy is high where the taxonomy is maintained and degrades gracefully where it is not — an unmapped initiative simply does not appear, rather than appearing wrongly. This is the recommended target state.

### Option C — Product taxonomy and knowledge graph

Option C generalises Option B into a graph: accounts, contracts, SKUs, capabilities, initiatives, releases, documents and engagement notes become nodes, and every relationship becomes a typed, weighted, dated edge. This is what makes multi-hop questions answerable — which roadmap items in the next two quarters touch capabilities that this customer discussed but does not own, ranked by contract value at risk. It also makes the evidence trail native rather than bolted on, because the path through the graph is the explanation. The cost is a genuine platform commitment: graph tooling, modelling skills, and an ingestion pipeline that maintains edges rather than rows. Build it only once the capability layer has proven its value; the graph is the natural home for the capability model, not a substitute for it.

### Option D — AI-assisted semantic mapping

This approach embeds SKU descriptions, capability definitions, Jira initiative summaries and Confluence page content into a shared vector space and infers the links from semantic similarity, with a language model adjudicating the shortlist. Its strength is coverage at near-zero curation cost: it will find the relationship between a SKU described in commercial language and an initiative described in engineering shorthand, and it degrades gracefully as new content appears without anyone updating a table. Its weakness is that similarity is not entitlement. Two initiatives can read almost identically and differ entirely in which SKU they serve, and a model asked to bridge that gap will do so confidently. Used alone, it produces a roadmap that is plausible everywhere and wrong in the places that matter most — which is the worst possible failure profile for a document a representative puts in front of a customer. Use it to propose links for human confirmation, never to assert them.

### Option E — Hybrid deterministic and AI model (recommended)

The recommended design splits the problem along the line where each technique is strong. Anything that touches entitlement, money or commitment is resolved deterministically: account to contract to entitlement to SKU comes from Salesforce foreign keys, initiative to epic to release comes from the Jira hierarchy, and initiative to Confluence page comes from existing issue macros. The one genuinely ambiguous join — capability to initiative, and to a lesser extent SKU to capability — is where AI earns its place, proposing candidate links with a similarity score and a rationale for a product manager to accept, reject or amend. Accepted links are written to the evidence table as curated, which permanently upgrades their confidence band and removes them from the suggestion queue.

The system therefore improves as it is used, and the improvement is monotonic: human decisions accumulate as deterministic facts rather than being recomputed by the model on every run. Coverage is high from the first day because semantic inference fills the unmapped space, while precision on the assertions that matter is protected because those assertions never rest on inference alone. Confidence banding makes the distinction visible to the representative rather than hiding it.

| Option | Expected accuracy | Maintenance | Scalability | Verdict |
| --- | --- | --- | --- | --- |
| A. Direct SKU to product | Adequate for single-product accounts; unreliable for bundles and platform work | Low effort, high vigilance; breaks silently on either side | Weak — mapping churns with two independent taxonomies | Proof of concept only |
| B. SKU to capability to initiative | High where curated; unmapped items are omitted rather than shown wrongly | Moderate — a stewarded taxonomy reviewed each quarter | Strong — both sides evolve independently | Target state |
| C. Knowledge graph | Highest — supports multi-hop reasoning and native evidence paths | Higher — platform, modelling skills and edge maintenance | Excellent | Phase 3 evolution of B |
| D. AI semantic mapping | Broad coverage, unreliable precision; fails confidently | Very low curation, but continuous evaluation required | Excellent technically, poor in trust terms | Suggestion engine only |
| E. Hybrid | High on committed facts, transparent where inferred | Moderate and decreasing as curated links accumulate | Strong | Recommended |

Implementation follows a fixed sequence. Extract the active SKU list and cluster it by product family. Draft the capability taxonomy from existing product marketing material and PRD headings rather than from a blank page, since the vocabulary already exists in those documents. Have each product manager confirm the capabilities for their own area, which bounds the review to a manageable size. Map SKUs to capabilities by hand for the highest-revenue eighty per cent of the portfolio. Then run the semantic suggestion pass across Jira initiatives, review the proposals, and let the curated set grow from there.

## 6. AI Design

The governing rule is that AI may propose, summarise and narrate, but may not establish fact. Entitlement, dates, contract terms and commitments are read from systems of record and passed through untouched. Everything a model generates is grounded in retrieved records supplied in the prompt, and any output that cannot be traced to a retrieved record is suppressed rather than shown with a caveat.

| Task | Role of AI | Control |
| --- | --- | --- |
| Determining what the customer owns | None | Deterministic read from Salesforce entitlements, reconciled with provisioning |
| Release dates and commitments | None | Read from Jira fix versions; expressed as quarters, never invented or interpolated |
| Capability to initiative mapping | Proposes ranked candidates with a rationale | Product manager accepts or rejects; accepted links become curated facts |
| Engagement note synthesis | Summarises what was discussed and extracts capability mentions | Each claim links back to the specific note or meeting record it came from |
| Gap identification | Ranks candidate gaps by relevance to stated objectives | The gap set itself is computed by set arithmetic, not generated |
| Customer value narrative | Drafts the wording of benefit statements and executive summaries | Grounded in Confluence and PRD text; reviewed by the representative before release |
| Presentation assembly | Selects and orders content into a deck | Fixed template; disclosure classification filter applied before rendering |

Confidence is reported in three bands rather than as a bare percentage, because a decimal number implies a precision the underlying method does not have. High confidence means the link rests on a system foreign key or a steward-approved mapping. Medium means a curated mapping exists but the supporting evidence is partial — for example an initiative mapped to the right capability but with no release assigned. Low means the link was proposed semantically and has not yet been reviewed, and low-confidence items are visible to the representative in the working view but excluded from any customer-facing export by default.

Every generated statement carries its evidence inline: the source systems consulted, the Salesforce records behind the entitlement, the Jira keys behind the timing, the Confluence pages behind the narrative, and the confidence band. This is not decoration. It is what allows a representative to answer the only question that matters when a customer challenges a slide, which is where the claim came from, and it is what allows the programme to measure and improve mapping quality over time.

## 7. MVP Plan

The minimum viable implementation is deliberately narrow: one product family, the twenty or so SKUs that carry most of its revenue, a hand-curated capability map, and a small set of pilot accounts chosen with their Customer Success Representatives. Extraction is nightly and read-only. The output is a reviewable roadmap view plus a generated slide deck. No write-back, no new platform, no change to how any source system is used. The purpose of the MVP is not to prove that the pipeline can run — that is never in doubt — but to prove that the capability taxonomy holds up when product managers argue about it and when a representative takes the result into a real customer conversation.

| Weeks | Workstream | Deliverable |
| --- | --- | --- |
| 1–2 | Discovery and data inventory | Confirmed field-level inventory of Salesforce, Jira and Confluence; answers to the three catalogue questions; pilot accounts agreed |
| 2–4 | Capability taxonomy | First-pass capability list drafted from existing marketing and PRD material, confirmed by the owning product managers |
| 3–5 | Ingestion and data layer | Nightly read-only extracts, conformed entity tables, evidence link table with provenance and confidence |
| 4–6 | Mapping and suggestions | Manual SKU-to-capability map for the pilot family; semantic suggestion pass over Jira initiatives with a review queue |
| 5–7 | Experience and generation | Account roadmap view with evidence drill-down, disclosure filtering, and export to a templated customer deck |
| 7–8 | Pilot and evaluation | Representatives run real account reviews; mapping precision, correction rate and time saved measured against a manual baseline |

The MVP is judged on four measures agreed before it starts: the proportion of generated roadmap items a product manager accepts without correction, the reduction in preparation time against a manual baseline captured in week one, the share of items carrying full evidence, and whether representatives choose to use the output in a customer conversation without rebuilding it themselves. The last measure is the honest one. If they rebuild the deck by hand, the mapping is not yet trusted, and no amount of pipeline maturity will fix that.

## 8. Phased Roadmap

| Phase | Indicative timing | Capability delivered | Success measure |
| --- | --- | --- | --- |
| 1. MVP | Eight weeks | One product family, curated capability map, generated roadmap view and deck with evidence and confidence | Representatives use the generated output in live customer conversations without rebuilding it |
| 2. Enhanced automation | Two to three quarters | Full portfolio coverage, self-service generation for all accounts, automated drift detection when SKUs or Jira structures change, stewardship workflow embedded in the product management cadence | Coverage of active SKUs and initiatives; mapping corrections trending down quarter on quarter |
| 3. Predictive intelligence | Year two | Knowledge graph, proactive alerts when a relevant item ships or slips, renewal and expansion prioritisation, feedback from customer conversations back into roadmap prioritisation | Measurable influence on expansion pipeline and renewal outcomes attributable to roadmap-led conversations |

Phase 2 is where the programme either becomes sustainable or quietly decays, and the deciding factor is ownership rather than technology. Drift detection — alerting a steward when a new SKU appears with no capability mapping, or when a Jira project is restructured beneath a mapped initiative — is what keeps the model current without a standing curation team. Phase 3 inverts the flow: once customer-specific roadmaps are generated routinely, the aggregate of which capabilities customers ask for becomes a genuine demand signal for product prioritisation.

## 9. Risks and Mitigations

| Risk | Consequence if unmanaged | Mitigation |
| --- | --- | --- |
| Entitlement data quality | The roadmap shows the wrong ownership, which destroys credibility on first contact | Reconcile Salesforce entitlements against provisioning records; flag discrepancies to the account team rather than silently choosing one source |
| Taxonomy gaps | Relevant roadmap items never surface, and the tool looks incomplete | Report unmapped initiatives and SKUs as an explicit coverage metric on the stewardship dashboard; omission is visible, never silent |
| SKU mapping complexity | Bundles, editions and regional variants defeat a one-to-one model | Model SKU-to-capability as many-to-many from the outset, with bundle expansion rules held in the mapping layer |
| Duplicate and retired products | Customers are shown roadmaps for products they no longer hold | Golden-record resolution on the product catalogue with lifecycle status; filter on active entitlements only |
| Roadmap ownership | Nobody maintains the capability map and it decays within two quarters | Assign each capability a named product manager; make mapping review a standing item in the quarterly planning cadence |
| Disclosure and governance | Unreleased or exploratory work reaches a customer and becomes an implied commitment | Disclosure classification on every initiative, enforced at generation; mandatory human approval before export; audit log of what was shown to whom |
| AI accuracy | Plausible but incorrect linkages are presented with unearned authority | AI proposes only; confidence banding is visible; low-confidence items are excluded from customer-facing output; a held-out evaluation set tracks precision over time |
| Adoption | Representatives revert to building decks by hand and the investment strands | Co-design with pilot representatives, deliver into the tools they already use, and treat correction rate as a product metric rather than user error |

## 10. Final Recommendation

Adopt the hybrid model built on a capability layer: deterministic joins for everything commercial and contractual, a governed SKU-to-capability-to-initiative mapping as the bridge between the commercial catalogue and the delivery backlog, and AI confined to proposing links and drafting narrative under human review. Deliver it as an eight-week MVP over one product family using existing Salesforce, Jira and Confluence APIs, and evolve the capability model into a knowledge graph only once it has earned its keep.

The case against the alternatives is a case about durability rather than capability. Direct SKU-to-Jira mapping is faster to build and fails the moment either taxonomy is reorganised, which in most organisations is within a year; worse, it fails silently. Pure semantic matching scales beautifully and cannot be audited, so it will be abandoned the first time a representative is contradicted by a product manager in front of a customer. A knowledge graph is the right long-term destination but a poor starting point, because the modelling investment lands before there is any evidence that the taxonomy is agreed. The capability layer is the smallest structure that absorbs change on both sides, and it is the only one of the five that gets more accurate the more it is used.

Measured against the success criteria, the recommendation reuses existing systems entirely and introduces exactly one new artefact, the capability map. It is explainable by construction, since every generated statement carries its source records and confidence band. It scales across all customers because the expensive work is per-capability rather than per-account, and adding an account costs nothing. It is auditable, because generated outputs are logged with the evidence and the approver. And it establishes a maintenance mechanism that fits the existing product management cadence rather than requiring a new team, which is ultimately what determines whether the link between commercial SKUs and roadmap artefacts is still trustworthy two years from now.

The immediate next steps are to run the two-week discovery against the field-level inventory in section two, nominate a pilot product family and three to five pilot accounts with their representatives, and confirm the product management owners who will steward the capability taxonomy. Those three decisions unblock the entire eight-week plan.
