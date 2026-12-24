Pipeline Orchestration Tool — Design Brief


Working name: TBD. Positioning: "Storybook + GitHub Actions for generative AI pipelines."
Standalone OSS project — unrelated to Chaas (JPMC internal skill marketplace) or GBX Genie
(Databricks conversational analytics DAG planner). Shares some infra thinking (Bedrock, DAG
patterns, FastAPI) but is its own product with its own ICP and business model.



1. Problem Statement

Generative AI asset pipelines (game dev) and agentic code dev pipelines share a shape — typed,
composable, multi-stage workflows over heterogeneous compute (local GPUs, cloud LLMs) — but no
existing tool serves both well:


ComfyUI: great node ecosystem, terrible as a scriptable orchestration layer; GUI-first.
Airflow/Prefect: general DAG orchestration, no concept of GPU/VRAM as a scheduling
constraint, no generative-stage primitives, no model lifecycle management.
Google ADK: agent+tool abstraction, agentic/non-deterministic, cloud-only (Vertex/Gemini),
no local GPU awareness. Workflow agents are converging toward DAGs — validates the direction.


Core thesis: the pipeline itself — typed, versioned, composable, authored in Python with a
visual canvas — is the product. Not the models, not the compute.

2. Target ICP

Primary: game dev (UE5/Unity asset pipelines — concept art → 3D mesh → texture → rig →
export). Secondary: code dev (PR review, test generation, CI/CD-style agentic pipelines).
Recommendation: narrow to game dev / UE5 for first 12 months, expand after.

Origin context: author already has a working end-to-end Hunyuan 3D 2.1 (HY3D) + text-to-image
pipeline, dual RTX 5060 Ti (32GB) + incoming dual RTX 3060 (24GB) machines, litellm + llama.cpp
serving Qwen3, Bedrock access, and a UE5 game project ("The Agency") as a live dogfood target.

3. Python SDK — Syntax Design

3.1 Core decorator model

Decorators attach metadata to plain functions at import time — no AST parsing, no source
transformation. This is the load-bearing simplification: "the transpiler is just decorators."

pythondef gpu(target: str, retry: int = 1, **kwargs):
    def decorator(fn):
        fn._pipeline_meta = PipelineMeta(
            compute=target,
            retry=retry,
            input_type=get_type_hints(fn),
            output_type=get_type_hints(fn).get("return"),
            **kwargs,
        )
        return fn
    return decorator

3.2 Stage definition

python@pipeline
def character_asset(prompt: str, quality: float = 0.8):

    @gpu("5060ti")
    def image(prompt: str) -> Image:
        return txt2img("hunyuan", prompt)

    @gpu("3060x2", retry=3)
    def mesh(image: Image) -> Mesh:
        return hy3d(image)

    @approve
    def asset(mesh: Mesh) -> GLB:
        return export(mesh, "glb")

    return prompt >> image >> mesh >> asset

3.3 Chaining grammar (>> operator, top-level chain only)

PatternSyntaxMeaningLinear pipea >> bsingle in, single outFan-outa >> [b, c]single out feeds multiple consumers (type match)Fan-in[a, b] >> cmultiple ins join into one consumer (type match on params)Split (multi-output)def f(...) -> tuple[X, Y]one stage, multiple typed outputsAmbiguous split (same type twice)@outputs(name=Type)disambiguate by nameBranchnested list with sub->> chainssequential sub-pipeline as one branch

Reserve >> for top-level chains only. Branches/parallel groups use nested list syntax to
avoid Python operator precedence ambiguity (>> binds tighter than |, which breaks naive
"branch merge via |" ideas):

pythonreturn A >> [
    B >> C,      # branch 1: sequential sub-pipeline
    [D, E],      # branch 2: parallel D and E
] >> F

3.4 Control flow primitives

PrimitiveDecoratorNotesConditional@branch(if_=..., else_=...)type T | None short-circuitsLoop@loop(max_iter=N, until=lambda x: ...)closures over pipeline params are Tier 3 (opaque)Fan-out@fan_out(n=N)fan.index injected — needs Pyright stubsHuman gate@approve(reviewers=..., timeout=..., on_timeout="escalate", preview=...)compiles to Temporal signal/wait_conditionQuality gate@quality_gate(metric=..., threshold=..., on_fail="retry")Sub-pipeline@pipeline_ref("namespace.name@version")the composability primitive — see §4

3.5 Type-driven DAG inference (large pipelines)

For large pipelines, function signatures are the source of truth for topology (TaskFlow-API
style) — the >> chain is sugar for the linear/small case, not mandatory. Executor can derive
the DAG by walking backward from the terminal stage through param types/names. Avoids the failure
mode where a 3-level-nested >> expression becomes unreadable and can silently disagree with the
function signatures (two sources of truth = bug factory).

3.6 Known syntax tensions to resolve early


Stable node identity across renames: need a node UUID independent of fn_name, carried in
metadata (not just inferred from the function name), so undo/patches/codegen don't break on
rename.
fan.index and similar injected globals need typing stubs for Pyright.
Referencing another stage's runtime stats (decimated.stats.poly_count) from within a stage
body breaks the "stages are pure functions" model — needs an explicit mechanism (e.g. pipeline
context object) rather than implicit cross-stage references.
Closures over pipeline params inside @loop/@branch conditions are Tier 3 (opaque) — can't
cleanly serialize to JSON.


4. Composability — @pipeline_ref

The core scaling mechanism. A stage can be an entire other pipeline:

python@pipeline
def create_level(level_spec: LevelSpec):

    @llm("bedrock")
    def plan(spec: LevelSpec) -> LevelPlan:
        return generate_level_plan(spec)

    @pipeline_ref("asset_pipeline.hero_character_full@2.1.0")
    def hero(plan: LevelPlan) -> AssetRecord:
        return plan.hero_spec

    @pipeline_ref("asset_pipeline.environment_pack@latest")
    def environment(plan: LevelPlan) -> AssetRecord:
        return plan.environment_spec

    @pipeline_ref("code_pipeline.behavior_tree@1.4.0")
    def behaviors(plan: LevelPlan) -> CodeArtifact:
        return plan.behavior_spec

    @verify("ue5_playtest")
    def verified(hero, environment, behaviors) -> PlaytestReport:
        return run_headless_playtest(level_spec)

    return plan >> [hero, environment, behaviors] >> verified

Versioning

npm/semver-style channels: @2.1.0 (pinned), @latest, @staging. Production levels pin to a
fixed version; new projects track @latest.

Composition hierarchy (turtles all the way down, flat at every level)

Level 0 — primitives        txt2img, hy3d, llm call, shell command
Level 1 — asset pipelines    hero_character_full, environment_pack, sfx_pack
Level 2 — feature pipelines  create_level, create_cutscene, create_ui
Level 3 — release pipelines  ship_build, qa_pass, platform_submit

Each level is 2–5 stages referencing the level below. No level needs internals of levels below it.

5. Common Node Library (initial seed list)

Game dev: txt2img, img2img, inpaint, hy3d, texture_refine, upscale, normal_map, audio_sfx,
audio_music, blender_export, ue5_import, unity_import, lod_generate, collision_generate,
animation_retarget.

Code dev: git_diff, code_review, test_generate, test_run, lint, build, deploy, doc_generate,
security_scan, refactor, pr_comment, dependency_audit.

Shared: llm, embed, vector_search, http, shell, file_read, file_write, notify, human_gate,
quality_gate, transform, cache, mock.

Compute connectors: local_gpu (5060ti / 3060x2 task queues), bedrock, litellm, runpod,
lambda_labs, vast_ai. These should be commodity/table-stakes, not differentiators — don't take
compute margin, just facilitate.

6. Execution Runtime — Build on Temporal

Decision: do NOT build a custom durable execution engine. Use Temporal + Postgres underneath,
fully hidden from users. The decorator SDK is a thin compiler emitting Temporal workflow/activity
definitions.

Mapping


@gpu("5060ti") → Temporal task queue "5060ti". VRAM-aware routing = correct use of task
queues + workers that self-register only for queues matching their compute profile.
@approve → workflow.wait_condition blocked on a Temporal signal; UI sends the signal.
@pipeline_ref → Temporal child workflow.
Retry/timeout config on decorators → Temporal RetryPolicy / StartToCloseTimeout.
Canvas "aliveness" (live node states, VRAM gauges, run durations) → Activity/Workflow
Interceptors emitting SSE events consumed by the React canvas. Zero coupling between UI and
activity implementations.
Run history / observability → Temporal Search Attributes (PipelineKit, ComputeTarget,
AssetType, VRAMPeak, TotalCostUSD, ApprovalRequired) queried via Postgres-backed visibility.
Large binary assets (meshes, images, audio) → custom Data Converter that stores payloads in
an asset store (S3/local NVMe) and passes references through Temporal — avoids Temporal payload
size limits.
Cost tracking → interceptor-based accumulation per activity, published to asset registry on
workflow completion.


What the "transpiler" actually is (3 small pieces, not a real compiler)


Metadata collector — decorators attach _pipeline_meta to function objects (trivial).
DAG builder — @pipeline introspects decorated inner functions via inspect +
typing.get_type_hints, infers edges from type matches (moderate).
Temporal emitter — DAG visitor (~300–500 lines) that emits Temporal workflow classes,
wraps stage functions as activities, and configures worker registration per task queue (the
only real work).


No ast module, no libcst, no source rewriting needed for the compile-to-Temporal direction.

Escape hatch for power users

python@activity.defn
@pipeline_stage(compute="5060ti", output_type=Image)
async def image(params: ImageParams) -> ImageRef:
    ...

Thin metadata-only decorator for users who want to write Temporal directly without leaving the
ecosystem — keeps the contributor onboarding cliff lower.

Onboarding tradeoff to solve

Temporal self-host is an onboarding tax for OSS/local users (pip install && run vs Docker
compose). Resolve via: OSS tier ships embedded Temporal via docker-compose, one-command start;
hosted tier runs Temporal Cloud behind the scenes (absorbed as COGS, not exposed).

7. Round-Trip: UI ↔ JSON ↔ Python

Source of truth = DAG JSON, not the Python AST (avoids fragile AST round-tripping through
comments/formatting). Python decorators compile to JSON at definition time; JSON is also what the
canvas reads/writes.

Conversions

Python → AST/introspection → DAG JSON   (compile direction — easy, see §6)
DAG JSON → codegen → Python              (sync direction — needs schema discipline)
UI → DAG JSON                            (canvas serialization)
DAG JSON → UI                            (canvas hydration)

Codegen quality requires schema discipline

JSON schema must separate decorator_args (go on @gpu(...)) from body_args (go inside the
function body call), plus input_type/output_type/fn_name, so JSON→Python codegen produces
idiomatic decorator syntax, not a serialized blob (Stage(type=..., params={...})).

Three tiers for method bodies

TierBody shapeRound-trip strategy1Pure call expression (return txt2img(...))Full structured round-trip via ast2Linear transform chain (SSA-like)Structured, ordered list of ops in JSON3Arbitrary logic (branches, loops in body)Store raw source string as opaque blob; UI shows code editor pane, not a form


Pyright role: type inference across bodies, detecting Tier 2→3 transitions, validating
return types after edits, catching broken downstream edges when a type changes.
LLM role: surgical source edits when a UI action must touch an opaque Tier 3 body (e.g.
compute-target change rewrites just the decorator; a new node inserted between two stages gets
a generated body stub with correctly wired types). Pyright validates the LLM's edit afterward.


8. UI/UX Design

8.1 Mental model shift: library browser + stitching surface, not a DAG editor

Because @pipeline_ref makes most authoring just wiring 2–5 reusable blocks, the canvas should be
mostly empty — the complexity lives inside referenced pipelines, not on the visible surface.

┌─────────────────────────────────────────────────────────────┐
│  create_level  v2.1  ●  > asset_pipeline > hero_character    │  ← breadcrumb drill-down nav
├─────────────────┬───────────────────────────────────────────┤
│  Library         │   Canvas                                  │
│  ┌ Game Assets   │   [plan] >> [hero_character]              │
│  │  hero_char    │                [env_pack    ]  >> [verify]│
│  │  env_pack     │                [behavior    ]             │
│  │  sfx_pack     │                                           │
│  └ Code          │                                           │
│  ┌ Verification  │                                           │
│  │  playtest     │                                           │
│  └──────────     │                                           │
│  [+ New kit]     │                                           │
├─────────────────┴───────────────────────────────────────────┤
│  ▶ Run  |  logs                              breadcrumb nav  │
└─────────────────────────────────────────────────────────────┘

8.2 Three user archetypes


Kit builder (engineers) — full DAG editor, node palette, inspector, decorator-level
config. Power-user surface.
Pipeline stitcher (tech artists, leads) — drags kit items (pipeline_ref nodes), wires
them, sets top-level params. Never sees individual nodes inside a kit.
Consumer (artists) — may see only a form (prompt, lod_levels, submit) for a fully
pre-stitched pipeline. No canvas at all.


8.3 Drill-down navigation (differentiator)

Double-click a pipeline_ref node → canvas zooms/expands into that pipeline's internals (parent
canvas scales down + blurs, child canvas zooms up). Breadcrumb grows
(release_build > create_level > hero_character_full). Back arrow reverses. No existing
orchestration tool (Airflow, Prefect, ComfyUI) does this well — they flatten everything into one
graph.

8.4 Kit versioning UI

hero_character_full
  @latest      ● live
  @2.1.0       ● stable  ← pinned
  @3.0.0-beta  ○ testing

Beta kits show a warning badge on the canvas node.

8.5 Canvas feel — "Lego, not a form"


Spring animation on node drop (slight overshoot/settle).
Edges draw themselves on connect (~150ms animated path trace), bezier curves.
Running stage: soft pulsing border glow (not a spinner). Completed: quiet checkmark fade-in.
Failed: single shake, border → coral.
Edge thickness can optionally encode data volume (mesh > prompt string).
Running pipeline: edges show slow animated dashed "march" in flow direction.
Auto-layout on drop, magnetic snap only when close, generous default spacing, minimap with
color-coded run state for large pipelines.
Library panel: instant search, hover tooltip preview (mini-diagram, I/O types, last run time,
version), ghost-trail drag, recently-used float to top.
Live VRAM bars tick in realtime in header. Running nodes show elapsed time (hy3d · 1m 23s).
Completed nodes show faint last-run duration.
Log bar streams character-by-character, monospace, terminal feel.
Keyboard: Space pan, Cmd+R run, Escape deselect, Cmd+D duplicate.
Empty canvas: faint "drag a kit to start" prompt.


9. Editing & Undo

9.1 Three-tier edit/undo strategy (mirrors §7 body tiers)

TierEdit typeUndo mechanism1Structured (decorator params, compute target)Pure AST/JSON patch, instant, deterministic2Structural (add/remove node, rewire edge)AST patch + topology patch, deterministic3Body edits (arbitrary Python)Full before/after source snapshot for that function only

9.2 Patch-based undo stack

pythonundo_stack = [
    ASTpatch(node="mesh", field="decorator.args[0]", before="3060x2", after="5060ti"),
    ASTpatch(node="image", field="decorator.kwargs.steps", before=30, after=40),
    ASTpatch(node="edge", op="add", from_="image", to="mesh"),
]

Each patch is small, typed, invertible, and human-readable — doubles as a changelog.

9.3 Git as persistent history

Each save commits .pipeline.json + generated .py to a local git repo. Undo ≈ git revert,
time-travel ≈ git checkout, experiments ≈ branches. Must debounce/squash commits — don't
commit on every slider tick (e.g. session-level or explicit save points), or history becomes
noise.

9.4 Known gaps to design for before building


Stable node IDs: AST/JSON locations must use a UUID independent of fn_name so renames
don't orphan undo history. Generated Python needs to carry this ID (comment pragma or decorator
kwarg — accept it's slightly ugly).
Two undo stacks: pipeline-level stack (Tier 1/2 + Tier 3 snapshot-as-one-entry) vs.
character-level undo inside the Tier 3 code editor pane (Monaco/CodeMirror native undo). These
are different scopes — don't force into one stack.
Canonical source of truth: .py and .json will drift if both are hand-editable. Pick one
as canonical/derived early (recommendation: JSON canonical, .py generated + optionally
editable with reconciliation via Pyright + LLM per §7).
Collaborative editing: "different nodes never conflict" is naive — deletion of a node being
edited by another user, or rewiring into a removed node, need real conflict handling (locking
model is simplest to ship first; CRDT/event-sourcing is the v2 answer).
External edits: user edits generated .py in VS Code outside the UI — need diff-on-reload
to synthesize patches, or treat as an undo-stack barrier.
Run-level undo / side-effect rollback: a completed run wrote assets to a registry and
imported into UE5 — "undo" here means compensation actions, not AST revert. At minimum: dry-run
mode + atomic commit of staged outputs on success.
V2 direction (don't build first): event-sourcing (NodeAdded, ParamChanged, EdgeRewired,
BodyReplaced as the log; JSON and Python both become projections) resolves most of the above
uniformly and also gives provenance ("run at commit X produced these N assets"). Ship simple
AST-patch undo for OSS core first; revisit once real usage shows where conflicts actually occur.


10. Business Model

10.1 Core principle: creator-tool margins, not infra margins

Compute/infra resale (Temporal Cloud, RunPod, etc.) is flow-through with compressing margins and
no structural advantage vs AWS/Google/Modal. The defensible, high-margin layer is the authoring
tool + kit library (Figma/Unity/GitHub comp set: near-zero marginal cost per additional user).

10.2 Pricing tiers (sketch)

Free       — OSS runtime self-hosted, N pipelines, community kit library, local compute only
Pro        — private kit registry, run history/observability, canvas collaboration,
             cloud compute connectors (facilitated, no margin taken), priority support
Studio     — SSO, audit logs, compliance, private kit marketplace, approval workflows,
             asset lineage, SLA
Enterprise — on-prem, custom integrations (UE5 plugin, internal registries),
             dedicated support, volume kit licensing

10.3 Kit marketplace = compounding asset

Third-party kits (hero_character_full, behavior_tree, etc.) are the App-Store layer — platform
cut on paid kits, zero compute cost, scales with ecosystem not headcount. Consider: kits live in
git repos / npm-style registries (e.g. GitHub) rather than a custom registry — leverages existing
discovery (GitHub topics/search), zero infra to build, community self-organizes. Add value at
authoring/execution layer, not distribution.

10.4 Open-source strategy (HashiCorp model)

OSS core = runtime + SDK + CLI + local execution. Monetize: hosted registry, private registries,
collaboration, observability, run history storage. "Terraform free / Terraform Cloud paid."

11. Gaps Identified (must address before/during build, not deferred indefinitely)


Observability: deep run inspection — which stage failed, with what input, intermediate
outputs — non-negotiable for enterprise trust.
Cost tracking: per-run cost attribution (Bedrock $ + local GPU-hours) for budgeting/
chargeback — relevant given enterprise background.
Testing primitives: @mock, @fixture, @snapshot_test — CI for pipelines, run against
canned inputs without real compute.
Reliability/non-happy-path: partial failures, stage timeouts, compensation actions, dead
letter handling for failed asset outputs.
Two ICPs problem: game asset pipelines and code dev pipelines differ in node libraries,
compute profiles, buyers. Don't split go-to-market across both at launch.
VRAM-scheduling moat has a shelf life (~2–3 years as VRAM grows) — don't over-invest in it
as the differentiator; treat it as necessary infrastructure, not the pitch. The pitch is
syntax + composability + kit ecosystem.
UE5 plugin maintenance burden: highest-value integration, also highest ongoing cost (Epic
API churn, engine version fragmentation) — plan for dedicated maintenance, not one-time build.
Timing window: 18–24 months before Epic/Unity likely ship first-party generative asset
tooling — kit ecosystem network effect needs to be established before then.


12. Suggested Build Order


SDK core, no canvas: decorator metadata model (§3.1–3.2), DAG builder, Temporal emitter
(§6). CLI + local single-machine execution (5060Ti + 3060x2 task queues). Prove
@pipeline_ref composition (§4) and VRAM-aware task-queue routing in real use on the existing
HY3D pipeline.
JSON schema + codegen (§7), Tier 1/2 round-trip only — defer Tier 3 opacity handling until
the canvas exists and forces the question.
Read-only run monitor (web): SSE from interceptors → live node/run status. Validates the
event model before investing in a full editable canvas.
Canvas v1: library/kit panel + stitching surface (§8.1–8.4), drill-down nav. Editing limited
to Tier 1/2 (compute target, params, wiring) — no body editing yet.
Undo/history v1: AST-patch stack + debounced git commits (§9.2–9.3). Single-user only;
defer collaboration.
Body editing (Tier 3) + Pyright/LLM round-trip (§7), once real pipelines have shown how
often Tier 3 actually occurs.
Kit registry (start with git-repo-based discovery, §10.3) + versioning UI (§8.4).
Defer: hosted/cloud tier, collaborative editing, UE5 native plugin, marketplace monetization —
sequence based on which ICP (game vs code dev) gets early traction.