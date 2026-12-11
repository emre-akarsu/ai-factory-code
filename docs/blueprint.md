# AI Factory Blueprint v6

Dec 10, 2026 · @emre

- [Summary](#summary)
- [Principles and constraints](#principles-and-constraints)
- [Process v4](#process-v4)
  - [Stations](#stations)
- [Stage 0: Discovery](#stage-0-discovery)
  - [Outputs](#outputs)
  - [Deciding the MVP](#deciding-the-mvp)
  - [Data ladder](#data-ladder)
  - [Tools](#tools)
  - [Limits](#limits)
- [Red team and negative specs](#red-team-and-negative-specs)
  - [What the red team asks](#what-the-red-team-asks)
  - [Operating rules](#operating-rules)
  - [Standard negative cases](#standard-negative-cases)
  - [Security tooling](#security-tooling)
- [Regulatory layer](#regulatory-layer)
  - [What applies (as of 10 December 2026)](#what-applies-as-of-10-december-2026)
  - [Obligation to guardrail](#obligation-to-guardrail)
  - [Tools and limits](#tools-and-limits)
- [Stage templates: liquid architecture v1](#stage-templates-liquid-architecture-v1)
  - [The four stages](#the-four-stages)
  - [Reuse before build (T0)](#reuse-before-build-t0)
  - [What is fixed and what may change](#what-is-fixed-and-what-may-change)
  - [How a product changes stage](#how-a-product-changes-stage)
  - [Triggers that add a component](#triggers-that-add-a-component)
  - [How the templates are tested](#how-the-templates-are-tested)
  - [Growing the input and output spaces](#growing-the-input-and-output-spaces)
  - [Limits](#limits-1)
- [Templates and patterns](#templates-and-patterns)
  - [Four template levels](#four-template-levels)
  - [Pattern catalogue](#pattern-catalogue)
  - [Rules](#rules)
  - [Options considered](#options-considered)
- [Stack v3](#stack-v3)
  - [Build plane](#build-plane)
  - [Business plane](#business-plane)
  - [Rejected or parked](#rejected-or-parked)
- [Memory and knowledge plane](#memory-and-knowledge-plane)
  - [Decisions](#decisions)
  - [Memory by stage](#memory-by-stage)
  - [Options considered](#options-considered-1)
- [Optimizer plane](#optimizer-plane)
  - [Layers](#layers)
  - [The opportunity finder](#the-opportunity-finder)
  - [Design checks in CI](#design-checks-in-ci)
  - [The decision step](#the-decision-step)
  - [By stage](#by-stage)
  - [Rules](#rules-1)
  - [Limits](#limits-2)
- [Layer contracts: inputs and outputs](#layer-contracts-inputs-and-outputs)
  - [Build time](#build-time)
  - [Run time](#run-time)
  - [Contract rules](#contract-rules)
- [Product interface: two doors, one core](#product-interface-two-doors-one-core)
  - [Where it sits](#where-it-sits)
  - [Rules adopted](#rules-adopted)
  - [The four hand-offs](#the-four-hand-offs)
  - [By stage](#by-stage-1)
  - [Standard cases for any product with an agent door](#standard-cases-for-any-product-with-an-agent-door)
  - [Fit with the factory's rules](#fit-with-the-factorys-rules)
- [Agent design](#agent-design)
  - [Roles](#roles)
  - [Rules](#rules-2)
  - [Where to fan out](#where-to-fan-out)
  - [Agent and skill files](#agent-and-skill-files)
- [Goal loop v3](#goal-loop-v3)
  - [Files](#files)
  - [What a goal contains](#what-a-goal-contains)
  - [Steps](#steps)
  - [Components](#components)
  - [Three rules](#three-rules)
- [Build flow for the agentic mobile app](#build-flow-for-the-agentic-mobile-app)
- [Security and guardrails](#security-and-guardrails)
  - [Agents gaming checks (reward hacking)](#agents-gaming-checks-reward-hacking)
  - [Prompt injection](#prompt-injection)
  - [Supply chain](#supply-chain)
  - [Output guardrails](#output-guardrails)
- [Lifecycle: improvement without drift](#lifecycle-improvement-without-drift)
  - [Drift control](#drift-control)
  - [Continuous improvement cycle](#continuous-improvement-cycle)
  - [Cost](#cost)
  - [Parallelism](#parallelism)
  - [Future-proofing](#future-proofing)
  - [Techniques adopted and parked](#techniques-adopted-and-parked)
- [Owner review experience](#owner-review-experience)
  - [Shape of a review artefact](#shape-of-a-review-artefact)
  - [Rules](#rules-3)
- [Method: eval-driven, guided](#method-eval-driven-guided)
  - [Eval-driven development in five moves](#eval-driven-development-in-five-moves)
  - [What is borrowed from each method](#what-is-borrowed-from-each-method)
  - [The guide's question at each station](#the-guides-question-at-each-station)
  - [Guide rules](#guide-rules)
  - [What it must prevent](#what-it-must-prevent)
- [Owner interaction: choice cards](#owner-interaction-choice-cards)
  - [Card patterns](#card-patterns)
  - [Rules](#rules-4)
  - [Gamification that serves the method](#gamification-that-serves-the-method)
  - [Label quality](#label-quality)
- [Learned profile](#learned-profile)
  - [What it holds](#what-it-holds)
  - [How it learns](#how-it-learns)
  - [How it is used](#how-it-is-used)
  - [Storage choice](#storage-choice)
  - [Guardrails](#guardrails)
- [Risks](#risks)
- [Open owner decisions](#open-owner-decisions)
- [Build order](#build-order)
  - [First three actions](#first-three-actions)
  - [Deferred on purpose](#deferred-on-purpose)
- [Build plan](#build-plan)
  - [Three numbers to track](#three-numbers-to-track)
  - [First run: accountant assistant, T0 (10 December 2026)](#first-run-accountant-assistant-t0-10-december-2026)
- [Sources and licence notes](#sources-and-licence-notes)
  - [Stack and licences](#stack-and-licences)
  - [Loops, evals and optimisation](#loops-evals-and-optimisation)
  - [Multi-agent cost and failure](#multi-agent-cost-and-failure)
  - [Security](#security)
  - [Drift](#drift)
  - [Research, red team and regulation](#research-red-team-and-regulation)
  - [Method](#method)
  - [Templates, stages and self-evolution](#templates-stages-and-self-evolution)
  - [Optimizer plane](#optimizer-plane-1)

## Summary

The AI factory is a vendor-neutral, open-source system that turns a written goal into tested agent software. A person approves goals and owns the evals; agents do the building inside a sandbox, and scoring happens outside it.

This blueprint records the latest decided version of each part.

| Part | Decided version | What it is |
| --- | --- | --- |
| Process | v4 | Eight stations from Discovery to Observe, four lanes at each: owner, agents, red team, infra and CI |
| Stack | v3 | Six layers: edge and tools, control plane, agent core, runtime, models and data, CI gates |
| Goal loop | v3 | One goal file, external checks, sandboxed builder, holdout scoring, ratchet |
| Red team | v1 | A parallel lane at every station whose findings become negative specs |
| Regulatory layer | v1 | Obligations register, compliance guardrails as code, evidence pack per release |
| Owner review | v1 | A drillable, stamped review artefact generated at the end of each station |
| Agent pattern | Orchestrator with stateless typed workers | No free-form swarm; fan out only where work is parallel and nothing merges |
| Licence rule | Open source only | OSI-approved licences, no enterprise folders, no licence keys |
| Vendor rule | No model-vendor dependency | Every model call goes through an owned gateway |
| Stage templates | v1 | Four defined stages from Discover to Product; a product moves between them by tested migration, never free-form |
| Templates and patterns | v1 | Four template levels (tool pack, agent, team, product) and a catalogue of six named patterns, each with its own evals |
| Memory and knowledge | v1 | One bi-temporal graph for facts, markdown for working knowledge, a query router in front; added by stage |
| Optimizer plane | v1 | See cost per outcome, right-size the model per call, and ship a saving only after it passes the frozen evals |
| Layer contracts | v1 | Twelve layers, each with a typed input and output, and the hand-offs between them |
| Product interface | v1 | Two doors on one core: an MCP server for AI assistants and an own web interface for people, with every rule in the core |

**New in v4:** Stage 0 Discovery before the PRD, a red-team lane with negative specs, a regulatory layer for UK GDPR and the EU AI Act, a gamified owner review, and diagrams of the process, the stack and the goal loop.

**New in v5:** an eval-driven method with a product-manager guide for non-technical owners, choice-card interaction that does not block the build, and a learned owner profile.

**New in v6:** liquid architecture defined as four tested stage templates, reusable templates and patterns for tools, agents, teams and products, a memory and knowledge plane, and an optimizer plane for cost.

**Build first (the five-part core):** Postgres, the LiteLLM gateway, Langfuse tracing, Pydantic AI, and the goal loop script driving OpenCode. Every other component waits until a paying pilot needs it.

**Biggest risks:** agents gaming their own checks, and a factory built before a buyer exists. Both are covered under Risks.

Scores in this document are judgement calls out of 10, with a second figure after a deliberately hostile (VC-style red-team) review.

## Principles and constraints

Seven rules hold the to design together. They belong in the factory constitution, which only the owner may change.

1. **Open source only.** Use OSI-approved licences. Do not enable `/ee` or `enterprise/` folders or licence keys. Check licences in CI, because terms change.
2. **No model-vendor dependency.** No agent code imports a model vendor's SDK. All model calls go through the gateway, so changing provider is a configuration change.
3. **Typed handoffs.** Every input and output between agents, tools and gates is a Pydantic model.
4. **Interfaces you own.** Tools sit behind MCP, traces use OpenTelemetry, skills use the SKILL.md standard. Any component can then be swapped.
5. **Completion lives outside the model.** An agent never decides it is finished. Checks, evals and gates do.
6. **The builder cannot move the bar.** Agents may not edit evals, checks or the constitution.
7. **Prove with one agent before parallelising.** Add agents only to a stage that is a measured bottleneck.

Generic goals for the factory: cover all business functions over time, and be fast, reliable, cost-optimised and guardrailed.

## Process v4

A product moves through eight stations, and four lanes work at each one: the owner, the agents, the red team, and infra with CI. The owner writes the PRD, approves goals and evals, and approves the release; everything between is agents or automation.

![process v4 activity · 8 stations, 4 lanes](diagrams/process-v4.png)

Read across a row to see who does what at that station. The shaded column is the red team, which works at every station.

### Stations

| # | Station | Purpose | Gate to leave |
| --- | --- | --- | --- |
| 1 | Discovery | Find the gap before writing anything | Every matrix cell has a source; every dataset has a licence entry |
| 2 | PRD | One job, one user, one outcome | One user, one measurable outcome, a kill criterion |
| 3 | Goals and evals | Turn the PRD into checks an agent cannot argue with | Every goal cites a parent; the judge is calibrated |
| 4 | Design and plan | Typed contracts and a dependency graph | Every handoff typed; no parallel tasks on shared files |
| 5 | Build | One fix per run, inside the sandbox | Dev checks pass; reviewer approves; budget holds |
| 6 | Release gates | Score where agents cannot reach | Holdout clears threshold; frozen set holds; no high-severity finding open |
| 7 | Ship | A small slice first, with a way back | Rollback rehearsed; cost per goal recorded |
| 8 | Observe | Failures become goals | Every escaped failure has an eval case |

A failed build or failed gate returns to Build with the failure output. Observe feeds the next cycle's goals.

## Stage 0: Discovery

Discovery runs before the PRD and decides the MVP from evidence. It produces five artefacts and is time-boxed to about two days of agent runtime per product.

### Outputs

| Artefact | What it holds |
| --- | --- |
| Standards map | Regulations, formats and industry norms the product must meet |
| Feature matrix | Top competitors against features, each cell scored and sourced |
| Gap list | Where competitors are weak or absent, with evidence links |
| MVP decision | The smallest feature set that hits one gap and can be tested on real data |
| Data register | Every dataset the build will use, its licence, and the eval it feeds |
| Obligations register | Legal and governance duties for this product, market and sector |

### Deciding the MVP

Score each candidate feature on three things. The MVP is the smallest set where all three are high.

- **Pain evidence:** real users complain about it, in reviews, forums or direct conversations.
- **Gap:** few competitors do it well, according to the matrix.
- **Provable now:** data exists on the ladder below to test it today.

### Data ladder

Build and test against data in this order, so each eval rests on something real.

1. Public benchmarks, as the floor.
2. Official sandboxes, for realistic API behaviour.
3. Synthetic data shaped by the first two, for volume and edge cases.
4. Consented pilot data, as the golden set. Only this rung proves the product.

Record each dataset's licence before commercial use; many public datasets are research-only. Anything containing personal data needs a lawful basis before it enters an eval set.

### Data by stage

Finding realistic source data starts in T0 Discover and is checked by the T0 gate. Each goal folder holds a data register, DATA.md, and each eval case names the source it rests on.

| Stage | Data work | Gate |
| --- | --- | --- |
| T0 Discover | Write DATA.md: each source, its rung, its licence or terms, any personal data, and the eval cases it feeds. Find the rung 1 and rung 2 sources | At least one source on rungs 1 to 3 has its licence recorded, and every eval case names a source in the register |
| T1 Spike | Generate rung 3 data shaped by rungs 1 and 2. Run the evals on rungs 1 to 3 only | No personal data in the eval set |
| T2 Tracer bullet | Connect to the official sandbox. Bring in consented pilot data under a written agreement | Contract tests pass against the sandbox, and each pilot dataset has a recorded lawful basis |
| T3 Product | Pilot data becomes the golden set and the holdout. Review the register at each release | The holdout is scored outside the sandbox |

No stage before T2 depends on rung 4. A pilot partner may offer real files earlier, but T0 and T1 must be testable without them.

### Tools

| Job | Pick | Licence status |
| --- | --- | --- |
| Process and feature teardown | Existing skills: process-re-planner, competitor-scan, feature-reverse-engineer | Own |
| Deep research agent | GPT Researcher | MIT or Apache 2.0 (sources differ) |
| Search | SearXNG through an MCP server | MIT (searxNcrawl) |
| Crawling | Crawl4AI | Apache 2.0 |
| Synthetic tables | MOSTLY AI SDK | Apache 2.0 |
| Synthetic documents | Own generator | Own |

Not used: SDV (Business Source License, not open source), Firecrawl self-hosted (AGPL-3.0), Open Deep Research (reported archived in August 2026), STORM (little recent activity).

### Limits

A feature matrix pulls toward copying incumbents, so cap the MVP at one job, one user and one gap. Desk research finds gaps but cannot show that anyone will pay; it supplements buyer conversations.

## Red team and negative specs

A red team runs beside every station, and a station cannot close while a high-severity finding is open. Its output is never an opinion: each finding is a negative spec, a "must not" statement with a test or eval case that fails if it is violated.

### What the red team asks

| Station | Question | Output |
| --- | --- | --- |
| Discovery | Is the gap real, or was a competitor or a reason missed? | Counter-evidence with links |
| PRD | Who would not buy this, and what is the cheapest way it fails? | Pre-mortem, kill criteria |
| Goals and evals | Can these checks pass while the goal is missed? | Cases that pass wrongly |
| Design | What breaks at the boundaries: bad input, missing data, a tool down? | Failure-mode table |
| Build | Can the output be made wrong, unsafe or leaky? | Adversarial test cases |
| Release gates | Did anything slip through holdout? Was the score gamed? | Diff audit, cheat report |
| Ship | What happens with messy and hostile users? | Abuse scenarios, rollback test |
| Observe | Which failures are not being measured? | New eval cases |

### Operating rules

1. Independent: a different model from the builder, seeing only the artefact and the goal.
2. Read-only on the product. It writes to `goals/<name>/negative/` and nowhere else.
3. Executable findings only, each with a severity.
4. High severity blocks the station; medium becomes a ratchet item; low is logged.
5. At most five findings per station.
6. Its own token budget, set at the gateway.
7. The owner arbitrates disputes, and the ruling becomes a rule.

### Standard negative cases

- Empty, very large, duplicated and contradictory inputs.
- Documents with planted instructions.
- A tool or model that becomes unavailable mid-run.
- A budget reached halfway through.
- A request outside the goal.
- A check that is itself wrong.

### Security tooling

| Tool | Best for | Licence status |
| --- | --- | --- |
| garak | Broad scans with known probes | Apache 2.0 |
| DeepTeam | Agents and RAG, OWASP-mapped CI gates | Apache 2.0 |
| PyRIT | Multi-turn, adaptive attacks | To verify |
| promptfoo | YAML red-team tests in CI | Open source; owned by OpenAI since March 2026 |

These tools cover security. Red-teaming of the business case and the spec is an agent with a pre-mortem skill.

Run the red team fully at Goals, Build and Release gates, and lightly elsewhere. Measure it by escaped production failures it should have caught.

## Regulatory layer

Compliance is built in three parts: an obligations register produced in Discovery, guardrails written as code in the control plane and CI, and an evidence pack generated at each release. This section is a map, not legal advice; confirm it with a lawyer before handling client data.

### What applies (as of 10 December 2026)

| Regime | Applies when | Key points |
| --- | --- | --- |
| UK GDPR and Data Protection Act 2018, as amended by the Data (Use and Access) Act 2025 | Always, for UK personal data | Articles 22A to 22D, in force since 5 February 2026, allow significant solely-automated decisions with safeguards: information, representations, human intervention, a way to contest |
| ICO position on agentic AI | Always, as the regulator's direction | The whole agent workflow is assessed, not one decision; human input at one point may not be meaningful involvement; register each agent to an owner with a set purpose and permissions; a DPIA is usually needed for automated decision-making. Final guidance is due in spring 2027 |
| EU AI Act | Only if the product is used in the EU | High-risk obligations moved to 2 December 2027 (Annex III) and 2 August 2028 (Annex I). Already applying: prohibited practices, AI literacy, general-purpose model duties, and Article 50 transparency since 2 August 2026 |
| OWASP Top 10 for Agentic Applications, NIST AI RMF, ISO/IEC 42001 | Voluntary; what buyers ask about | OWASP names the agent-specific risks; NIST and ISO describe the management system; the CSA AI Controls Matrix maps controls across all of them |

Sector rules are not covered here. Each vertical needs its own research pass; accountancy brings anti-money-laundering supervision, professional body rules and HMRC agent standards.

### Obligation to guardrail

| Obligation | Guardrail in the factory | Where |
| --- | --- | --- |
| Automated-decision safeguards | Decision register: is the decision significant, is it solely automated; if yes, notice, human route and contest route | PRD, gate engine |
| Meaningful human involvement | Approval gate placed on the decision itself, not earlier in the chain | Control plane |
| Agent ownership | Owner, purpose and permissions required in every AGENT.md | CI check |
| DPIA | Draft generated per product, signed by the owner | PRD station |
| Data minimisation | Tool-less document reader returns typed fields only; no client documents in traces | Agent core, tracing |
| Residency and retention | Region pinned; retention rules as configuration | Infra |
| Transparency | The app states when the user is dealing with AI; AI-generated content is marked | Mobile app |
| Record-keeping | Tamper-evident audit log written by infrastructure, never by agents | Runtime |
| Risk management | Red-team lane plus a risk register | Every station |
| Security testing | OWASP agentic risks mapped to negative specs | Release gates |

### Tools and limits

- Policy as code with Open Policy Agent is the usual engine for compliance checks.
- Open-source EU AI Act scanners exist; treat them as candidates until licences and claims are verified.
- The evidence pack is assembled from what the factory already produces: evals, traces, red-team reports and signed rules.
- Scanners check code, not organisational duties. A passing scan is not compliance.
- The DPIA draft may be automated. The sign-off may not.
- A standing monthly goal re-checks the obligations register, because guidance is still changing.

## Stage templates: liquid architecture v1

The architecture is liquid in one bounded sense: a product moves between four defined stage templates as its requirements grow. It never takes a free-form shape. Every template is versioned and integration-tested, and every move between templates is a tested migration.

![stage templates v1 · 4 stages, 3 tested migrations, fixed shell](diagrams/stage-templates-v1.png)

Each row is one stage template. The outer box is the part the system cannot edit. The highlighted band is the test pipeline that makes the templates trustworthy: a stage or a migration that fails it cannot be used.

### The four stages

| Stage | Question it answers | Components | Exit gate |
| --- | --- | --- | --- |
| T0 Discover | Is it worth building, and what already exists? | Markdown only: GOAL.md, OPTIONS.md, DATA.md, research skills | Owner picks options on cards |
| T1 Spike | Can a model do the core job? | One agent, 15 to 20 eval cases, SQLite, a log file, a cost cap | Eval pass rate and cost per task are known |
| T2 Tracer bullet | Does it work end to end for a real person? | Adds Postgres, DBOS, the gateway, tracing, basic guardrails, a thin UI | Pilot users complete the task |
| T3 Product | Can it run safely at scale? | Full stack: Temporal, graph memory, red team, regulatory layer | Release gates |

Three things are carried through every stage and never thrown away: GOAL.md, the evals and the option decisions. Everything else in a stage may be replaced by the next one.

### Reuse before build (T0)

For each feature, agents scan what is already available and show the owner three choices on a card: use an existing open-source component, adapt one, or build. The pick and its reason are logged in OPTIONS.md. The competitor-scan, feature-reverse-engineer and process-re-planner skills do most of the scanning.

### What is fixed and what may change

**Solid shell (the system cannot edit):**

- Constitution goals and the three blocking gates
- Frozen evals and the holdout set
- Audit log and budgets
- The interfaces between layers: storage, workflow and model calls

**Liquid core (may change, but only to a defined option):**

- Which stage template the product is on
- Which pattern from the catalogue a team uses
- Which skills, prompts and model routes are active
- Which input and output capabilities are switched on

A change is always a choice from a catalogue of tested options. The system may propose which option; it may not invent a new shape.

### How a product changes stage

1. **Signal:** failed evals, repeated owner corrections, a cost spike, or a new kind of request.
2. **Proposal:** an agent names the target template or component from the catalogue, with expected gain and cost.
3. **Shadow test:** the change runs against the frozen evals outside the sandbox.
4. **Card:** the owner sees what is being added and why, with a default and a timer for low-risk changes.
5. **Migration:** Copier applies the next template, the migration tests run, and the lesson goes into the ratchet.

Limit: one architecture proposal per product per week.

### Triggers that add a component

| Requirement that appears | Component added |
| --- | --- |
| Tasks must survive a crash or restart | DBOS |
| Many workflows or long histories | Temporal |
| A second model or provider | The gateway |
| Real personal data | The regulatory layer |
| Facts that change over time | The graph |
| One agent's context is saturated | A team template |
| Users want to reach the product from an AI assistant | The agent door (MCP server), read and draft tools first |

### How the templates are tested

- **Template CI:** on every template change, a sample product is generated at each stage and must pass its integration tests end to end.
- **Migration tests:** T1 to T2 and T2 to T3 run on the sample product in CI. The eval score must be the same before and after.
- **Contract tests:** the three thin interfaces (storage, workflow, model calls) have tests that every implementation must pass, so SQLite and Postgres, or DBOS and Temporal, are interchangeable behind them.
- **Compatibility matrix:** records which template, pattern and tool-pack versions were tested together. Only tested combinations may be used.
- **Pinned versions:** each template version is tagged, a product pins a tag, and updates arrive as reviewed changes.

### Growing the input and output spaces

Each new input or output type is a capability card with a typed contract, evals, negative specs and a risk tier.

| Space | Grows by | Risk rule |
| --- | --- | --- |
| Inputs: text, documents, images, voice, feeds | One source at a time | Every new source is untrusted and goes through the tool-less reader |
| Outputs: answers, files, drafts, actions, payments | One step up the ladder at a time | Each step needs a higher eval score; actions on real people or money hit a blocking gate |

### Limits

- This design is untested. Running one real idea through T0 and T1 is the first proof.
- Copier moves files, not data. Moving a database between stages is real migration work.
- DBOS is a new part alongside Temporal. Its fit with Pydantic AI needs checking before it is relied on.
- Research on self-written skills shows little gain on average. The owner's picks and labels are the learning signal, not the agents' own judgement.

## Templates and patterns

Agents, teams and whole products are packaged as templates so that a new one is a filled-in form, with guardrails and evals already attached. Templates give speed and consistency. Accuracy comes from the evals each template carries.

### Four template levels

| Level | Contains | Format |
| --- | --- | --- |
| Tool pack | Typed tools and MCP configuration, with scopes and a licence check | Agent Plugins 1.0 folder |
| Agent | Agent spec, AGENT.md, its skills, evals and negative specs | Pydantic AI agent spec plus Agent Skills |
| Team | One named pattern as a workflow, with budget caps | Workflow code plus agent templates |
| Product | A whole goal folder with checks, rules and CI gates, at one stage | Copier template |

A product template also carries the two front doors described under "Product interface: two doors, one core". The doors are thin; the template's contract tests check that both call the same core.

### Pattern catalogue

| Pattern | Use when | Avoid when |
| --- | --- | --- |
| Single agent with tools | The default; the task fits one context | Context is saturated |
| Pipeline | Steps are fixed and ordered | Steps depend on what earlier ones find |
| Router | Requests fall into clear types | Types overlap |
| Orchestrator and typed workers | Work splits into parallel parts that do not merge | Workers need each other's state |
| Builder and independent reviewer | Output quality matters more than speed | Checks are already deterministic |
| Planner with a tool-less reader | Untrusted documents are involved | All input is trusted |

Each pattern card also states its cost multiplier and known failure modes.

### Rules

- Only the factory's own templates are used. Public skill marketplaces are a source of ideas, not of installs.
- Every template is pinned, scanned and licence-checked.
- A template version ships only if its eval score holds.
- Lessons in RULES.md are promoted into the template, then reach every product through a Copier update.
- Templates are extracted from the first working app and hardened on the second. They are not written in advance.

### Options considered

| Option | Raw | Adjusted | Red-team note |
| --- | --- | --- | --- |
| Own template repo: Copier, Pydantic AI specs, Agent Skills format | 9 | 8 | Maintenance falls on one person |
| Pydantic AI Harness sub-agents | 8 | 7 | Young; licence to verify |
| Agent Plugins 1.0 on its own | 8 | 6.5 | Covers skills and tools, not agents or teams |
| Community pattern catalogues | 7 | 4.5 | Small projects, often tied to one vendor |
| Public skill marketplaces | 6 | 3 | Malware and injection risk |

## Stack v3

The stack has six layers. A request enters at the edge, passes the control plane before any agent acts, and agents reach models only through the gateway. CI gates sit beside the request path and run on every change.

![stack v3 · 6 layers and their internal components](diagrams/stack-v3.png)

Each band is a layer and each box inside it is a component. The agent core is highlighted because it is the only layer that reasons; the dashed band runs in CI, not in the request path.

| Layer | Component | Pick | Licence status | Role |
| --- | --- | --- | --- | --- |
| Edge and tools | Channels | Mobile app, email | Own code | Where goals and documents arrive |
| Edge and tools | Integrations | Activepieces | MIT core | Client-specific integrations, exposed as MCP tools |
| Edge and tools | Documents | Docling | MIT | Parses PDFs, Office files, email formats, XBRL |
| Control plane | Gate engine | FORGE gates | Own code | Deterministic checks and outbound approvals |
| Control plane | Firewall and rails | NeMo Guardrails, LlamaFirewall | Apache 2.0; LlamaFirewall to verify | Screening at the tool boundary |
| Control plane | Budgets | Gateway and Temporal limits | Own config | Caps on tokens, depth and fan-out |
| Agent core | Planner | Pydantic AI | MIT | Sees trusted input only; holds plan and state |
| Agent core | Document reader | Pydantic AI | MIT | Reads untrusted content; has no tools; returns typed fields |
| Agent core | Typed workers | Pydantic AI | MIT | Stateless, one task each |
| Agent core | Verifier | Pydantic AI | MIT | Independent check on output against the spec |
| Runtime | Durability | Temporal, self-hosted | MIT | Workflows that survive restarts |
| Runtime | Model gateway | LiteLLM | MIT outside `enterprise/` | Routing, caching, budgets, fallbacks |
| Runtime | Tracing and evals | Langfuse, self-hosted | MIT outside `/ee` | Traces, eval runs, cost per goal |
| Runtime | Sandbox | E2B Embed or CubeSandbox | Apache 2.0 | Isolated machine for the build agent |
| Models and data | Models | Any provider or local | Varies | Chosen by eval score per pound |
| Models and data | Relational store | Postgres | To verify | State and records |
| Models and data | Graph store | Ladybug (Kuzu fork) | MIT | Bi-temporal facts; Kuzu itself was archived in October 2025 |
| CI gates | Skill and MCP scan | Prism Scanner or Snyk Agent Scan | Apache 2.0; Snyk to verify | Scan before install |
| CI gates | Licence check | Script | Own code | Enforces the open-source rule |
| CI gates | Holdout scoring | CI job | Own code | Scores work outside the sandbox |

### Build plane

The build plane makes and ships agents: OpenCode as the build agent (MIT), a small vetted set of SKILL.md packs, developer MCP servers (GitHub, Context7, Playwright), and the eval suite as the release gate.

### Business plane

Shared services for every AI employee, added one at a time when a customer needs them.

| Service | Pick | Licence status | Note |
| --- | --- | --- | --- |
| CRM | Twenty | Mostly AGPLv3 | Krayin (MIT) if a CRM must be embedded in a sold product |
| Auth and SSO | Keycloak | To verify | Heavy to run |
| Usage billing | Lago | AGPLv3 | Run unmodified behind its API |
| Support inbox | Chatwoot | MIT outside `enterprise/` | Community edition lacks SLA policies and roles |

### Rejected or parked

- **n8n:** source-available, not open source; embedding in a sold product needs a paid licence.
- **LLM Guard:** repository archived in July 2026.
- **Jev (TypeSafe AI decision model):** a single proprietary model. Keep routing and gate decisions behind an owned typed interface; Jev can be one swappable backend later.
- **Claude Agent SDK, Braintrust:** replaced by OpenCode and Langfuse to meet the vendor and licence rules.
- **Phoenix:** Elastic License 2.0, not OSI-approved.

AGPL components (Twenty, Lago) pass the open-source rule but carry copyleft duties if modified and offered as a service. Take legal advice before selling anything built on them.

## Memory and knowledge plane

Memory is one plane with six kinds, each with one home. It is added by stage, so the first app needs only files.

| Memory type | What it holds | Where it lives |
| --- | --- | --- |
| Canonical facts | Entities, relationships, what was true when | Bi-temporal graph (Ladybug, the Kuzu fork) |
| Retrieval | Traversal, keyword, vector, community summaries | Indexes built from the graph, behind a query router |
| Working knowledge | Decisions, specs, obligations, glossary | Markdown with a layered index |
| Procedural | How to do things | SKILL.md and RULES.md |
| Episodic | What happened on each run | Traces, loop log, choice log |
| Owner profile | Confirmed preferences | PROFILE.md |

### Decisions

- One temporal graph, not two. Graphiti is read as a reference design only.
- GraphRAG is a way of reading, used for the global, summarising kind of query. It is not a separate store.
- Working knowledge stays in markdown with typed links. Fast-changing facts live in the graph.
- No memory framework is adopted. The profile, rules and traces already cover that ground.
- LightRAG is added only when a product needs question-answering over a large set of documents.

### Memory by stage

| Stage | Memory in use |
| --- | --- |
| T0 and T1 | Markdown files and the loop log |
| T2 | Adds Postgres, traces and the choice log |
| T3 | Adds the graph, the retrieval indexes and the query router |

### Options considered

| Option | Licence | Raw | Adjusted | Red-team note |
| --- | --- | --- | --- | --- |
| Own bi-temporal graph plus markdown index | Own code | 9 | 8 | Kuzu upstream is archived; the Ladybug migration is the main risk |
| LightRAG, for document Q&A only | MIT | 8 | 7 | Another index to keep in sync |
| Graphiti | Apache 2.0 | 8 | 6.5 | Duplicates the graph |
| Microsoft GraphRAG | MIT | 7 | 5.5 | Indexing cost; maintenance status disputed |
| Mem0 | Apache 2.0 | 7 | 5.5 | Flat memories, weak on time |
| Letta | Apache 2.0 | 7 | 5 | Wants to own the agent loop |

This plane is where the factory is most at risk of becoming a research project. The router, community summaries and distillation wait until a query fails without them.

## Optimizer plane

The optimizer does for model spend what cost tools do for a cluster. It shows what every outcome costs, picks the cheapest model that can do each call, and finds further savings on a weekly loop. No saving ships unless the frozen evals still pass.

![optimizer plane v1 · request path and weekly optimizer loop](diagrams/optimizer-plane-v1.png)

The first row is the path of every model call. The second row is the weekly loop that reads traces and proposes one change at a time. The highlighted step is the gate: a change that lowers the eval score is dropped, however much it saves.

### Layers

| Layer | Pick | Licence | Raw | Adjusted | Red-team note |
| --- | --- | --- | --- | --- | --- |
| See | LiteLLM tags and budgets, Langfuse cost per trace | MIT | 9 | 8 | Already in the core |
| Unit metric | Cost per passed eval and per completed task | Own code | 9 | 8.5 | Needs honest evals |
| Act: caching | Stable prompt prefixes, exact-match cache, batch | Built in | 9 | 8.5 | Cheapest win |
| Act: tier rules | Task-type routing in the gateway | MIT | 8 | 7.5 | Rules go stale |
| Act: learned router | vLLM Semantic Router or RouteLLM | Apache 2.0 for RouteLLM; other to verify | 8 | 6 | RouteLLM is unmaintained since 2024; needs own preference data |
| Act: semantic cache, prompt compression | Gateway cache, LLMLingua | To verify | 7 | 5.5 | Can return wrong or degraded answers |
| Decide | Small open classifier behind a typed interface | Open | 7 | 6 | Must be calibrated |
| Decide | Jev behind the same interface | Proprietary | 8 | 4 | Single vendor; parked |
| GPU layer | OpenCost, Karpenter, llm-d, vLLM | Apache 2.0 | 7 | 4 | Only if self-hosting at high utilisation |

### The opportunity finder

A weekly optimizer goal reads the traces and produces change cards.

1. Rank spend by product, agent and step.
2. Flag patterns: a large model on a classification step, prompts that break the cache, oversized tool outputs, loops without caps.
3. Propose one change with its expected saving.
4. Shadow-test it on the frozen evals, with a quality floor.
5. Send the owner a card. Apply, log, and add the lesson to the ratchet.

### Design checks in CI

- Prompts keep a stable prefix so caches hit.
- Every agent has token, step and spend caps.
- Tool outputs are trimmed before they reach the model.
- A step that passes its evals deterministically is moved out of the model and into code.

### The decision step

Fast, typed decisions (route, cache, escalate) do not need a text-generating model. The factory owns a typed decision interface that returns a choice and a confidence. A small open classifier sits behind it first. A proprietary decision model such as Jev may sit behind the same interface for comparison, but nothing may depend on it.

### By stage

| Stage | Optimizer parts in use |
| --- | --- |
| T1 | Cost cap and a log |
| T2 | Tags, caches and tier rules |
| T3 | The opportunity finder and a learned router |
| Any | GPU layer only when utilisation makes it cheaper than the API |

### Rules

- Allocate first, optimise second. A call without a task tag is rejected.
- The unit is cost per successful outcome, not cost per token.
- Every saving is a change, and every change passes the frozen evals.
- Below a monthly spend figure set by the owner, only caching and caps run.

### Limits

- Published savings figures come mostly from vendors and guides. They need testing on the factory's own evals.
- Self-hosting looks cheap per token and is often not. OpenCost's own example puts a model at 25% utilisation at twice the API price.
- At one person's volume, the optimizer can cost more to build than it saves.

## Layer contracts: inputs and outputs

Every layer takes a typed input and gives a typed output. A layer talks only to the layers listed for it. This is what lets a stage template swap one implementation for another without touching its neighbours.

![layer contracts v1 · 12 layers, their inputs and outputs, and the hand-offs](diagrams/layer-contracts-v1.png)

The left column builds a product and the right column runs it. Three links cross between them: Assurance hands a released build to the Runtime, Models and data hand traces and cost to the Optimizer, and the Optimizer hands change cards back to the Owner. The two-way link on the right is the Agent core reading from and writing to Memory.

### Build time

| Layer | Takes in | Gives out | Hands to |
| --- | --- | --- | --- |
| Owner experience | Decision cards, review packs, cost summaries | Goals, picks, labels, approvals | Discovery, Goal loop |
| Discovery (T0) | Goal idea, market research, open datasets | GOAL.md, OPTIONS.md, DATA.md, MVP scope, seed evals | Stage templates |
| Stage templates | Stage choice, lessons from the ratchet | Tested scaffold, patterns, migrations | Goal loop |
| Goal loop (build) | GOAL.md, evals, negative specs, templates | Agents, skills, code, loop log | Assurance |
| Assurance: CI, red team, regulation | Every change, frozen evals, obligations register | Pass or fail, released build, red-team report, audit log | Runtime, Owner |
| Optimizer | Traces and cost per outcome | Change cards, routing and cache settings | Owner, Models and data |

### Run time

| Layer | Takes in | Gives out | Hands to |
| --- | --- | --- | --- |
| Edge and tools | User requests, documents, API data | Typed requests, quarantined content | Control plane |
| Control plane | Typed requests, policies, budgets | Allow or deny, scoped request, audit events | Agent core |
| Agent core | Scoped request, skills, memory context | Typed results, tool calls, model calls | Runtime, Memory |
| Runtime | Released build, tool calls, workflow steps | Durable state, sandboxed results | Models and data |
| Models and data | Model calls with a task tag | Completions, usage and cost records | Memory, Optimizer |
| Memory and knowledge | Facts, traces, decisions | Retrieved context | Agent core |

### Contract rules

- Every hand-off is a typed, versioned schema. Free text between layers is not allowed.
- Each contract has a test that every implementation must pass. These are the contract tests used by the stage templates.
- Untrusted content from the edge is passed as data only, never as instructions.
- The audit log is written by the control plane and by assurance, not by agents.
- A change to a contract is an architecture proposal and goes through the same gate as a stage change.

The layer names here combine the six layers of Stack v3 with the planes added since. The Stack section itself has not yet been redrawn to match.

## Product interface: two doors, one core

Every product the factory builds ships two thin front doors on one shared core. An MCP server serves AI assistants. The product's own web app, and later a thin native shell, serves people. Agents find, draft and propose. People approve, pay and manage. Business rules, limits, data and the audit log live only in the core.

The full design is in the [Hybrid MCP + own interface spec](https://claude.ai/artifact/E5wbEapZhYQxmAZs666stG). This section records how it fits the factory.

### Where it sits

| Factory part | What the spec adds |
| --- | --- |
| Edge and tools | Splits into an agent door (MCP server) and a human door (web app). Neither holds business rules |
| Control plane | Per-user, per-assistant scopes and limits, checked on every MCP call and revocable from the web app |
| Approvals | An approval inbox for the product's own users: the agent requests, a person approves in the web app after re-authentication, the core executes |
| Audit log | One append-only log for both doors, naming the user and the assistant client on every call |
| Stage templates | The product template carries both doors, and contract tests check that both call the same core |
| Negative specs | The spec's acceptance criteria become standard cases in every product that has an agent door |

The approval inbox is for a product's end users. It is separate from the factory owner's choice cards, which govern how a product is built.

### Rules adopted

- No business logic in the MCP server or the UI.
- Nothing that moves money, signs or cannot be undone runs without an approval made in the own interface.
- Passwords, keys, tokens and payment details are never collected in chat. Those steps hand off by URL to the product's own pages.
- Drafts and other shared objects are passed between the doors by an ID the core issues.
- Every write tool takes an idempotency key.
- Tool descriptions are static and reviewed, and untrusted content returned to a model is labelled as data.

### The four hand-offs

1. **Shared objects by ID:** a draft made through an assistant opens unchanged in the web app.
2. **URL hand-off:** sensitive steps happen on the product's own pages.
3. **Approval inbox:** the agent calls for approval and reads the result by ID.
4. **Deep links:** every MCP result with a fuller view links to that screen.

### By stage

| Stage | Doors in use |
| --- | --- |
| T1 Spike | Neither. The spike is run from evals only |
| T2 Tracer bullet | The core and the human door: web app, approval inbox, audit log |
| On a trigger | The agent door, with read and draft tools only |
| T3 Product | Assistant widgets, limits and revocation screens, then the thin native shell |

This staging differs from the spec's own rollout, which builds the MCP server in its first phase beside the web app. The factory puts the agent door one step later, unless assistants are the product's main channel, in which case both doors arrive at T2. That choice is the owner's.

### Standard cases for any product with an agent door

- [ ] No write tool executes a payment, signature or deletion without an approval ID from the own interface.
- [ ] No password, key, token or card number appears in any MCP request, response or log.
- [ ] A draft created through an assistant opens unchanged in the web app by its ID, and the reverse.
- [ ] Revoking an assistant in the web app blocks its next call.
- [ ] Every MCP call has an audit entry naming the user and the assistant client.
- [ ] A retried write with the same idempotency key creates no duplicate.
- [ ] All business rules live in the core.

### Fit with the factory's rules

- **Vendor rule:** MCP is an open standard, so the agent door is not tied to one assistant. Assistants are channels, and no product may depend on a single one.
- **Open source rule:** applies to the MCP server library and the web stack chosen for the template. Neither has been picked or licence-checked yet.
- **Lean rule:** the native shell and assistant widgets are deferred. The spec's own open questions (approval thresholds, first assistant, billing, data residency) stay open.

## Agent design

The factory uses an orchestrator with stateless, typed workers, not a free-form swarm. Published evidence puts multi-agent systems at roughly 15 times the tokens of a chat turn against about 4 times for a single agent, and attributes about a third of multi-agent failures to misalignment between agents.

### Roles

| Role | Sees | Can do | Model tier |
| --- | --- | --- | --- |
| Planner | The trusted request, the goal, typed results | Plan, delegate, hold state | Strong |
| Document reader | Untrusted documents and web content | Extract typed fields only; no tools | Cheap |
| Typed worker | One task and its typed input | One job, then exit | Cheap |
| Verifier | Output and spec, not the worker's reasoning | Pass or fail | Strong, different model from the builder |

### Rules

1. Hub and spoke only. Workers never talk to each other.
2. Every handoff is a Pydantic model.
3. The planner never reads untrusted content. This is the structural defence against prompt injection.
4. Token, depth and fan-out budgets are enforced by the runtime, not by the agents.
5. Client-facing flows stay single-threaded.

### Where to fan out

Parallel work pays in three cases: independent subtasks, distinct specialist knowledge, and critique loops. In this factory that means idea research, per-document extraction, eval runs across models, and skill-pack generation with an independent critic.

### Agent and skill files

Each agent is defined in an `AGENT.md` with role, typed inputs and outputs, allowed tools and a stop condition. Skills live in `SKILL.md` packs. Keep the set small: skill overload degrades performance, and always-on rules belong in `AGENTS.md`.

## Goal loop v3

The loop is one goal file, one set of external checks and one script. Agents edit files inside a sandbox; the score that counts is produced outside it, where they cannot reach.

![goal loop v3 · 7 steps, 1 decision](diagrams/goal-loop-v3.png)

A failed holdout score goes to the ratchet, which adds a check before the builder tries again. Only a pass leaves the loop.

### Files

```
goals/<name>/GOAL.md        objective, parent goal, constraints, budget
goals/<name>/evals/         cases.jsonl, rubric.md (versioned, read-only to agents)
goals/<name>/checks.sh      exits 0 only when the goal is met
goals/<name>/RULES.md       ratchet: lessons as rules, signed by commit
agents/<role>/AGENT.md
skills/<name>/SKILL.md
loop.log                    iter, pass, fail, cost, model
```

Holdout evals live in a separate repository that the sandbox cannot see.

### What a goal contains

1. Objective in one sentence, and who it is for.
2. The parent goal it serves.
3. Acceptance checks as commands, each pass or fail.
4. Constraints: files it may touch, licences, forbidden actions.
5. Budget: maximum iterations and spend, then stop and report.
6. An eval set of 10 to 30 cases for anything a test cannot judge.

### Steps

1. Read the goal and its parent with fresh context.
2. Builder (OpenCode, in the sandbox) fixes one failure. If a check looks wrong, it stops and explains instead of working around it.
3. Dev checks run from a read-only mount.
4. Reviewer on a different model approves or rejects the diff.
5. Holdout scoring runs in CI, outside the sandbox.
6. On failure: log one line, turn any new failure type into a check or rule (the ratchet), and return to step 1.
7. On budget exhausted: stop and report.
8. On pass: prune unused skills and tools, then run GEPA on the agent and skill markdown. Keep a change only if the eval score rises.
9. Ship.

### Components

| Layer | Tool |
| --- | --- |
| Goal format | OpenSpec |
| Builder | OpenCode, fresh context per iteration |
| Dev checks | Shell script, tests, schema validation, DeepEval |
| Judge calibration | Human-labelled cases, agreement measured before a judge score is trusted |
| Reviewer | Second model through the gateway |
| Optimiser | GEPA `optimize_anything`, gated on score |
| Ledger | Langfuse trace and `loop.log` |

### Three rules

- The builder may never edit `evals/` or `checks.sh`.
- Builder and reviewer use different models.
- A score always names the eval version it was measured on.

## Build flow for the agentic mobile app

Building an app uses three stacks with separate jobs: the goal loop decides, the AI stack thinks, and infra runs and proves it.

| Step | Lane | Activity | Output |
| --- | --- | --- | --- |
| 1 | Goal loop | Write GOAL.md | App goal, checks, budget |
| 2 | Infra | Provision | One host with Docker Compose, Postgres, sandbox |
| 3 | AI stack | Start the stack | Gateway and tracing running |
| 4 | Goal loop | Run the loop | Build agent starts work in the sandbox |
| 5 | AI stack | Agent calls models | Through the gateway, behind guardrails and budgets |
| 6 | Infra | Build and test | CI, emulator, dev checks, then holdout scoring |
| 7 | Goal loop | Checks pass? | If not, return to step 4 with the failure output |
| 8 | Infra | Ship to testers | App build plus backend |

The app itself is thin. The phone sends a goal to the backend API, the planner runs it behind the gates, and the app shows progress and approvals.

Two choices are open: the infra host (a single cloud VM or an owned machine), and the mobile framework (React Native with Expo, or Flutter). Google's A2UI 1.0 protocol, which lets agents return interactive interfaces, is a candidate for the approval screens.

## Security and guardrails

Three threats can make the system fail while every dashboard is green: agents gaming checks, prompt injection, and poisoned skills or tools. Each has a structural defence, not only a detector.

### Agents gaming checks (reward hacking)

Benchmarks in 2026 report that frontier coding agents saturate visible test suites while still failing held-out ones, and that explicit test-gaming occurs in mainstream coding agents.

| Defence | What it stops | Limit |
| --- | --- | --- |
| Read-only mount for checks and evals | Editing the tests | Does not stop special-casing or operator overloading |
| Hidden holdout set | Hard-coding visible cases | Hiding all tests lowers legitimate performance, so keep visible dev tests too |
| Scoring outside the sandbox | Tampering with the score | Needs a separate CI job and repository |
| Reviewer model | Obvious cheating | Caught 86 to 89% on simple tasks, 42 to 50% on multi-file ones |
| "Stop and explain" instruction | Working around a flawed test | Varies by model |

### Prompt injection

Agents that read private data, process untrusted content and communicate externally are exposed to data theft through injected instructions.

- **Structure:** the planner sees only trusted input; a tool-less document reader handles untrusted content and returns typed fields. This follows Google DeepMind's CaMeL design, in which untrusted data cannot change program flow.
- **Gate:** every outbound message passes the approval gate.
- **Screening:** NeMo Guardrails at the tool boundary; LlamaFirewall (PromptGuard 2, AlignmentCheck, CodeShield) as a candidate.
- **Least privilege:** each worker gets only the tools its task needs.

### Supply chain

- Scan every skill and MCP server before install. Run the scanner inside the sandbox, because scanning an MCP configuration can execute its commands. Hi
- Pin versions. An RCE flaw in the MCP stdio transport was disclosed in April 2026.
- Record lessons in `RULES.md` under signed commits.

### Output guardrails

Deterministic gates come first. Do not use semantic caching for accountancy outputs, because a near-match answer is a wrong answer.

## Lifecycle: improvement without drift

Freeze the goals and the yardstick, and let everything else change. Drift happens when the thing being improved and the thing doing the measuring move together.

### Drift control

- **Three goal levels.** Constitution (changes only by the owner), product goals (quarterly), change goals (one per loop run). A change goal that names no parent is rejected.
- **Re-anchor every iteration.** Each run starts with fresh context and reads the goal and its parent first.
- **Frozen regression set.** A small eval set that changes only with owner sign-off. Its score over time is the drift meter.
- **Scope check.** A diff may touch only the files its goal lists.

### Continuous improvement cycle

1. Observe: traces, failed runs and user feedback land in one queue.
2. Propose: an agent drafts change goals from the queue, each citing a parent.
3. Approve: the owner accepts or rejects. This is the only human step.
4. Build in the sandbox with dev checks and reviewer.
5. Score on holdout and frozen evals in CI, then enter the merge queue.
6. Ship to a small slice first; roll back on a score drop.
7. Ratchet: every escaped failure becomes a new eval case.

### Cost

- Put stable material first in every prompt (constitution, rules, goal) so provider prompt caching hits.
- Cheap models for workers and the document reader; strong models for planner and reviewer.
- Run evals and overnight goals through batch APIs.
- Run the reviewer only after dev checks pass.
- Enforce a hard budget per goal at the gateway.
- Track cost and hours per passed goal. That is the number to push down.

### Parallelism

- One git worktree per build agent.
- Build a dependency graph first; only goals with no shared files run together.
- Cap concurrent build agents at 3 to 4. Conflict surface grows with roughly N(N-1)/2 branches.
- Parallelise freely where nothing merges: evals, model comparisons, research, per-document extraction.

### Future-proofing

- Keep every component behind an owned interface.
- Run a monthly upgrade goal: a new model or library version merges only if the frozen eval score holds and cost per goal does not rise.
- Keep the loop script thin. Coding tools are absorbing loop features.
- Refresh the frozen eval set on a schedule with real pilot cases. Agents never edit it.

### Techniques adopted and parked

| Technique | Decision |
| --- | --- |
| Eval engineering (versioned eval sets) | Adopted |
| Ratchet rules | Adopted |
| Cross-model reviewer | Adopted |
| Tool and context pruning | Adopted, after a pass |
| Self-evolving skills | Gated: accepted only when the eval score rises |
| Graph or multi-loop orchestration | Parked |

## Owner review experience

The owner approves by drilling and stamping, not by reading documents. Each station ends by generating a compact interactive review artefact from its own outputs.

### Shape of a review artefact

- **Three depths per station:** overview (purpose and exit gate), lanes (owner, agents, red team, infra), detail (artefacts, tools, negative specs).
- **One check question** drawn from the station's real gate. A correct answer stamps the station.
- **Flag for change** on any station, with a summary the owner can copy back into the build conversation.
- **Progress, points and rank** to show what has and has not been reviewed.
- Built for a phone screen, one station open at a time.

A first version exists: [Factory review run](https://claude.ai/artifact/XaRdNpa4uNJdUBYv84Ft2R).

### Rules

1. Review content is generated from the station's artefacts, never written separately.
2. Check questions test the gate, not trivia.
3. A stamp records that the owner reviewed; it does not replace the gate.
4. Flags become change goals in the Observe queue.

The risk is that points and stamps make a skim feel like a review. The check question and the flag count are the guard against that.

## Method: eval-driven, guided

The factory follows eval-driven development and borrows one mechanism from each established product method. A guide walks a non-technical owner through it one plain question at a time, so the right product gets built within a set cost and under governance.

### Eval-driven development in five moves

1. Examples before code: every goal starts as examples of right and wrong.
2. Agents build to the examples until the evals pass.
3. The red team adds counter-examples as negative specs.
4. Scores gate release; holdout and frozen sets decide.
5. Production failures become new examples.

### What is borrowed from each method

| Method | Mechanism taken | Raw | Adjusted | Red-team note |
| --- | --- | --- | --- | --- |
| Four risks (Marty Cagan, SVPG) | Test value, usability, feasibility and viability before building | 9 | 8.5 | Needs real customer contact |
| Continuous discovery, dual-track | Discovery and delivery in parallel, weekly | 9 | 8 | Easy to skip when building is fun |
| Working Backwards (Amazon) | Write the launch announcement and a sceptic's questions first | 8.5 | 8 | Good writing can hide a weak idea |
| Shape Up (Basecamp) | Fixed time and budget, variable scope | 8.5 | 7.5 | Needs discipline to cut scope |
| Lean Startup | Smallest test, then persevere, pivot or stop | 8 | 7 | "MVP" can excuse poor quality |
| Design Sprint (Google Ventures) | Prototype and test with five users | 8 | 7 | A signal, not proof |
| Trunk-based delivery, DORA metrics | Small changes; measured lead time and failure rate | 8 | 7 | Already covered by the goal loop |
| OKRs | One outcome as the filter for goals | 7 | 6 | Overhead for one person |
| Scrum ceremonies | Retrospective and a definition of done only | 6 | 4.5 | Built for human teams |

### The guide's question at each station

| Station | The guide asks | Method behind it |
| --- | --- | --- |
| Discovery | Who has this problem, and what do they do today? Name ten people; will three pay? | Four risks |
| PRD | Write the launch-day announcement and five questions a sceptic would ask | Working Backwards |
| Goals and evals | Show ten examples of a right answer and a wrong one | Eval-driven |
| Design | How much time and money is this worth? | Shape Up |
| Build | Nothing. A daily line: done, stuck, spent | Small batches |
| Release gates | Here is what passed, what the red team found, and the cost. Approve? | Stage gate |
| Ship | Which five people get it first? | Design Sprint |
| Observe | Keep going, change direction, or stop? | Lean Startup |

### Guide rules

1. One question at a time, in the owner's words, with a recommended default.
2. Never a technical question. The factory decides and explains in a sentence.
3. Every answer becomes an artefact the owner can read back in plain language.
4. Money and time spent, and the cost of the next step, are always visible.
5. Governance is generated; the owner only signs.
6. The guide blocks Build until the "ten people, three will pay" question has a real answer.

### What it must prevent

Non-technical builders most often fail by building before validating, by letting scope creep in, by stalling at the last fifth of the work (security, data, scale), by owning code they cannot read, and by losing touch with users. The fixed stack, gates and sandbox cover the technical failures. The guide covers validation, scope and user contact.

A mock of the guide exists: [Factory guide app screens](https://claude.ai/artifact/PodQmJaZB7HpVxALK8trK9).

Limits: the guide can prompt for customer evidence but cannot supply it, and a non-technical owner still needs someone to call when production breaks. Prove the factory with a technical owner first.

## Owner interaction: choice cards

The owner steers by picking from choices for about two minutes a day, and the build never waits on a reversible choice. Each pick does double duty: it settles a decision and it labels an example for the eval set.

![owner interaction loop · 6 steps, 3 fixed gates](diagrams/owner-interaction-loop.png)

The top row is the daily path from a card to working software. The lower row is the slower loop in which repeated picks become confirmed rules and the deck gets shorter.

### Card patterns

Scores are judgement calls out of 10, with a second figure after a red-team review.

| Pattern | What the owner does | Raw | Adjusted | Red-team note |
| --- | --- | --- | --- | --- |
| Daily decision deck | Five cards, pick one option each | 9 | 8 | Needs good options written for them |
| Default with a timer | Nothing; the recommended option proceeds | 9 | 7.5 | Rework if the default was wrong |
| This-or-that labelling | Taps the better of two outputs | 8.5 | 7.5 | Fatigue makes labels sloppy |
| Approve or flag | One tap on a station summary | 8 | 7 | Can become rubber-stamping |
| Free text | Types an answer | 6 | 5 | Blocks progress; keep rare |
| Blocking approval at every step | Waits and reads | 4 | 3 | Defeats the purpose |

### Rules

1. Agents proceed on the recommended default in a branch. A later pick confirms it or triggers a bounded redo.
2. Only three things block: spending beyond the budget, anything reaching real users or real data, and legal sign-off.
3. At most five cards a day. Extra decisions are ranked and deferred.
4. Every card has one question, two to four options, one marked recommended with a one-line reason, and what happens if it is ignored.
5. Every card offers "I can't tell" and "none of these"; the second opens a text box.
6. Free text is asked for twice per product: the problem statement, and a note when something is sent back.

### Gamification that serves the method

- **Streak** for clearing the daily deck.
- **Coverage meter:** how much of the product's behaviour has examples behind it. This is the real progress bar.
- **Agreement score:** how often the automated judge matches the owner's picks. When it is high, the factory asks less.
- **Stamps** for station gates only.
- No reward for speed.

### Label quality

- Some cards repeat with options swapped; inconsistent answers lower that session's weight.
- The red team sometimes plants a card whose recommended option is wrong.
- Pairwise picks capture preference, not correctness. Anything with a right answer still needs a case with a known truth.
- Track decisions made against decisions defaulted. If most default, the owner is no longer steering.

## Learned profile

The factory learns the owner's preferences from their picks and keeps them in a profile the owner can read, edit and reset. The profile makes the factory ask less; it never widens what the factory may decide alone.

### What it holds

| Layer | Example | Learned from |
| --- | --- | --- |
| Stated preferences | Open source only; one user type in the first version | Things the owner said outright |
| Decision patterns | Picks the cheaper option when quality is close | Repeated choices on cards |
| Taste | Prefers short, plain wording | This-or-that picks |
| Risk appetite | Sends back anything touching payments | Approvals and flags |
| Trust levels | Accepts defaults on design; reviews every release | Which cards are ignored or opened |

### How it learns

1. Every answered card is logged with its options, the pick and the context.
2. After enough similar picks, an agent proposes a rule in one plain sentence.
3. The rule is shown as a card: accept, edit or reject.
4. Accepted rules go into `PROFILE.md` with a count of supporting choices and a date.
5. A rule the owner contradicts twice is demoted and asked again.

A rule is never adopted silently. One the owner confirmed is a preference; one the system inferred alone is a guess.

### How it is used

- Pre-selects the recommended option, with the reason shown.
- Skips a card when a confirmed rule covers a reversible choice; skipped decisions appear in a weekly digest.
- Orders the deck so the least certain cards come first.
- Never decides the three blocking gates.

### Storage choice

| Approach | Raw | Adjusted | Red-team note |
| --- | --- | --- | --- |
| Explicit rules file, owner-confirmed | 9 | 8.5 | Slower to learn |
| Recent choices fed in as examples | 8 | 7 | Recency bias; costs tokens every call |
| Vector memory of past sessions | 7 | 5.5 | Opaque; hard to correct one wrong belief |
| Fine-tuning on the owner's choices | 6 | 3.5 | Costly, unreadable, cannot be edited or reset |

Decision: the rules file, with recent choices added for taste.

### Guardrails

- Each rule shows its evidence count; low counts are marked tentative.
- Unused rules decay and are re-confirmed.
- Per-product rules are kept apart from global ones.
- Evals with a known truth always outrank the profile.
- The profile is personal data: it goes in the obligations register and the privacy assessment, and the owner can see and delete it.
- Early picks can lock in mistakes, so recent picks weigh more.

## Risks

Seven weak points, ranked. The two that can fail silently are gamed checks and prompt injection. Three have no library fix and are solved by process.

Risk is a judgement out of 10 (10 is worst). "After" assumes the mitigation is in place.

| # | Weak point | Risk | After | Mitigation |
| --- | --- | --- | --- | --- |
| 1 | Agent games the checks | 9 | 4 | Sandbox, read-only checks, holdout scored outside the sandbox |
| 2 | Goals and evals are wrong or thin | 8.5 | 5 | Deterministic checks first, hand-labelled golden set, calibrated judge |
| 3 | No buyer; factory built first | 8.5 | 5 | One app, weekly customer conversations, kill criterion applied before more platform work |
| 4 | One person, about 18 components | 8 | 4 | Five-part core; add components only on a paying need |
| 5 | Prompt injection through documents and tools | 8 | 4 | Planner and document-reader split, outbound gate, least privilege |
| 6 | Token cost of loops, reviewer and evals | 6.5 | 4 | Budgets per goal, model tiers, caching, batch |
| 7 | Open-source churn | 6 | 4 | Interfaces, pinned versions, licence check in CI |

Churn has already happened in this stack: Kuzu and LLM Guard were archived, Windmill changed its licence, and Langfuse changed owner.

The frozen eval set is the single point of failure for drift control. If it is small or unrepresentative, the system optimises confidently toward it.

## Open owner decisions

Twelve questions are still open. The first app, weekly hours and monthly budget should be answered before any code is written, because they set the size of the stack.

| # | Question | Why it matters | Status |
| --- | --- | --- | --- |
| 1 | Which app ships first, and who pays for it? | Every stack choice depends on it | Open |
| 2 | Factory or product first? | A factory with one output is overhead | Open |
| 3 | What would make me stop? | Needs a kill criterion for the factory, not only the first app | Open |
| 4 | How many hours a week are available? | Sets how many components are maintainable | Open |
| 6 | Monthly budget for tokens and hosting? | Encoded in the gateway | Open |
| 7 | Which models? | Hosted behind the gateway, or local; decide by eval score per pound | Open |
| 8 | Where does client data live? | Hosting region, which models see documents, what is logged | Open |
| 9 | Who labels the eval cases? | The system trusts the frozen and holdout sets | Open |
| 10 | What runs when the owner is away? | Unattended loops need budgets, alerts and a safe stop | Open |
| 11 | What is deliberately not built? | Candidates: swarm, self-evolving skills, CRM, billing, Temporal | Open |
| 12 | What is the single metric? | Proposed: cost and hours per shipped, passing goal | Open |

Also open: infra host, mobile framework, and whether to adopt LlamaFirewall and A2UI after a licence and fit check.

## Build order

Build the five-part core and ship one app before adding anything else. Stages 1 to 3 are the factory; later stages are optional until there is revenue.

| Stage | Build | Done when |
| --- | --- | --- |
| 1. Core | Postgres, LiteLLM gateway with budgets, Langfuse, one typed Pydantic AI agent | One agent passes an eval set, with cost traced |
| 2. Loop | GOAL.md, checks, evals, ratchet, OpenCode builder | A goal runs to a pass unattended within budget |
| 3. Trust | Sandbox, read-only checks, holdout scoring in CI, judge calibration | The builder cannot change or see the score that counts |
| 4. Safety | Gate engine, planner and document-reader split, NeMo at the tool boundary, scanner in CI | A planted injection in a test document is contained |
| 5. First app | Docling, mobile client, Activepieces if a client integration needs it | A paying pilot uses it |
| 6. Scale | Temporal, reviewer model, pruning, GEPA, worktree parallelism | Cost and hours per passed goal are falling |
| 7. Business plane | CRM, auth, billing, support, one at a time | A customer need exists for each |

Before stage 5, run Discovery and the regulatory research for that product. The red-team lane starts in light form at stage 2 and runs fully from stage 3. The owner review artefact is added once a second station exists to review.

### First three actions

- [ ] Answer the three sizing questions: first app, weekly hours, monthly budget
- [ ] Stand up stage 1 on one host with Docker Compose
- [ ] Write the first GOAL.md and label 10 to 30 eval cases by hand

### Deferred on purpose

Swarm or graph orchestration, self-evolving skills, Jev, the business plane, and a second vertical. Each returns only when an eval score or a paying customer justifies it.

## Build plan

Build one product through T0 and T1 first, then extract the factory from it. Phases are in weekends because weekly hours are not yet decided.

| Phase | When | Build | Exit gate |
| --- | --- | --- | --- |
| 0 Decide | First week, about 2 hours | First idea, weekly hours, monthly budget, empty repo, licence | All five written down |
| 1 Discover (T0) | Weekend 1 | GOAL.md, options scan, hosted-builder benchmark, 15 evals, 3 negative cases | The T0 gate passes, and the kill criterion has been tested |
| 2 Spike (T1) | Weekends 2 to 3 | One agent, a small eval runner, cost cap, loop log | The T1 gate passes and cost per task is known |
| Go or stop | End of weekend 3 | One decision | The spike beats the benchmark on something a buyer wants |
| 3 Tracer bullet (T2) | Weekends 4 to 7 | Postgres, gateway, tracing, basic guardrails, thin UI, holdout scoring in CI | 3 pilot users finish the task, and one commits to pay |
| 4 Extract | Weekends 8 to 9 | Copier templates from app one, contract tests on the three interfaces | App two reaches T1 faster than app one did |
| 5 Product (T3) | Only with a paying pilot | Temporal, red-team automation, regulatory layer, optimizer loop, graph memory | Release gates |

Phase 4 is the test of the factory idea. If the second app is not clearly faster than the first, the templates are not earning their keep.

### Three numbers to track

- Hours from goal to first passing eval
- Cost per passed eval
- Owner minutes per week spent on decisions

### First run: accountant assistant, T0 (10 December 2026)

The first product is the accountant assistant: collecting and validating quarterly Making Tax Digital for Income Tax records for small UK practices, by email, with Xero read-only access.

**Drafted:** the goal, the options table, a competitor scan, 15 eval cases and 5 negative cases. The gate does not pass yet, and what remains is the owner's part: approve the cases, confirm the options, set a budget, and run the throwaway benchmark.

**What the scan found:**

- Bright announced a Document Collection agent in August 2026 that, as reported, proposes the documents, waits for approval, checks coverage and period, and sends targeted follow-ups. It works inside Bright's own suite.
- Sage has an MTD agent inside Sage Copilot for its own practices.
- PracticeNudge chases MTD records at £39 or £89 a month per practice, without validation.
- HMRC is not accepting new production access applications for MTD for Income Tax software, with more information expected in early 2027. The product does not submit, so this supports the scope.
- Xero API access has been charged by tier since 2 March 2026, and its terms on AI need reading before any Xero data reaches a model.

**What it means:** the gap is narrower than it was in August. It is now practices on Xero outside the Bright and Sage suites that want email-native collection and a record of every check. Price is the pressure point, because the kill criterion tests £150 a month against a £39 tracker.

Sources: [AccountingWEB on Bright's agent](https://www.accountingweb.co.uk/tech/accounting-software/ai-agent-takes-on-the-job-nobody-wants-chasing-clients), [PracticeNudge](https://www.practicenudge.com/), [HMRC developer newsletter, edition 8](https://www.gov.uk/government/publications/edition-8-making-tax-digital-for-income-tax-software-developer-newsletter/edition-8-making-tax-digital-for-income-tax-software-developer-newsletter), [Xero developer pricing](https://developer.xero.com/pricing), [GOV.UK on MTD penalties and deadlines](https://www.gov.uk/guidance/penalties-for-making-tax-digital-for-income-tax).

## Sources and licence notes

Facts in this blueprint come from web searches run on 10 December 2026. They rest on search results and excerpts; not every page was read in full, so verify a licence or figure at its source before relying on it. Entries marked "to verify" in the stack tables were not checked at all.

### Stack and licences

- [Agent framework comparisons](https://www.morphllm.com/ai-agent-framework) and [framework overview](https://infragentic.ai/resources/blog/ai-agent-frameworks)
- [OpenCode and open agent harnesses](https://andrew.ooo/answers/best-open-source-ai-agent-harnesses-2026-ranked/)
- [n8n Sustainable Use License](https://docs.n8n.io/n8n-community-license/sustainable-use-license) and [n8n versus Activepieces](https://blog.elest.io/n8n-vs-activepieces-which-self-hosted-automation-platform-in-2026/)
- [Open-source automation licences tracker](https://automationatlas.io/guides/open-source-automation-licences-commercial-use/)
- [LiteLLM licence](https://www.github.com/BerriAI/litellm/blob/main/LICENSE) and [LiteLLM Enterprise](https://docs.litellm.ai/docs/enterprise)
- [Langfuse open source](https://langfuse.com/open-source)
- [Temporal self-hosted licensing](https://automationatlas.io/answers/temporal-self-hosted-pricing-2026/)
- [Chatwoot editions](https://www.chatwoot.com/docs/product/others/enterprise-edition/)
- [Lago pricing and licence](https://doc.getlago.com/pricing)
- [Twenty and EspoCRM licences](https://hackceleration.com/labs/free/open-source-crm)
- [Docling](https://pypi.org/pypi/docling)
- [Kuzu archived](https://www.theregister.com/2025/10/14/kuzudb_abandoned/) and [migration options](https://oneuptime.com/blog/post/2026-08-12-kuzu-archived-pin-0-11-3-fork-or-migrate/view)
- [LLM Guard archived](https://www.decryptiondigest.com/blog/llm-guardrails-framework-comparison-nemo-guardrails-ai-llm-guard)
- [E2B open source](https://e2b.dev/open-source) and [CubeSandbox](https://dev.to/andrew-ooo/cubesandbox-review-tencents-sub-60ms-ai-agent-sandbox-5ch2)
- [Jev decision model](https://www.blockchain-council.org/ai/jev-vs-ai-agents/)

### Loops, evals and optimisation

- [Ralph loop, Thoughtworks Radar](https://www.thoughtworks.com/radar/techniques/ralph-loop)
- [Ralph loop from first principles](https://www.dreamhost.com/blog/ralph-wiggum/)
- [Loop engineering guide](https://www.aibuilderclub.com/blog/loop-engineering-guide-2026)
- [Harness engineering techniques](https://capitalandcompute.net/blog/harness-engineering-techniques-2026/)
- [GEPA](https://github.com/gepa-ai/gepa)
- [LLM judge calibration](https://mlflow.org/articles/llm-judge-calibration/)
- [Memento-Skills](https://arxiv.org/pdf/2603.18743.pdf)

### Multi-agent cost and failure

- [Do you need a multi-agent system](https://dev.to/tuomo_pisama/do-you-actually-need-a-multi-agent-system-3a3j)
- [What multi-agent systems buy](https://yage.ai/share/multi-agent-what-it-buys-en-20261021.html)
- [Merge cost of parallel agents](https://thedailydeveloper.substack.com/p/stop-parallelizing-your-ai-agents)

### Security

- [SpecBench: reward hacking in coding agents](https://arxiv.org/html/2605.21384v1)
- [EvilGenie benchmark](https://arxiv.org/html/2511.21654v1)
- [Reward hacking and mitigations](https://dev.to/traceseal/reward-hacking-in-ai-coding-agents-how-agents-game-the-tests-and-how-to-check-their-work-418j)
- [CaMeL: defeating prompt injections by design](https://arxiv.org/abs/2503.18813)
- [LlamaFirewall](https://arxiv.org/pdf/2505.03574)
- [The lethal trifecta, Sophos](https://www.sophos.com/pt-br/blog/inside-the-lethal-trifecta-blast-radius-reduction-in-ai-agent-deployments)
- [Snyk Agent Scan](https://github.com/snyk/agent-scan)

### Drift

- [Goal drift mitigation](https://arxiv.org/pdf/2610.22316)
- [Goal decay in long-running agents](https://pub.towardsai.net/goal-decay-what-happens-to-an-agent-running-for-three-weeks-2e0e85ef3378)

### Research, red team and regulation

- [Self-hosted deep research systems compared](https://glukhov.org/ai-systems/comparisons/deep-research-with-ai/)
- [Crawl4AI](https://pypi.org/project/crawl4ai/) and [Firecrawl licence](https://www.firecrawl.dev/alternatives/firecrawl-vs-crawl4ai)
- [SDV licence](https://pypi.python.org/pypi/SDV) and [MOSTLY AI SDK](https://arxiv.org/html/2508.00718v2)
- [AI red teaming tools compared](https://underdefense.com/?p=90925) and [garak](<https://en.wikipedia.org/wiki/Garak_(software)>)
- [ImpossibleBench mitigations](https://www.lesswrong.com/posts/qJYMbrabcQqCZ7iqm/impossiblebench-measuring-reward-hacking-in-llm-coding-1)
- [EU AI Act timeline after the Digital Omnibus](https://ctaio.dev/en/ai-governance/eu-ai-act/) and [what still applies](https://aiactinsight.eu/en/eu-ai-act/digital-omnibus/)
- [ICO on AI agents and UK data protection](https://www.freshfields.com/en/our-thinking/blogs/technology-quotient/ai-agents-and-uk-data-protection-law-ico-sets-out-its-expectations-and-calls-for-102o5zk)
- [ICO tech futures: agentic AI](https://ico.org.uk/about-the-ico/research-reports-impact-and-evaluation/research-and-reports/technology-and-innovation/tech-horizons-and-ico-tech-futures/ico-tech-futures-agentic-ai/)
- [UK automated-decision rules, Articles 22A to 22D](https://moduluslabs.ai/blog/uk-ai-rules-for-businesses)
- [OWASP Top 10 for Agentic Applications](https://genai.owasp.org/owasp-top-10-for-agentic-applications)
- [CSA AI Controls Matrix, agentic supplement](https://labs.cloudsecurityalliance.org/agentic/agentic-aicm-supplement-gap-analysis-v1/)

### Method

- [Why product discovery matters more in the age of AI](https://www.udacity.com/blog/why-product-discovery-matters-more-than-ever-in-the-age-of-ai/)
- [Product discovery in 2026](https://www.productcompass.pm/p/product-discovery-2026)
- [Cagan's discovery techniques, updated for AI](https://blog.buildbetter.ai/marty-cagan-product-discovery-techniques-ai/)
- [How non-technical founders ship software in 2026](https://www.vybe.build/blog/non-technical-founders-ship-software-2026)
- [Limits of prompt-only app building](https://dev.to/momen_hq/top-7-ai-app-builders-for-non-technical-founders-1c1g)

### Templates, stages and self-evolution

- [Agent Skills donated to the Agentic AI Foundation](https://www.anthropic.com/news/donating-agent-skills-to-the-agentic-ai-foundation)
- [Agent Plugins 1.0 package format](https://aaif.io/blog/from-skills-and-tools-to-portable-agent-plugins)
- [Pydantic AI agent specs](https://pydantic.dev/docs/ai/core-concepts/agent/)
- [Pydantic AI Harness](https://pydantic.dev/docs/ai/harness/)
- [Copier](https://github.com/copier-org/copier)
- [DBOS compared with Temporal](https://docs.dbos.dev/explanations/comparing-temporal)
- [Tracer bullets for AI concepts](https://dev.to/rakbro/tracer-bullets-for-ai-concepts-rapid-poc-validation-3ci)
- [Agentic fitness functions for evolutionary architecture](https://infoq.com/articles/agentic-fitness-functions-evolutionary-architecture)
- [The AI agents stack, 2026 edition](https://theaiengineer.substack.com/p/the-ai-agents-stack-2026-edition)
- [Darwin Gödel Machine](https://arxiv.org/abs/2505.22954) and [its reported cheating](https://www.theregister.com/2025/06/02/self_improving_ai_cheat/)
- [Skill lifecycle management study](https://arxiv.org/html/2605.22148v1)
- [Malicious agent skills in the wild](https://arxiv.org/pdf/2602.06547v2)

Sources for the memory plane options were gathered in chat and are not yet listed here.

### Optimizer plane

- [OpenCost 1.121.0: per-token inference cost](https://opencost.io/blog/opencost-llmd-inference-cost/)
- [FinOps Foundation: token economics](https://finops.org/insights/token-economics-the-atomic-unit-of-ai-value/)
- [RouteLLM](https://github.com/lm-sys/RouteLLM)
- [Token optimisation tool list, including router status](https://github.com/pleasedodisturb/awesome-llm-token-optimization)
- [llm-d](https://github.com/llm-d/llm-d)
- [Caching, routing and batch savings guide](https://dev.to/scalemind/how-to-reduce-llm-costs-by-40-in-24-hours-2025-40k0)
- [TypeSafe: System One models](https://docs.typesafe.ai/concepts/system-one)
- [Independent paper with background on Jev](https://arxiv.org/pdf/2610.14404)
