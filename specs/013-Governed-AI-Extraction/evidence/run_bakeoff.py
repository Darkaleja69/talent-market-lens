r"""Run the T-02 bake-off against Databricks serving endpoints.

This is a local runner: it reads a labels JSONL, calls the serving endpoints
with the OpenAI-compatible REST API and evaluates each prompt/model combination
with ``ai_extraction.eval``. It never writes the token and never puts
descriptions or PII in the report.

Usage:
    python specs/013-Governed-AI-Extraction/evidence/run_bakeoff.py --limit 1 --prompt both --model both --dry-run
    python specs/013-Governed-AI-Extraction/evidence/run_bakeoff.py --prompt both --model both
"""
from __future__ import annotations

import argparse
import configparser
import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "databricks_notebooks"))

from ai_extraction import bakeoff, contract, labeling  # noqa: E402

DEFAULT_LABELS = Path(
    r"C:\Users\aleja\Documents\talent-market-lens-013-local-data\t02-labels-dev.jsonl"
)
DEFAULT_OUTPUT_DIR = Path(
    r"C:\Users\aleja\Documents\talent-market-lens-013-local-data\t02-bakeoff-runs"
)
DEFAULT_REPORT = Path(
    r"C:\Users\aleja\Documents\talent-market-lens-013-local-data\t02-bakeoff-report.md"
)
DEFAULT_METRICS = Path(
    r"C:\Users\aleja\Documents\talent-market-lens-013-local-data\t02-bakeoff-metrics.json"
)
DEFAULT_PROFILE = "vs_code"
HTTP_TIMEOUT = 120
MAX_ERROR_CHARS = 400


class HttpCallError(RuntimeError):
    def __init__(self, status, message):
        super().__init__(f"HTTP {status}: {message}")
        self.status = status
        self.message = message


def _sanitize(text, limit=MAX_ERROR_CHARS):
    return bakeoff.sanitize_text(text, limit=limit)


def _read_labels(path, split="dev"):
    rows = []
    with Path(path).open("r", encoding="utf-8-sig") as handle:
        for number, line in enumerate(handle, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except ValueError as exc:
                raise ValueError(f"línea {number} no es JSON válido: {exc}") from exc
            if not isinstance(row, dict) or not row.get("sample_id"):
                raise ValueError(f"línea {number} no tiene sample_id")
            rows.append(row)
    selected = [row for row in rows if str(row.get("split")) == split]
    if not selected:
        raise ValueError(f"el JSONL no trae ofertas con split={split}")
    return selected


def _validate_labels(rows):
    failures = []
    for row in rows:
        description = row.get("description_clean") or row.get("description")
        result = labeling.validate_expected(row.get("expected"), description)
        if result.get("status") not in ("ok", "abstained") or result.get("errors"):
            failures.append((str(row.get("sample_id")), result.get("errors")[:5]))
    if failures:
        detail = "; ".join(
            f"{sample_id}: {', '.join(str(error) for error in errors)}"
            for sample_id, errors in failures
        )
        raise ValueError(f"etiquetas inválidas, no se puntúa: {detail}")


def _databricks_config_host(profile):
    path = Path.home() / ".databrickscfg"
    if not path.is_file():
        return None
    parser = configparser.ConfigParser(interpolation=None)
    try:
        parser.read(path, encoding="utf-8")
    except (OSError, configparser.Error):
        return None
    if parser.has_option(profile, "host"):
        return parser.get(profile, "host").strip().rstrip("/")
    return None


def _databricks_config_token(profile):
    path = Path.home() / ".databrickscfg"
    if not path.is_file():
        return None
    parser = configparser.ConfigParser(interpolation=None)
    try:
        parser.read(path, encoding="utf-8")
    except (OSError, configparser.Error):
        return None
    if parser.has_option(profile, "token"):
        token = parser.get(profile, "token").strip()
        # Only a literal PAT is supported; env:/profile: references are not resolved.
        return token if bakeoff.is_literal_token(token) else None
    return None


def _auth_host(profile):
    host = _databricks_config_host(profile)
    if host:
        return host
    try:
        completed = subprocess.run(
            ["databricks", "auth", "describe", "--profile", profile],
            capture_output=True,
            text=True,
            timeout=60,
            encoding="utf-8",
            errors="replace",
        )
    except (OSError, subprocess.SubprocessError):
        completed = None
    if completed is not None and completed.returncode == 0:
        output = completed.stdout or ""
        try:
            payload = json.loads(output)
            if isinstance(payload, dict) and payload.get("host"):
                return str(payload["host"]).rstrip("/")
        except ValueError:
            pass
        match = re.search(r"https://[^\s\"']+", output)
        if match:
            return match.group(0).rstrip("/")
    raise RuntimeError(
        f"no se pudo obtener el host del perfil {profile!r}; "
        "revisa `databricks auth describe --profile`"
    )


def _auth_token(profile):
    try:
        completed = subprocess.run(
            ["databricks", "auth", "token", "--profile", profile],
            capture_output=True,
            text=True,
            timeout=60,
            encoding="utf-8",
            errors="replace",
        )
    except (OSError, subprocess.SubprocessError):
        completed = None
    if completed is not None and completed.returncode == 0:
        output = (completed.stdout or "").strip()
        if output:
            try:
                payload = json.loads(output)
                if isinstance(payload, dict) and payload.get("access_token"):
                    return str(payload["access_token"])
            except ValueError:
                pass
            return output.splitlines()[0].strip()
    # ``auth token`` falls back to a PAT stored in the profile (vs_code uses pat).
    fallback = _databricks_config_token(profile)
    if fallback:
        return fallback
    return_code = completed.returncode if completed is not None else "n/a"
    raise RuntimeError(
        f"`databricks auth token --profile {profile}` falló (rc={return_code}) y "
        "el perfil no tiene un PAT literal en `.databrickscfg`; revisa el login "
        "del perfil (las referencias env:/profile: no se resuelven)"
    )


def _http_message(exc):
    message = ""
    try:
        message = exc.read().decode("utf-8", "replace")
    except Exception:
        message = ""
    try:
        payload = json.loads(message)
        message = (
            payload.get("message")
            or payload.get("error_code")
            or payload.get("error")
            or message
        )
    except ValueError:
        pass
    return _sanitize(message)


def _invoke(host, token, endpoint, body, timeout=HTTP_TIMEOUT):
    url = host.rstrip("/") + f"/serving-endpoints/{endpoint}/invocations"
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    last_error = None
    for attempt in range(1, 4):
        request = urllib.request.Request(
            url,
            data=data,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                raw = response.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as exc:
            message = _http_message(exc)
            last_error = HttpCallError(exc.code, message)
            if bakeoff.should_retry_status(exc.code) and attempt < 3:
                time.sleep(bakeoff.retry_delay(attempt))
                continue
            raise last_error from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise HttpCallError(0, f"conexión: {type(exc).__name__}") from exc
        try:
            return json.loads(raw)
        except ValueError as exc:
            raise HttpCallError(0, "respuesta HTTP no JSON") from exc
    if last_error is not None:
        raise last_error
    raise HttpCallError(0, "sin respuesta")


def _prompt_text(messages):
    return "\n\n".join(str(message.get("content") or "") for message in messages)


def _flags(model_key, include_response_format, include_reasoning_effort):
    return {
        "include_response_format": include_response_format,
        "include_reasoning_effort": include_reasoning_effort,
    }


def _call_json(
    host,
    token,
    endpoint,
    messages,
    schema,
    model_key,
    dry_run=False,
    max_tokens=1200,
):
    """Call one combo, falling back when a capability field is rejected."""
    model = bakeoff.MODELS[model_key]
    prompt_text = _prompt_text(messages)
    if dry_run:
        # The caller replaces the payload with the synthetic expected object.
        return {
            "payload": None,
            "fallback": "",
            "latency_ms": 1.0,
            "prompt_text": prompt_text,
        }
    flags = _flags(
        model_key,
        include_response_format=model["response_format"],
        include_reasoning_effort=model["reasoning_effort"],
    )
    last_error = None
    for _ in range(3):
        body = bakeoff.request_body(
            messages,
            schema,
            include_response_format=flags["include_response_format"],
            include_reasoning_effort=flags["include_reasoning_effort"],
            max_tokens=max_tokens,
        )
        started = time.perf_counter()
        try:
            payload = _invoke(host, token, endpoint, body)
            latency_ms = (time.perf_counter() - started) * 1000
            fallback = ""
            if not flags["include_response_format"] and model["response_format"]:
                fallback = "sin response_format"
            if not flags["include_reasoning_effort"] and model["reasoning_effort"]:
                fallback = (fallback + "; " if fallback else "") + "sin reasoning_effort"
            return {
                "payload": payload,
                "fallback": fallback,
                "latency_ms": latency_ms,
                "prompt_text": prompt_text,
            }
        except HttpCallError as exc:
            last_error = exc
            new_flags = bakeoff.fallback_flags(
                model_key,
                exc.status,
                flags["include_response_format"],
                flags["include_reasoning_effort"],
            )
            if new_flags is None:
                raise
            flags = new_flags
    if last_error is not None:
        raise last_error
    raise RuntimeError("no se pudo construir la petición")


def _raw_record(combo, row, result):
    return {
        "prompt": combo[0],
        "model": combo[1],
        "sample_id": row.get("sample_id"),
        "status": result.get("status"),
        "fallback": result.get("fallback", ""),
        "latency_ms": result.get("latency_ms"),
        "usage": result.get("usage"),
        "error": result.get("error"),
        "response": result.get("payload"),
    }


def _save_raw(output_dir, combo, row, result):
    safe_id = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(row.get("sample_id")))
    path = Path(output_dir) / f"{combo[0]}__{combo[1]}__{safe_id}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    record = _raw_record(combo, row, result)
    # Raw responses must keep descriptions/evidence/PII for scoring, but never
    # secrets. Only token/key patterns are redacted here.
    record["response"] = bakeoff.redact_secrets_in_object(record.get("response"))
    path.write_text(
        json.dumps(record, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return path


def _call_one(row, combo, schema, host, token, dry_run, max_tokens=1200):
    prompt_id, model_key = combo
    prompt = bakeoff.load_prompt(prompt_id)
    messages = bakeoff.build_messages(row, prompt)
    model = bakeoff.MODELS[model_key]
    try:
        called = _call_json(
            host,
            token,
            model["endpoint"],
            messages,
            schema,
            model_key,
            dry_run=dry_run,
            max_tokens=max_tokens,
        )
        if dry_run:
            payload = bakeoff.fake_completion(
                row.get("expected") or {},
                called["prompt_text"],
                model["price_model"],
                latency_ms=1,
            )
            called["payload"] = payload
            called["latency_ms"] = 1.0
        prediction = bakeoff.prediction_from_response(
            row.get("sample_id"),
            called["payload"],
            called["prompt_text"],
            model["price_model"],
            called["latency_ms"],
        )
        return {
            "status": "dry-run" if dry_run else "ok",
            "latency_ms": called["latency_ms"],
            "usage": prediction["usage"],
            "prediction": prediction,
            "payload": called["payload"],
            "fallback": called["fallback"],
            "error": None,
        }
    except (HttpCallError, RuntimeError, ValueError) as exc:
        message = _sanitize(str(exc))
        return {
            "status": "error",
            "latency_ms": 0.0,
            "usage": None,
            "prediction": None,
            "payload": None,
            "fallback": "",
            "error": message,
        }


def _is_inside_repo(path):
    try:
        Path(path).resolve().relative_to(REPO_ROOT.resolve())
        return True
    except ValueError:
        return False


def _write_report(path, results, recommendation, incidents, meta):
    mode = "dry-run" if meta.get("dry_run") else "real"
    split = meta.get("split", "dev")
    incidents = [_sanitize(item) for item in incidents]
    lines = [
        "# Bake-off T-02 — informe",
        "",
        f"> Generado: {meta['generated_at']}. Muestra: **{meta['samples']}** ofertas "
        f"`{split}`; prompts: {', '.join(meta['prompts'])}; modelos: "
        f"{', '.join(meta['models'])}; perfil: `{meta['profile']}`; "
        f"max_tokens: {meta.get('max_tokens', 1200)}; modo: "
        f"**{mode}**. Sin descripciones ni PII; solo agregados.",
        "",
        "## Tabla por combinación",
        "",
        bakeoff.metrics_table(results),
        "",
        "## Recomendación",
        "",
        recommendation,
        "",
    ]
    failures = bakeoff.summarize_failures(results)
    lines.extend(["## Umbrales incumplidos", "", failures or "Ninguno.", ""])
    lines.extend(["## Incidencias", ""])
    if incidents:
        lines.extend(f"- {item}" for item in incidents)
    else:
        lines.append("- Ninguna.")
    lines.extend(
        [
            "",
            "## Límites",
            "",
            "- El 70B puede no soportar `response_format`; en ese caso se reintenta sin él "
            "y se valida con `validate.py`. La tabla no distingue la variante: revisa "
            "`fallback` en las respuestas crudas.",
            "- Una muestra pequeña no decide el contrato: la recomendación exige al menos "
            "10 muestras y el bake-off completo usa 90 `dev`.",
            "- El coste es estimado con los tokens de `usage` y los precios de lista; la "
            "factura real de Databricks queda `[NO VERIFICADO]`.",
            "",
        ]
    )
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(lines), encoding="utf-8")


def _write_metrics(path, results, meta, errors, fallbacks):
    safe_errors = [
        {**error, "error": _sanitize(error.get("error"))} for error in errors
    ]
    safe_fallbacks = [
        {**fallback, "fallback": _sanitize(fallback.get("fallback"))}
        for fallback in fallbacks
    ]
    payload = {
        "generated_at": meta["generated_at"],
        "labels": meta["labels"],
        "samples": meta["samples"],
        "prompts": meta["prompts"],
        "models": meta["models"],
        "profile": meta["profile"],
        "split": meta.get("split", "dev"),
        "max_tokens": meta.get("max_tokens", 1200),
        "dry_run": meta["dry_run"],
        "results": results,
        "errors": safe_errors,
        "fallbacks": safe_fallbacks,
    }
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def build_parser():
    parser = argparse.ArgumentParser(
        description="Bake-off local T-02 contra endpoints de Databricks."
    )
    parser.add_argument("--labels", default=str(DEFAULT_LABELS), help="JSONL local de etiquetas")
    parser.add_argument(
        "--split",
        choices=("dev", "test"),
        default="dev",
        help="split del gold set a evaluar",
    )
    parser.add_argument("--prompt", choices=bakeoff.PROMPT_CHOICES, default="both")
    parser.add_argument("--model", choices=bakeoff.MODEL_CHOICES, default="both")
    parser.add_argument("--limit", type=int, help="máximo de ofertas a evaluar")
    parser.add_argument("--dry-run", action="store_true", help="modelo falso, sin red")
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR), help="respuestas crudas (fuera del repo)")
    parser.add_argument("--report", default=str(DEFAULT_REPORT), help="markdown de salida")
    parser.add_argument("--metrics", default=str(DEFAULT_METRICS), help="JSON de métricas")
    parser.add_argument("--profile", default=DEFAULT_PROFILE)
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--max-tokens", type=int, default=1200)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.limit is not None and args.limit < 1:
        print("--limit debe ser >= 1", file=sys.stderr)
        return 2
    if args.concurrency < 1:
        print("--concurrency debe ser >= 1", file=sys.stderr)
        return 2
    if args.max_tokens < 1:
        print("--max-tokens debe ser >= 1", file=sys.stderr)
        return 2
    if _is_inside_repo(args.output_dir):
        print(
            "Las respuestas crudas pueden contener PII y no pueden escribirse dentro "
            f"del repositorio: {args.output_dir}",
            file=sys.stderr,
        )
        return 2

    try:
        rows = _read_labels(args.labels, split=args.split)
        if args.limit:
            rows = rows[: args.limit]
        _validate_labels(rows)
    except (OSError, ValueError) as exc:
        print(f"No se puede puntuar: {exc}", file=sys.stderr)
        return 2

    prompts = bakeoff.resolve_prompts(args.prompt)
    models = bakeoff.resolve_models(args.model)
    combos = [(prompt, model) for prompt in prompts for model in models]
    schema = contract.load_schema()
    host = None
    token = None
    if not args.dry_run:
        try:
            host = _auth_host(args.profile)
            token = _auth_token(args.profile)
        except RuntimeError as exc:
            print(f"Autenticación: {exc}", file=sys.stderr)
            return 2

    print(
        f"Bake-off: {len(rows)} ofertas {args.split}; {len(combos)} combinaciones; "
        f"{'dry-run' if args.dry_run else 'endpoints reales'}."
    )
    started = time.monotonic()
    tasks = [(row, combo) for row in rows for combo in combos]
    results_by_combo = {combo: [] for combo in combos}
    incidents = []
    errors = []
    fallbacks = []
    with ThreadPoolExecutor(max_workers=args.concurrency) as executor:
        futures = {
            executor.submit(
                _call_one,
                row,
                combo,
                schema,
                host,
                token,
                args.dry_run,
                max_tokens=args.max_tokens,
            ): (row, combo)
            for row, combo in tasks
        }
        for future in as_completed(futures):
            row, combo = futures[future]
            result = future.result()
            _save_raw(args.output_dir, combo, row, result)
            if result["status"] == "error":
                errors.append(
                    {
                        "prompt": combo[0],
                        "model": combo[1],
                        "sample_id": row.get("sample_id"),
                        "error": result["error"],
                    }
                )
                print(f"{combo[0]}/{combo[1]} {row.get('sample_id')}: error")
            else:
                if result["fallback"]:
                    fallbacks.append(
                        {
                            "prompt": combo[0],
                            "model": combo[1],
                            "sample_id": row.get("sample_id"),
                            "fallback": result["fallback"],
                        }
                    )
                print(
                    f"{combo[0]}/{combo[1]} {row.get('sample_id')}: {result['status']} "
                    f"({result['latency_ms']:.0f} ms, "
                    f"{result['usage']['input_tokens']}+{result['usage']['output_tokens']} tokens)"
                )
            if result["prediction"] is not None:
                results_by_combo[combo].append(result["prediction"])

    try:
        results = bakeoff.evaluate_combinations(
            rows,
            results_by_combo,
            thresholds=contract.load_thresholds(),
            split=args.split,
        )
    except (ValueError, OSError) as exc:
        print(f"No se pudo evaluar: {exc}", file=sys.stderr)
        return 2
    recommendation = bakeoff.recommendation(results, min_samples=10)
    fallback_counter = Counter(
        (fallback["prompt"], fallback["model"], fallback["fallback"])
        for fallback in fallbacks
    )
    for (prompt_id, model_key, reason), count in sorted(fallback_counter.items()):
        incidents.append(
            f"`{prompt_id}/{model_key}`: {reason} en {count} llamada(s)."
        )
    error_counter = Counter(
        (error["prompt"], error["model"], error["error"]) for error in errors
    )
    for (prompt_id, model_key, message), count in sorted(error_counter.items()):
        incidents.append(
            f"`{prompt_id}/{model_key}`: {message} ({count} llamada(s))."
        )
    meta = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "labels": str(args.labels),
        "samples": len(rows),
        "prompts": prompts,
        "models": models,
        "profile": args.profile,
        "split": args.split,
        "max_tokens": args.max_tokens,
        "dry_run": bool(args.dry_run),
    }
    _write_report(args.report, results, recommendation, incidents, meta)
    _write_metrics(args.metrics, results, meta, errors, fallbacks)

    print("")
    print(bakeoff.metrics_table(results))
    print("")
    print(recommendation)
    print(
        f"Informe: {args.report} · métricas: {args.metrics} · "
        f"crudas: {args.output_dir} · {time.monotonic() - started:.1f} s."
    )
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
