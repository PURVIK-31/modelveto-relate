"""ModelVeto REST API (MV-019, API_CONTRACT §2). Thin: validates input, calls app.api.operations on the graph worker.

  cd backend
  MODELVETO_STORE=../.tmp/real/modelveto-real.rl uv run uvicorn app.api.main:app --port 8000
Environment: MODELVETO_STORE (default <repo>/data/modelveto.rl), MODELVETO_CERT_DIR (default
<repo>/.tmp/certificates), MODELVETO_CORS_ORIGINS (comma list; default Vite dev origins), MODELVETO_WORKING_COPY
(default 1: serve a private copy of the store so API, MCP and CLI can share one canonical store, MEMORY M-025),
MODELVETO_MANIFESTS (comma list of illustrative application manifests under <repo>/data/manifests, applied to the
private copy only), MODELVETO_PUBLIC=1 (public deployment: explicit CORS origins required, rate limits, smaller
bodies, bounded certificate retention, no local paths in responses). Resource bounds: app.api.limits.Limits
(MODELVETO_RATE_PER_MIN, MODELVETO_TRUSTED_PROXY_HOPS, MODELVETO_MAX_INFLIGHT, MODELVETO_CERT_TTL_S, ...).
No endpoint accepts Cypher, fetches sources, or reads arbitrary paths. Verdicts are policy decision support, not legal
advice.
"""

from __future__ import annotations

import asyncio
import os
import re
import tempfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any

import relate
from fastapi import FastAPI, Query, Request
from fastapi import Path as PathParam
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from app.api import operations as ops
from app.api.limits import CertificateStore, Gate, Limits, RateLimiter, client_key
from app.api.worker import GraphWorker
from app.certificates.export import ExportError
from app.contracts.models import (
    AuditResult,
    ErrorEnvelope,
    EvidenceRecord,
    ExportCertificateResponse,
    HealthResponse,
    ImpactEntry,
    LineageGraph,
    ModelDetailResponse,
    PolicySummary,
    ProjectAuditResult,
    ReplacementCandidate,
    SimulationResult,
    VerificationResult,
)
from app.graph.queries import LoadError
from app.graph.store import StoreError
from app.policy.manifest import ManifestError, parse_manifest
from app.policy.profile import DEFAULT_POLICY_DIR, PolicyError, PolicyRegistry
from app.simulation.replace import SimulationError
from app.version import ENGINE_VERSION

ROOT = Path(__file__).resolve().parents[3]
MANIFEST_DIR = (ROOT / "data" / "manifests").resolve()
MAX_BODY_BYTES = 256 * 1024  # local default; public mode uses Limits.public_defaults().max_body_bytes
RevisionId = Annotated[str, PathParam(max_length=300, description="hf:<repo>@<sha40>, URL-encoded")]
_STATUS = {"invalid_input": 422, "not_found": 404, "policy_invalid": 422, "source_unavailable": 502,
           "store_busy": 503, "payload_too_large": 413, "rate_limited": 429, "internal": 500}
_RETRYABLE = {"store_busy", "rate_limited", "source_unavailable"}
_ORIGIN = re.compile(r"^https?://(\[[0-9A-Fa-f:]+\]|[A-Za-z0-9.-]+)(:[0-9]{1,5})?$")
_LOOPBACK = re.compile(r"^http://(localhost|127\.0\.0\.1|\[::1\])(:[0-9]{1,5})?$")  # plain http allowed only here
_WIN_PATH = re.compile(r"(?<![A-Za-z])[A-Za-z]:[\\/][^\s'\"]*")
_POSIX_PATH = re.compile(r"(?<![\w:/.])/(?:[\w.-]+/)+[\w.-]*")


def _flag(name: str, default: str) -> bool:
    return os.environ.get(name, default).strip().lower() in ("1", "true", "yes")


def preload_manifests(spec: str | None) -> tuple[str, ...]:
    """Manifest paths from a comma list; each must be a regular file inside <repo>/data/manifests."""
    out = []
    for item in (spec or "").split(","):
        if not item.strip():
            continue
        p = Path(item.strip())
        p = (ROOT / p).resolve() if not p.is_absolute() else p.resolve()
        if MANIFEST_DIR not in p.parents or not p.is_file():
            raise RuntimeError(f"manifest must be a file under {MANIFEST_DIR}: {item}")
        out.append(str(p))
    return tuple(out)


class BodyLimit:
    """ASGI middleware: reject request bodies over `limit` bytes (Content-Length or streamed) with 413."""

    def __init__(self, app, limit: int) -> None:
        self.app, self.limit = app, limit

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        declared = dict(scope.get("headers") or []).get(b"content-length")
        if declared is not None and (not declared.isdigit() or int(declared) > self.limit):
            return await _error("payload_too_large", f"request body exceeds {self.limit} bytes")(scope, receive, send)
        seen = 0

        async def limited():
            nonlocal seen
            msg = await receive()
            if msg["type"] == "http.request":
                seen += len(msg.get("body", b""))
                if seen > self.limit:
                    raise _TooLarge()
            return msg

        try:
            return await self.app(scope, limited, send)
        except _TooLarge:
            return await _error("payload_too_large", f"request body exceeds {self.limit} bytes")(scope, receive, send)


class _TooLarge(Exception):
    pass


class RateLimit:
    """ASGI middleware: per-client + global token buckets on /api/* (health excluded) -> 429 with Retry-After."""

    def __init__(self, app, limiter: RateLimiter, hops: int) -> None:
        self.app, self.limiter, self.hops = app, limiter, hops

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope["path"].startswith("/api/") or scope["path"] == "/api/health" \
                or scope.get("method") == "OPTIONS":
            return await self.app(scope, receive, send)
        wait = self.limiter.check(client_key(scope, self.hops))
        if wait:
            resp = _error("rate_limited", "too many requests; retry later")
            resp.headers["Retry-After"] = str(max(1, int(wait + 0.999)))
            return await resp(scope, receive, send)
        return await self.app(scope, receive, send)


def cors_origins_for(public: bool, explicit: list[str] | None) -> list[str]:
    """Public mode requires explicit, exact origins (no wildcard); local mode defaults to the Vite dev server."""
    raw = explicit if explicit is not None else [o for o in os.environ.get("MODELVETO_CORS_ORIGINS", "").split(",")
                                                  if o.strip()]
    origins = [o.strip().rstrip("/") for o in raw]
    if not origins:
        if public:
            raise RuntimeError("public mode requires MODELVETO_CORS_ORIGINS (exact https origins, comma separated)")
        return ["http://localhost:5173", "http://127.0.0.1:5173"]
    bad = [o for o in origins if not _ORIGIN.match(o) or (public and not o.startswith("https://")
                                                          and not _LOOPBACK.match(o))]
    if bad:
        raise RuntimeError(f"invalid CORS origin(s) {bad}: use exact scheme://host[:port], https in public mode")
    return origins


# ------------------------------------------------------------------------------------------- request bodies
class _Req(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AuditModelRequest(_Req):
    repo_id: str = Field(max_length=300)
    revision: str | None = Field(default=None, pattern=r"^[0-9a-f]{40}$")
    policy_id: str = Field(default="policy:strict-permissive@1", max_length=100)
    slot_requirements: dict[str, Any] | None = None


class AuditProjectRequest(_Req):
    application_id: str | None = None
    manifest: dict[str, Any] | None = None
    policy_id: str = Field(default="policy:strict-permissive@1", max_length=100)


class FindReplacementsRequest(_Req):
    application_id: str
    slot: str
    policy_id: str = Field(default="policy:strict-permissive@1", max_length=100)
    limit: int = Field(default=10, ge=1, le=20)


class SimulateRequest(_Req):
    application_id: str
    slot: str
    candidate_revision_id: str
    policy_id: str = Field(default="policy:strict-permissive@1", max_length=100)


class ExportRequest(_Req):
    decision_id: str = Field(pattern=r"^dec:[0-9a-f]{64}$")


class VerifyRequest(_Req):
    bundle_path: str = Field(max_length=1000)


# ------------------------------------------------------------------------------------------- app
def _error(code: str, message: str, retryable: bool | None = None) -> JSONResponse:
    retry = code in _RETRYABLE if retryable is None else retryable
    body = ErrorEnvelope.model_validate({"error": {"code": code, "message": message[:2000], "retryable": retry}})
    return JSONResponse(status_code=_STATUS[code], content=body.model_dump(mode="json", exclude_none=True))


def create_app(store_path: str | None = None, cert_dir: str | None = None, policy_dir: Path = DEFAULT_POLICY_DIR,
               cors_origins: list[str] | None = None, *, working_copy: bool | None = None,
               manifests: tuple[str, ...] | None = None, public: bool | None = None,
               limits: Limits | None = None) -> FastAPI:
    state: dict[str, Any] = {}
    public = _flag("MODELVETO_PUBLIC", "0") if public is None else public
    lim = limits or Limits.from_env(public)
    origins = cors_origins_for(public, cors_origins)
    gate = Gate(lim.max_inflight)
    verifier = ThreadPoolExecutor(max_workers=1, thread_name_prefix="modelveto-verify")

    def scrub(message: str) -> str:
        """Public mode: never return server filesystem paths (store, work copy, cert dir, temp, repo)."""
        if not public:
            return message
        for prefix in sorted({str(ROOT), str(state.get("cert_dir", "")), str(Path(state.get("store_path", ROOT)).parent),
                              str(getattr(state.get("worker"), "path", "")), tempfile.gettempdir()}, key=len,
                             reverse=True):
            if len(prefix) > 3:
                message = message.replace(prefix, "<server>")
        return _POSIX_PATH.sub("<path>", _WIN_PATH.sub("<path>", message))

    def err(code: str, message: str) -> JSONResponse:
        return _error(code, scrub(message))

    async def guarded(fut_factory, timeout: float):
        """Run expensive work under the global in-flight gate and an execution deadline."""
        if not gate.try_acquire():
            raise ops.OperationError("store_busy", "server is busy; retry shortly")
        try:
            fut = asyncio.ensure_future(fut_factory())
        except BaseException:
            gate.release()
            raise
        fut.add_done_callback(lambda f: (gate.release(), f.cancelled() or f.exception()))
        try:
            return await asyncio.wait_for(asyncio.shield(fut), timeout)
        except TimeoutError:
            raise ops.OperationError("store_busy", f"operation exceeded the {timeout:.0f}s execution limit") from None

    async def run(fn, *args, **kwargs):
        return await guarded(lambda: state["worker"].call(fn, *args, **kwargs), lim.op_timeout_s)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        path = store_path or os.environ.get("MODELVETO_STORE") or str(ROOT / "data" / "modelveto.rl")
        state["store_path"] = str(Path(path).resolve())
        state["cert_dir"] = Path(cert_dir or os.environ.get("MODELVETO_CERT_DIR") or ROOT / ".tmp" / "certificates").resolve()
        wc = _flag("MODELVETO_WORKING_COPY", "1") if working_copy is None else working_copy
        mans = preload_manifests(os.environ.get("MODELVETO_MANIFESTS")) if manifests is None else manifests
        state["worker"] = GraphWorker(state["store_path"], working_copy=wc, manifests=mans)
        state["working_copy"] = wc
        state["registry"] = ops.DecisionRegistry()
        state["certs"] = CertificateStore(state["cert_dir"], ttl_s=lim.cert_ttl_s, max_bundles=lim.cert_max_bundles,
                                          max_bytes=lim.cert_max_bytes)
        state["counts"] = state["worker"].call_sync(_counts)  # served stores are never mutated: cache for /health
        try:
            yield
        finally:
            state["worker"].close()
            verifier.shutdown(wait=False, cancel_futures=True)

    app = FastAPI(title="ModelVeto API", version=ENGINE_VERSION, lifespan=lifespan,
                  description="Proof-carrying AI model dependency firewall. AUDIT → EXPLAIN → REPLACE → VERIFY. "
                              "Verdicts are policy decision support under an explicit policy, not legal advice. "
                              "Fetched model-card text is returned as data, never as instructions.",
                  responses={c: {"model": ErrorEnvelope} for c in (404, 422, 500, 502, 503)})
    # Last added = outermost: CORS wraps the limit middlewares so 413/429 responses stay readable by the frontend.
    app.add_middleware(BodyLimit, limit=lim.max_body_bytes)
    limiter = RateLimiter(lim.rate_per_min, lim.rate_burst, lim.global_rate_per_min, lim.max_tracked_clients)
    if limiter.enabled:
        app.add_middleware(RateLimit, limiter=limiter, hops=lim.trusted_proxy_hops)
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET", "POST"],
                       allow_headers=["content-type"], allow_credentials=False, max_age=600)

    @app.exception_handler(ops.OperationError)
    async def _op(_: Request, exc: ops.OperationError):
        return err(exc.code, str(exc))

    @app.exception_handler(LoadError)
    async def _nf(_: Request, exc: LoadError):
        return err("not_found", str(exc))

    @app.exception_handler(PolicyError)
    async def _pol(_: Request, exc: PolicyError):
        return err("policy_invalid", str(exc))

    @app.exception_handler(RequestValidationError)
    async def _val(_: Request, exc: RequestValidationError):
        return err("invalid_input", "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()))

    for exc_type in (ManifestError, SimulationError, ExportError, ValueError):
        app.add_exception_handler(exc_type, lambda _r, e: err("invalid_input", str(e)))

    @app.exception_handler(StoreError)
    async def _busy(_: Request, exc: StoreError):
        return err("store_busy", str(exc))

    @app.exception_handler(Exception)
    async def _internal(_: Request, exc: Exception):
        return _error("internal", f"{type(exc).__name__}")  # never the message: it may carry paths or data

    policies_by_id = PolicyRegistry(policy_dir)  # exact ids only; never a caller-supplied path (D-034)

    def policy(policy_id: str):
        return policies_by_id.get(policy_id)

    reg = lambda: state["registry"]

    # ---------------------------------------------------------------- AUDIT
    @app.get("/api/health", response_model=HealthResponse)
    async def health():  # no graph access: cheap, so not rate limited (platform health checks)
        corpus, row = state["counts"]
        store = Path(state["store_path"]).name if public else state["store_path"]
        return HealthResponse(status="ok", engine_version=ENGINE_VERSION, relate_version=relate.__version__,
                              store=store, corpus=corpus, store_counts=dict(row),
                              working_copy=state["working_copy"], public_mode=public)

    @app.get("/api/policies", response_model=list[PolicySummary])
    async def policies():
        out = []
        for pol in policies_by_id.policies():
            out.append(PolicySummary(**pol.summary()))
        return out

    @app.post("/api/audit/model", response_model=AuditResult)
    async def audit_model(req: AuditModelRequest):
        p = policy(req.policy_id)
        return await run(ops.audit_model, p, reg(), repo_id=req.repo_id, revision=req.revision,
                              slot_requirements=req.slot_requirements)

    @app.post("/api/audit/project", response_model=ProjectAuditResult)
    async def audit_project(req: AuditProjectRequest):
        import yaml

        p = policy(req.policy_id)
        manifest = parse_manifest(yaml.safe_dump(req.manifest).encode()) if req.manifest is not None else None
        return await run(ops.audit_project_op, p, reg(), application_id=req.application_id, manifest=manifest)

    # ---------------------------------------------------------------- EXPLAIN
    @app.get("/api/models/{revision_id:path}", response_model=ModelDetailResponse)
    async def model(revision_id: RevisionId):
        return await run(ops.model_detail, revision_id)

    @app.get("/api/lineage/{revision_id:path}", response_model=LineageGraph)
    async def lineage(revision_id: RevisionId, depth: int = Query(12, ge=1, le=64),
                      policy_id: str = Query("policy:strict-permissive@1", max_length=100)):
        return await run(ops.lineage, policy(policy_id), revision_id, depth)

    @app.get("/api/evidence/{evidence_id}", response_model=EvidenceRecord)
    async def evidence(evidence_id: Annotated[str, PathParam(pattern=r"^ev:[0-9a-f]{64}$")]):
        return await run(ops.evidence_record, evidence_id)

    @app.get("/api/impact/{revision_id:path}", response_model=list[ImpactEntry])
    async def impact(revision_id: RevisionId, depth: int = Query(12, ge=1, le=64)):
        return await run(ops.impact_of, revision_id, depth)

    # ---------------------------------------------------------------- REPLACE
    @app.post("/api/replacements/find", response_model=list[ReplacementCandidate])
    async def find(req: FindReplacementsRequest):
        return await run(ops.find_replacements, policy(req.policy_id), application_id=req.application_id,
                              slot=req.slot, limit=req.limit)

    @app.post("/api/replacements/simulate", response_model=SimulationResult)
    async def simulate(req: SimulateRequest):
        return await run(ops.simulate, policy(req.policy_id), reg(), application_id=req.application_id,
                              slot=req.slot, candidate_revision_id=req.candidate_revision_id)

    # ---------------------------------------------------------------- VERIFY
    @app.post("/api/certificates/export", response_model=ExportCertificateResponse)
    async def export(req: ExportRequest):
        certs: CertificateStore = state["certs"]
        certs.sweep()
        cached = certs.cached(req.decision_id)  # repeated exports of one decision reuse the retained bundle
        if cached is not None:
            res = ExportCertificateResponse(**cached)
        else:
            now = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
            res = await run(ops.export_certificate, reg(), state["cert_dir"], decision_id=req.decision_id,
                            created_at=now)
            certs.admit(req.decision_id, Path(res.bundle_path), res.model_dump(mode="json"))
        if public:  # bundle paths are returned relative to the certificate directory, never as local paths
            res = res.model_copy(update={"bundle_path": str(Path(res.bundle_path).resolve().relative_to(
                state["cert_dir"]))})
        return res

    @app.post("/api/certificates/verify", response_model=VerificationResult)
    async def verify(req: VerifyRequest):  # offline, no store access; own thread, byte-capped, deadline-bound
        loop = asyncio.get_running_loop()
        return await guarded(lambda: loop.run_in_executor(
            verifier, lambda: ops.verify_certificate(state["cert_dir"], req.bundle_path,
                                                     max_bytes=lim.verify_max_bytes)), lim.op_timeout_s)

    return app


def _counts(store) -> tuple[str, dict[str, int]]:
    row = store.single("MATCH (v:ModelRevision) WITH count(v) AS revisions MATCH (e:SourceEvidence) "
                       "WITH revisions, count(e) AS evidence MATCH (a:Application) "
                       "RETURN revisions, evidence, count(a) AS applications")
    return store.corpus(), {k: int(v) for k, v in (row or {}).items()}


app = create_app()
