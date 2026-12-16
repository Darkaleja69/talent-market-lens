"""Batch extraction runner with an injectable model interface.

The runner is pure Python: it receives offer rows, deduplicates descriptions by
their normalized hash, reuses cached ``ok`` extractions for the current
``version_id``, calls the model only for pending descriptions and returns the
extraction records, offer maps and run metrics. The model is a callable
``client(messages, *, schema, max_tokens, timeout_s)`` returning either an
OpenAI-compatible serving payload or the extraction object/JSON string; the
production clients are :class:`SparkAiQueryModel` (used by the Databricks job,
no driver HTTP) and :class:`ServingEndpointModel` (REST fallback used by local
smoke tests).
"""
from __future__ import annotations

import hashlib
import json
import threading
import time
import unicodedata
import urllib.error
import urllib.request
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from ai_extraction import bakeoff, contract, cost, prompt as prompt_module, validate

DEFAULT_BATCH_SIZE = 50
DEFAULT_CONCURRENCY = 8
DEFAULT_TIMEOUT_S = 120.0
DEFAULT_MAX_RETRIES = 2
DEFAULT_RETRY_BASE_S = 1.0
DEFAULT_RETRY_CAP_S = 8.0
# Measured with the frozen v5/70b test pass (5185 input / 709 output average);
# v6 adds a few prompt characters, so the estimate stays conservative.
ESTIMATED_INPUT_TOKENS = 5185
ESTIMATED_OUTPUT_TOKENS = 709
VALID_STATUSES = ("ok", "abstained")
MAX_ERROR_CHARS = 240


class ModelCallError(RuntimeError):
    """Row-level model error with an optional HTTP status."""

    def __init__(self, message, status=None, retryable=None):
        super().__init__(message)
        self.message = str(message)
        self.status = status
        if retryable is None:
            retryable = status in (None, 0, 408, 429, 500, 502, 503, 504)
        self.retryable = bool(retryable)


def _http_message(exc):
    message = ""
    try:
        message = exc.read().decode("utf-8", "replace")
    except Exception:  # noqa: BLE001 - error body is best effort
        message = ""
    try:
        payload = json.loads(message)
        message = (
            payload.get("message")
            or payload.get("error_code")
            or payload.get("error")
            or message
        )
    except (ValueError, AttributeError):
        pass
    return bakeoff.sanitize_text(message, limit=MAX_ERROR_CHARS)


class ServingEndpointModel:
    """Databricks serving-endpoint client (OpenAI-compatible REST API)."""

    def __init__(self, host, token, endpoint=None, timeout_s=DEFAULT_TIMEOUT_S):
        if not host:
            raise ValueError("host is required")
        if not token:
            raise ValueError("token is required")
        self.host = str(host).rstrip("/")
        self.token = str(token)
        self.endpoint = endpoint or contract.ENDPOINT
        self.timeout_s = float(timeout_s)

    def __call__(self, messages, *, schema, max_tokens, timeout_s=None):
        body = bakeoff.request_body(
            messages,
            schema,
            include_response_format=True,
            include_reasoning_effort=False,
            max_tokens=max_tokens,
        )
        request = urllib.request.Request(
            f"{self.host}/serving-endpoints/{self.endpoint}/invocations",
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.token}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(
                request, timeout=timeout_s or self.timeout_s
            ) as response:
                raw = response.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as exc:
            raise ModelCallError(
                f"HTTP {exc.code}: {_http_message(exc)}", status=exc.code
            ) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ModelCallError(
                f"connection error: {type(exc).__name__}", status=0
            ) from exc
        try:
            return json.loads(raw)
        except ValueError as exc:
            raise ModelCallError("response is not JSON", status=0) from exc


class SparkAiQueryModel:
    """Model client backed by Spark's ``ai_query`` (no driver HTTP egress).

    Useful inside Databricks job clusters where the serving endpoint is invoked
    through the runtime instead of opening an HTTPS connection from Python.
    The callable contract matches :class:`ServingEndpointModel`; the extracted
    response is always returned as JSON text and ``usage`` is estimated by the
    runner from prompt/response length when the endpoint does not expose it.
    ``timeout_s`` is accepted for interface parity with
    :class:`ServingEndpointModel`; ``ai_query`` inside Spark has no per-call
    Python timeout, so the task timeout bounds a stuck call.
    """

    def __init__(self, spark, endpoint=None):
        if spark is None:
            raise ValueError("spark is required")
        self.spark = spark
        self.endpoint = endpoint or contract.ENDPOINT

    @staticmethod
    def _sql_literal(value):
        text = str(value)
        return text.replace("\\", "\\\\").replace("'", "''")

    def __call__(self, messages, *, schema, max_tokens, timeout_s=None):
        prompt = "\n\n".join(str(message.get("content") or "") for message in messages)
        request_schema = dict(schema or {})
        # Contract metadata is not a JSON Schema keyword; keep the runtime
        # request strictly standard JSON Schema.
        request_schema.pop("schema_version", None)
        response_format = json.dumps(
            {
                "type": "json_schema",
                "json_schema": {
                    "name": "extraction_contract_v1",
                    "schema": request_schema,
                    "strict": True,
                },
            },
            ensure_ascii=False,
        )
        literal_format = self._sql_literal(response_format)
        endpoint = self._sql_literal(self.endpoint)
        expression = (
            f"ai_query('{endpoint}', __prompt, "
            f"responseFormat => '{literal_format}', "
            "failOnError => false, "
            f"modelParameters => named_struct('max_tokens', {int(max_tokens)}, "
            "'temperature', 0.0)) AS __result"
        )
        frame = self.spark.createDataFrame([(prompt,)], ["__prompt"])
        rows = frame.selectExpr(expression).collect()
        if not rows:
            raise ModelCallError("ai_query returned no rows", status=0)
        result = rows[0][0]
        if hasattr(result, "asDict"):
            result = result.asDict()
        if isinstance(result, dict):
            payload = result
            error = next(
                (
                    value
                    for key, value in payload.items()
                    if "error" in str(key).lower() and value
                ),
                None,
            )
            if error:
                raise ModelCallError(str(error), status=0, retryable=True)
            for key in ("response", "result", "value", "output"):
                if key in payload and payload[key] is not None:
                    result = payload[key]
                    break
            else:
                non_null = [
                    value
                    for key, value in payload.items()
                    if "error" not in str(key).lower() and value is not None
                ]
                result = non_null[0] if len(non_null) == 1 else None
            if result is None:
                raise ModelCallError(
                    "ai_query returned an empty response (keys="
                    + ",".join(sorted(str(key) for key in payload))
                    + ")",
                    status=0,
                )
        if result is None:
            raise ModelCallError("ai_query returned an empty response", status=0)
        if isinstance(result, str):
            return result
        return json.dumps(result, ensure_ascii=False)


def sha256_bytes(data):
    return hashlib.sha256(bytes(data)).hexdigest()


def file_sha256(path):
    return sha256_bytes(Path(path).read_bytes())


def compute_version_id(prompt_version, schema_version, model, prompt_hash, schema_hash):
    """Deterministic id from the contract tuple and artifact hashes."""
    payload = "|".join(
        [
            str(prompt_version),
            str(schema_version),
            str(model),
            str(prompt_hash),
            str(schema_hash),
        ]
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def version_record(
    prompt_version,
    schema_version,
    model,
    prompt_hash,
    schema_hash,
    created_at=None,
):
    version_id = compute_version_id(
        prompt_version, schema_version, model, prompt_hash, schema_hash
    )
    return {
        "version_id": version_id,
        "prompt_version": str(prompt_version),
        "schema_version": str(schema_version),
        "model": str(model),
        "prompt_hash": str(prompt_hash),
        "schema_hash": str(schema_hash),
        "created_at": created_at or datetime.now(timezone.utc),
    }


def build_contract_version(
    prompt_path=None,
    schema_path=None,
    prompt_version=None,
    schema_version=None,
    model=None,
    prompt_bytes=None,
    schema_bytes=None,
    created_at=None,
):
    """Hash prompt and schema bytes once and build the run's version record."""
    prompt_bytes = (
        bytes(prompt_bytes)
        if prompt_bytes is not None
        else Path(prompt_path or contract.PROMPT_PATH).read_bytes()
    )
    schema_bytes = (
        bytes(schema_bytes)
        if schema_bytes is not None
        else Path(schema_path or contract.SCHEMA_PATH).read_bytes()
    )
    return version_record(
        prompt_version or contract.PROMPT_VERSION,
        schema_version or contract.SCHEMA_VERSION,
        model or contract.ENDPOINT,
        sha256_bytes(prompt_bytes),
        sha256_bytes(schema_bytes),
        created_at=created_at,
    )


def ensure_version_row(spark, version, catalog=None, schema="ops"):
    """Ensure the version row exists with MERGE (delegates to storage)."""
    from ai_extraction import storage

    return storage.ensure_version(spark, version, catalog=catalog, schema=schema)


def normalize_description(text):
    """Normalize a description before hashing it for the content cache."""
    if text is None:
        return ""
    value = unicodedata.normalize("NFKC", str(text))
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    return " ".join(value.split())


def description_hash(text):
    return hashlib.sha256(normalize_description(text).encode("utf-8")).hexdigest()


def cache_key(description_hash_value, version_id):
    return (str(description_hash_value), str(version_id))


def cache_from_descriptions(descriptions, version_id):
    """Build the ``cached`` mapping accepted by :func:`run_extraction`."""
    cached = {}
    for record in descriptions or []:
        if record.get("status") == "ok":
            cached[cache_key(record["description_hash"], version_id)] = record
    return cached


def _error_text(value):
    return bakeoff.sanitize_text(str(value), limit=MAX_ERROR_CHARS)


def _prompt_text(messages):
    return "\n\n".join(str(message.get("content") or "") for message in messages)


def _extract_response(response):
    """Extract content, usage and finish_reason without parsing the content."""
    if isinstance(response, str):
        return response, {}, None
    if isinstance(response, dict) and "choices" in response:
        parsed = bakeoff.parse_response(response)
        return parsed["content"], parsed["usage"], parsed.get("finish_reason")
    if isinstance(response, dict):
        return response, {}, None
    raise ValueError("invalid model response type")


def _validation_error(result):
    errors = result.get("errors") or []
    if not errors:
        return "invalid_extraction"
    first = errors[0]
    if isinstance(first, dict):
        return f"invalid_extraction: {first.get('path')}: {first.get('error')}"
    return f"invalid_extraction: {first}"


class RunBudget:
    """Thread-safe reservation budget for one run (audit + hard stop).

    Every call attempt reserves the conservative estimate of one call before
    it starts; when the call finishes, the actual cost is settled exactly once
    and the reservation released. Retries therefore count against the cap too,
    and a description that cannot reserve never calls the model and stays
    queued. A zero limit blocks any reservation whose cost estimate is
    positive; a zero-cost attempt may still be reserved.
    """

    def __init__(self, limit_eur, call_estimate_eur):
        self.limit_eur = None if limit_eur is None else float(limit_eur)
        self.call_estimate_eur = max(0.0, float(call_estimate_eur))
        self.spent_eur = 0.0
        self.reserved_eur = 0.0
        self._lock = threading.Lock()

    def reserve(self):
        with self._lock:
            if self.limit_eur is not None:
                projected = self.spent_eur + self.reserved_eur + self.call_estimate_eur
                if projected > self.limit_eur + 1e-9:
                    return False
            self.reserved_eur += self.call_estimate_eur
            return True

    def settle(self, actual_cost_eur):
        with self._lock:
            self.reserved_eur = max(0.0, self.reserved_eur - self.call_estimate_eur)
            self.spent_eur += max(0.0, float(actual_cost_eur))
            return self.spent_eur

    def snapshot(self):
        with self._lock:
            return {
                "spent_eur": self.spent_eur,
                "reserved_eur": self.reserved_eur,
            }


def _queued_record(description_hash_value, version_id, extracted_at=None):
    return {
        "description_hash": description_hash_value,
        "version_id": version_id,
        "status": "queued",
        "validation_status": None,
        "extraction_json": None,
        "normalized_json": None,
        "error": None,
        "attempts": 0,
        "input_tokens": 0,
        "output_tokens": 0,
        "cost_estimate_eur": 0.0,
        "latency_ms": 0.0,
        "cache_hit": False,
        "extracted_at": extracted_at,
    }


def _process_one(
    description,
    normalized_description,
    description_hash_value,
    messages,
    client,
    version,
    schema,
    timeout_s,
    max_retries,
    retry_base_s,
    retry_cap_s,
    sleep_fn,
    now_fn,
    *,
    budget=None,
    usd_per_eur=cost.DEFAULT_USD_PER_EUR,
):
    prompt_text = _prompt_text(messages)
    attempts = 0
    input_tokens = 0
    output_tokens = 0
    total_cost = 0.0
    latency_ms = 0.0
    last_error = None
    last_latency = 0.0
    for attempt in range(1, max_retries + 2):
        if budget is not None and not budget.reserve():
            if attempt == 1:
                return _queued_record(description_hash_value, version["version_id"])
            last_error = "budget_exhausted: cap reached before retry"
            break
        attempts = attempt
        call_cost = 0.0
        settled = False
        started = time.perf_counter()
        try:
            response = client(
                messages,
                schema=schema,
                max_tokens=contract.MAX_TOKENS,
                timeout_s=timeout_s,
            )
            latency_ms = (time.perf_counter() - started) * 1000
            last_latency = latency_ms
            content, raw_usage, _finish_reason = _extract_response(response)
            usage = bakeoff.normalize_usage(
                raw_usage, prompt_text, content, contract.MODEL, latency_ms
            )
            input_tokens += usage["input_tokens"]
            output_tokens += usage["output_tokens"]
            call_cost = cost.unit_cost_eur(
                usage["input_tokens"],
                usage["output_tokens"],
                contract.MODEL,
                usd_per_eur,
            )
            total_cost += call_cost
            if budget is not None:
                budget.settle(call_cost)
                settled = True
            extraction = bakeoff.parse_content(content)
            result = validate.validate_extraction(
                extraction, description=description, schema=schema
            )
            if result["status"] not in VALID_STATUSES:
                last_error = _validation_error(result)
                if attempt <= max_retries:
                    sleep_fn(bakeoff.retry_delay(attempt, retry_base_s, retry_cap_s))
                    continue
                break
            normalized = result.get("normalized") or {}
            return {
                "description_hash": description_hash_value,
                "version_id": version["version_id"],
                "status": "ok",
                "validation_status": result["status"],
                "extraction_json": json.dumps(extraction, ensure_ascii=False),
                "normalized_json": json.dumps(normalized, ensure_ascii=False),
                "error": None,
                "attempts": attempts,
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "cost_estimate_eur": total_cost,
                "latency_ms": latency_ms,
                "cache_hit": False,
                "extracted_at": now_fn(),
            }
        except ModelCallError as exc:
            last_latency = (time.perf_counter() - started) * 1000
            if budget is not None and not settled:
                budget.settle(call_cost)
                settled = True
            last_error = _error_text(exc)
            if not exc.retryable or attempt > max_retries:
                break
            sleep_fn(bakeoff.retry_delay(attempt, retry_base_s, retry_cap_s))
        except Exception as exc:  # noqa: BLE001 - row errors never abort the run
            last_latency = (time.perf_counter() - started) * 1000
            if budget is not None and not settled:
                budget.settle(call_cost)
                settled = True
            last_error = _error_text(f"{type(exc).__name__}: {exc}")
            if attempt > max_retries:
                break
            sleep_fn(bakeoff.retry_delay(attempt, retry_base_s, retry_cap_s))
    return {
        "description_hash": description_hash_value,
        "version_id": version["version_id"],
        "status": "error",
        "validation_status": "invalid",
        "extraction_json": None,
        "normalized_json": None,
        "error": last_error or "unknown error",
        "attempts": attempts,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cost_estimate_eur": total_cost,
        "latency_ms": last_latency,
        "cache_hit": False,
        "extracted_at": now_fn(),
    }


def _record_for_cached(cached_record, description_hash_value, version_id, cached_key):
    record = dict(cached_record)
    record["description_hash"] = description_hash_value
    record["version_id"] = version_id
    record["status"] = "ok"
    record["cache_hit"] = True
    record["attempts"] = 0
    record["input_tokens"] = 0
    record["output_tokens"] = 0
    record["cost_estimate_eur"] = 0.0
    record["latency_ms"] = 0.0
    record.pop("_cache_key", None)
    return record


def _percentile(values, percentile):
    if not values:
        return None
    ordered = sorted(float(value) for value in values)
    position = (len(ordered) - 1) * float(percentile)
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower
    return ordered[lower] + (ordered[upper] - ordered[lower]) * weight


def _hard_stop_reason(estimate, stopped, effective_cap, cap_run_eur):
    if not stopped or estimate.get("hard_stop"):
        return estimate["reason"]
    if effective_cap < float(cap_run_eur) - 1e-9:
        return "month_cap"
    return "run_cap"


def reconcile(summary):
    """Check the two reconciliation identities of RF-4/RF-10."""
    descriptions_ok = (
        summary.get("descriptions_pending", 0)
        == summary.get("descriptions_ok", 0)
        + summary.get("descriptions_error", 0)
        + summary.get("descriptions_skipped", 0)
        + summary.get("descriptions_queued", 0)
    )
    offers_ok = (
        summary.get("offers_pending", 0)
        == summary.get("offers_mapped", 0) + summary.get("offers_queued", 0)
    )
    return {
        "ok": descriptions_ok and offers_ok,
        "descriptions_ok": descriptions_ok,
        "offers_ok": offers_ok,
    }


def run_extraction(
    offers,
    client,
    *,
    version=None,
    prompt=None,
    schema=None,
    cached=None,
    batch_size=DEFAULT_BATCH_SIZE,
    max_workers=DEFAULT_CONCURRENCY,
    timeout_s=DEFAULT_TIMEOUT_S,
    max_retries=DEFAULT_MAX_RETRIES,
    retry_base_s=DEFAULT_RETRY_BASE_S,
    retry_cap_s=DEFAULT_RETRY_CAP_S,
    sleep_fn=time.sleep,
    now_fn=None,
    cap_run_eur=cost.DEFAULT_CAP_RUN_EUR,
    cap_month_eur=cost.DEFAULT_CAP_MONTH_EUR,
    month_to_date_eur=0.0,
    input_tokens_estimate=ESTIMATED_INPUT_TOKENS,
    output_tokens_estimate=ESTIMATED_OUTPUT_TOKENS,
    usd_per_eur=cost.DEFAULT_USD_PER_EUR,
):
    """Run the contract over offers and return extractions, maps and metrics.

    The version is computed once per run (or injected); descriptions are
    deduplicated by ``sha256(normalize_description(description))``; cached
    ``ok`` records for that version are reused without model calls; pending
    descriptions are capped by :func:`cost.estimate` and the overflow stays
    ``queued`` (never ``error``). Row errors are isolated and retried with
    bounded backoff; the function never raises for a model or row failure.
    """
    if batch_size < 1:
        raise ValueError("batch_size must be >= 1")
    if max_workers < 1:
        raise ValueError("max_workers must be >= 1")
    if timeout_s <= 0:
        raise ValueError("timeout_s must be > 0")
    if max_retries < 0:
        raise ValueError("max_retries must be >= 0")
    now_fn = now_fn or (lambda: datetime.now(timezone.utc))
    prompt_obj = prompt or contract.load_prompt()
    schema_obj = schema or contract.load_schema()
    version = version or build_contract_version()
    version_id = version["version_id"]
    cached = cached or {}
    started_at = now_fn()

    offers_by_key = OrderedDict()
    for offer in offers or []:
        source = offer.get("source_scraper")
        job_id = offer.get("job_id")
        if source is None or str(source).strip() == "" or job_id is None or str(job_id).strip() == "":
            raise ValueError("every offer needs source_scraper and job_id")
        key = (str(source), str(job_id))
        offers_by_key[key] = offer

    descriptions = OrderedDict()
    offer_hashes = {}
    for key, offer in offers_by_key.items():
        raw_description = offer.get("description_clean")
        if raw_description is None:
            raw_description = offer.get("description")
        normalized = normalize_description(raw_description)
        digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
        if digest not in descriptions:
            descriptions[digest] = {
                "hash": digest,
                "description": normalized,
                "meta": {
                    "title": offer.get("title"),
                    "company_name": offer.get("company_name") or offer.get("company"),
                    "source": offer.get("source") or offer.get("source_scraper"),
                },
            }
        offer_hashes[key] = digest

    records = {}
    call_candidates = []
    for digest, info in descriptions.items():
        if info["description"] == "":
            records[digest] = {
                "description_hash": digest,
                "version_id": version_id,
                "status": "skipped",
                "validation_status": None,
                "extraction_json": None,
                "normalized_json": None,
                "error": "empty_description",
                "attempts": 0,
                "input_tokens": 0,
                "output_tokens": 0,
                "cost_estimate_eur": 0.0,
                "latency_ms": 0.0,
                "cache_hit": False,
                "extracted_at": now_fn(),
            }
            continue
        cached_record = cached.get(cache_key(digest, version_id))
        if isinstance(cached_record, dict) and cached_record.get("status") == "ok":
            records[digest] = _record_for_cached(
                cached_record, digest, version_id, cache_key(digest, version_id)
            )
        else:
            call_candidates.append(digest)

    estimate = cost.estimate(
        pending=len(call_candidates),
        input_tokens=input_tokens_estimate,
        output_tokens=output_tokens_estimate,
        model=contract.MODEL,
        cap_run_eur=cap_run_eur,
        cap_month_eur=cap_month_eur,
        month_to_date_eur=month_to_date_eur,
        usd_per_eur=usd_per_eur,
    )
    allowed = call_candidates[: estimate["max_descriptions"]]
    queued = call_candidates[estimate["max_descriptions"] :]
    for digest in queued:
        records[digest] = {
            "description_hash": digest,
            "version_id": version_id,
            "status": "queued",
            "validation_status": None,
            "extraction_json": None,
            "normalized_json": None,
            "error": None,
            "attempts": 0,
            "input_tokens": 0,
            "output_tokens": 0,
            "cost_estimate_eur": 0.0,
            "latency_ms": 0.0,
            "cache_hit": False,
            "extracted_at": None,
        }

    effective_cap = estimate["effective_cap_eur"]
    call_estimate = cost.unit_cost_eur(
        input_tokens_estimate,
        output_tokens_estimate,
        contract.MODEL,
        usd_per_eur,
    )
    # The effective cap is enforced even when the call estimate is zero, so a
    # model that reports real usage above the cap cannot run unbounded.
    budget = RunBudget(effective_cap, call_estimate)
    remaining_allowed = list(allowed)
    while remaining_allowed:
        batch_digests = remaining_allowed[:batch_size]
        remaining_allowed = remaining_allowed[batch_size:]
        pending_batch = []
        for digest in batch_digests:
            info = descriptions[digest]
            messages = prompt_module.build_messages(
                info["description"],
                title=info["meta"].get("title"),
                company=info["meta"].get("company_name"),
                source=info["meta"].get("source"),
                prompt=prompt_obj,
            )
            pending_batch.append((digest, info, messages))
        if max_workers == 1:
            results = [
                _process_one(
                    info["description"],
                    info["description"],
                    digest,
                    messages,
                    client,
                    version,
                    schema_obj,
                    timeout_s,
                    max_retries,
                    retry_base_s,
                    retry_cap_s,
                    sleep_fn,
                    now_fn,
                    budget=budget,
                    usd_per_eur=usd_per_eur,
                )
                for digest, info, messages in pending_batch
            ]
        else:
            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                futures = [
                    executor.submit(
                        _process_one,
                        info["description"],
                        info["description"],
                        digest,
                        messages,
                        client,
                        version,
                        schema_obj,
                        timeout_s,
                        max_retries,
                        retry_base_s,
                        retry_cap_s,
                        sleep_fn,
                        now_fn,
                        budget=budget,
                        usd_per_eur=usd_per_eur,
                    )
                    for digest, info, messages in pending_batch
                ]
                results = [future.result() for future in futures]
        for record in results:
            records[record["description_hash"]] = record
        spent = sum(
            record["cost_estimate_eur"]
            for record in records.values()
            if not record.get("cache_hit")
        )
        if (
            remaining_allowed
            and effective_cap > 0
            and spent >= effective_cap
        ):
            for digest in remaining_allowed:
                records[digest] = {
                    "description_hash": digest,
                    "version_id": version_id,
                    "status": "queued",
                    "validation_status": None,
                    "extraction_json": None,
                    "normalized_json": None,
                    "error": None,
                    "attempts": 0,
                    "input_tokens": 0,
                    "output_tokens": 0,
                    "cost_estimate_eur": 0.0,
                    "latency_ms": 0.0,
                    "cache_hit": False,
                    "extracted_at": None,
                }
            remaining_allowed = []

    ordered_records = [records[digest] for digest in descriptions]
    offer_records = []
    for key, digest in offer_hashes.items():
        desc_record = records[digest]
        offer_records.append(
            {
                "source_scraper": key[0],
                "job_id": key[1],
                "description_hash": digest,
                "version_id": version_id,
                "status": "queued" if desc_record["status"] == "queued" else "mapped",
            }
        )

    counts = {status: 0 for status in ("ok", "error", "skipped", "queued")}
    for record in ordered_records:
        counts[record["status"]] += 1
    offers_mapped = sum(1 for offer in offer_records if offer["status"] == "mapped")
    offers_queued = sum(1 for offer in offer_records if offer["status"] == "queued")
    latencies = [
        record["latency_ms"]
        for record in ordered_records
        if record["status"] == "ok" and not record.get("cache_hit") and record["latency_ms"] > 0
    ]
    total_input = sum(record["input_tokens"] for record in ordered_records)
    total_output = sum(record["output_tokens"] for record in ordered_records)
    total_cost = sum(record["cost_estimate_eur"] for record in ordered_records)
    model_calls = sum(
        record["attempts"]
        for record in ordered_records
        if record["status"] in ("ok", "error") and not record.get("cache_hit")
    )
    error_messages = [
        record["error"] for record in ordered_records if record["status"] == "error" and record["error"]
    ]
    finished_at = now_fn()
    budget_exhausted = any(
        record["status"] == "error"
        and str(record.get("error") or "").startswith("budget_exhausted")
        for record in ordered_records
    )
    hard_stop = (
        bool(estimate["hard_stop"]) or counts["queued"] > 0 or budget_exhausted
    )
    summary = {
        "status": "degraded" if counts["error"] > 0 else "ok",
        "version_id": version_id,
        "descriptions_pending": len(ordered_records),
        "descriptions_ok": counts["ok"],
        "descriptions_error": counts["error"],
        "descriptions_skipped": counts["skipped"],
        "descriptions_queued": counts["queued"],
        "offers_pending": len(offer_records),
        "offers_mapped": offers_mapped,
        "offers_queued": offers_queued,
        "cache_hits": sum(1 for record in ordered_records if record.get("cache_hit")),
        "model_calls": model_calls,
        "input_tokens": total_input,
        "output_tokens": total_output,
        "cost_estimate_eur": total_cost,
        "cost_estimate_usd": total_cost * usd_per_eur,
        "latency_p50_ms": _percentile(latencies, 0.50),
        "latency_p95_ms": _percentile(latencies, 0.95),
        "hard_stop": hard_stop,
        "hard_stop_reason": _hard_stop_reason(
            estimate, hard_stop, effective_cap, cap_run_eur
        ),
        "error_summary": "; ".join(error_messages)[:MAX_ERROR_CHARS] or None,
        "started_at": started_at,
        "finished_at": finished_at,
    }
    summary["reconciliation"] = reconcile(summary)
    return {
        "version": version,
        "descriptions": ordered_records,
        "offers": offer_records,
        "summary": summary,
        "estimate": estimate,
    }
