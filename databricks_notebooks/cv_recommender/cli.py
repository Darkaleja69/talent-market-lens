"""Command line for the CV recommender contract, recommendation, evaluation and convergence (offline).

Usage:
    python databricks_notebooks/cv_recommender/cli.py validate --config-dir <dir> [--artifact <recommender.json>] [--meta <meta.json>]
    python databricks_notebooks/cv_recommender/cli.py convergence --check <convergence.md> [--require-green] [--config-dir <dir>]
    python databricks_notebooks/cv_recommender/cli.py eval --bank <dir> --artifact <recommender.json> [--thresholds <json>] [--require-thresholds] [--report <report.json>] [--split <calibration|validation|test>]... [--segment <field=value>]... [--diagnostics] [--retrieval-config <json>] [--rerank-config <json>]
    (eval without --split uses the bank eval_splits; default calibration + validation, never test implicitly)
    python databricks_notebooks/cv_recommender/cli.py calibrate [--config-dir <dir>] [--corpus <dir>] [--bank <dir>] [--grid <json>] [--output <report.json>] [--data-date <YYYY-MM-DD>]
    (calibration harness: only calibration/validation splits, never test; default grid = calibration_grid_v2b.json, the persisted selection grid)
    python databricks_notebooks/cv_recommender/cli.py match --cv <cv.txt|cv.pdf> --artifact <recommender.json> [--apply-urls <json>] [--top-k N] [--json] [--explain-llm]
    python databricks_notebooks/cv_recommender/cli.py model info --artifact <recommender.json> [--meta <meta.json>] [--json]
    python databricks_notebooks/cv_recommender/cli.py rollback --version <v> --storage-root <dir> --config-dir <dir> --export-prefix <prefix> [--json]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cv_recommender import (  # noqa: E402
    contract,
    convergence,
    corpus_policy,
    evaluate,
    extract,
    features,
    pdf_extract,
    publish,
    ranking,
    report,
    retrieval,
    salary,
    schema,
    taxonomy,
    training,
)

MATCH_TOP_K_MAX = 50
_RECOMMENDER_CONFIG_VALIDATORS = (
    ("retrieval_v1.json", retrieval.validate_retrieval_config),
    ("rerank_v1.json", ranking.validate_rerank_config),
    ("salary_v1.json", salary.validate_salary_config),
)
_RECOMMENDER_V2_CONFIG_VALIDATORS = (
    ("features_v2.json", features.validate_features_config),
    ("ranking_v2.json", training.validate_ranking_config),
    ("retrieval_v2.json", retrieval.validate_retrieval_config),
    ("rerank_v2.json", ranking.validate_rerank_config),
)


def _validate_recommender_configs(config_directory):
    """Validate the versioned recommendation configs present in the package.

    Partial config directories without any of the three files keep the T-02
    contract-only validation behaviour; once one exists, all three are required
    and validated.
    """
    findings = []
    llm_names = ("llm_contract_v1.json", "llm_prompt_v1.md", "llm_schema_v1.json")
    if any((config_directory / name).exists() for name in llm_names):
        from cv_recommender import llm_explain

        try:
            findings.extend(llm_explain.validate_llm_contract(config_directory))
        except llm_explain.LlmContractError as exc:
            return [], str(exc)
    v2_names = ("taxonomy_v2.json", "skill_aliases_v2.json")
    if any((config_directory / name).exists() for name in v2_names):
        try:
            taxonomy.load_taxonomy(config_directory, taxonomy_version="v2")
        except taxonomy.TaxonomyError as exc:
            findings.append(str(exc))
    policy_path = config_directory / corpus_policy.CORPUS_POLICY_FILENAME
    if policy_path.exists():
        try:
            policy_payload = contract.loads_strict(
                policy_path.read_text(encoding="utf-8-sig")
            )
        except (OSError, ValueError) as exc:
            return (
                [],
                f"no se pudo leer {corpus_policy.CORPUS_POLICY_FILENAME}: {exc}",
            )
        if not isinstance(policy_payload, dict):
            findings.append(
                f"{corpus_policy.CORPUS_POLICY_FILENAME}: debe ser un objeto JSON"
            )
        else:
            findings.extend(
                corpus_policy.validate_corpus_policy(
                    policy_payload, corpus_policy.CORPUS_POLICY_FILENAME
                )
            )
    for name, validator in _RECOMMENDER_V2_CONFIG_VALIDATORS:
        path = config_directory / name
        if not path.is_file():
            continue
        try:
            payload = contract.loads_strict(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as exc:
            return [], f"no se pudo leer {name}: {exc}"
        if not isinstance(payload, dict):
            findings.append(f"{name}: debe ser un objeto JSON")
            continue
        findings.extend(validator(payload, name))
    validated_thresholds = {}
    for version in evaluate.THRESHOLDS_VERSIONS:
        name = evaluate.THRESHOLDS_CONFIG_FILENAMES[version]
        path = config_directory / name
        if not path.is_file():
            continue
        try:
            payload = contract.loads_strict(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as exc:
            return [], f"no se pudo leer {name}: {exc}"
        if not isinstance(payload, dict):
            findings.append(f"{name}: debe ser un objeto JSON")
            continue
        findings.extend(evaluate.validate_thresholds_config(payload, name))
        if payload.get("thresholds_version") == version:
            validated_thresholds[version] = payload
    for publish_version in publish.PUBLISH_VERSIONS:
        name = publish.PUBLISH_CONFIG_FILENAMES[publish_version]
        path = config_directory / name
        if not path.is_file():
            continue
        try:
            payload = contract.loads_strict(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as exc:
            return [], f"no se pudo leer {name}: {exc}"
        if not isinstance(payload, dict):
            findings.append(f"{name}: debe ser un objeto JSON")
            continue
        paired_thresholds = None
        for thresholds_version, paired in publish.THRESHOLDS_PUBLISH_VERSIONS.items():
            if paired == publish_version:
                paired_thresholds = validated_thresholds.get(thresholds_version)
        findings.extend(
            publish.validate_publish_config(payload, paired_thresholds, name)
        )
    for grid_version, grid_name in sorted(evaluate.CALIBRATION_GRID_FILES.items()):
        grid_path = config_directory / grid_name
        if not grid_path.is_file():
            continue
        try:
            evaluate.load_calibration_grid(config_directory, grid_version=grid_version)
        except evaluate.EvaluationError as exc:
            findings.append(str(exc))
    selection_path = config_directory / evaluate.CALIBRATION_SELECTION_FILENAME
    if selection_path.is_file():
        try:
            evaluate.load_calibration_selection(config_directory)
        except evaluate.EvaluationError as exc:
            findings.append(str(exc))
    names = [name for name, _validator in _RECOMMENDER_CONFIG_VALIDATORS]
    if not any((config_directory / name).exists() for name in names):
        return findings, None
    for name, validator in _RECOMMENDER_CONFIG_VALIDATORS:
        path = config_directory / name
        if not path.is_file():
            findings.append(f"{name}: fichero obligatorio ausente")
            continue
        try:
            payload = contract.loads_strict(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as exc:
            return [], f"no se pudo leer {name}: {exc}"
        if not isinstance(payload, dict):
            findings.append(f"{name}: debe ser un objeto JSON")
            continue
        findings.extend(validator(payload, name))
    return findings, None


def _read_json_object(path):
    raw = Path(path).read_bytes()
    payload = contract.loads_strict(raw.decode("utf-8-sig"))
    if not isinstance(payload, dict):
        raise ValueError(f"{Path(path).name} debe ser un objeto JSON")
    return payload, raw


def _validate(args):
    if args.meta and not args.artifact:
        print("Validación imposible: --meta requiere --artifact.", file=sys.stderr)
        return 2
    try:
        config = contract.load_config(args.config_dir)
    except (OSError, ValueError) as exc:
        print(f"Validación imposible: no se pudo leer la configuración: {exc}", file=sys.stderr)
        return 2
    findings = []
    checked = 0
    config_errors = contract.validate_config(config)
    if config_errors:
        findings.extend(f"config/contract_v1.json: {error}" for error in config_errors)
    if not config_errors:
        config_directory = contract.config_path(args.config_dir).parent
        config_findings, config_fatal = _validate_recommender_configs(config_directory)
        if config_fatal:
            print(
                f"Validación imposible: no se pudo leer la configuración: {config_fatal}",
                file=sys.stderr,
            )
            return 2
        findings.extend(config_findings)
        if args.artifact:
            try:
                artifact, raw_bytes = _read_json_object(args.artifact)
                meta = None
                if args.meta:
                    meta, _ = _read_json_object(args.meta)
            except (OSError, ValueError) as exc:
                print(f"Validación imposible: {exc}", file=sys.stderr)
                return 2
            if meta is not None:
                errors = contract.validate_pair(
                    artifact, meta, raw_bytes, config, today=None
                )
                label = f"{Path(args.artifact).name} + {Path(args.meta).name}"
            else:
                errors = contract.validate_artifact(
                    artifact, config, raw_bytes=raw_bytes, today=None
                )
                label = Path(args.artifact).name
            checked += 1
            findings.extend(f"{label}: {error}" for error in errors)
        else:
            valid_dir = Path(args.config_dir) / "fixtures" / "valid"
            artifact_path = valid_dir / "recommender.json"
            meta_path = valid_dir / "meta.json"
            try:
                artifact, raw_bytes = _read_json_object(artifact_path)
                meta = None
                if meta_path.is_file():
                    meta, _ = _read_json_object(meta_path)
            except (OSError, ValueError) as exc:
                print(f"Validación imposible: {exc}", file=sys.stderr)
                return 2
            if meta is not None:
                errors = contract.validate_pair(
                    artifact, meta, raw_bytes, config, today=None
                )
                label = "fixtures/valid/recommender.json + fixtures/valid/meta.json"
            else:
                errors = contract.validate_artifact(
                    artifact, config, raw_bytes=raw_bytes, today=None
                )
                label = "fixtures/valid/recommender.json"
            checked += 1
            findings.extend(f"{label}: {error}" for error in errors)
    if findings:
        print(f"Contrato inválido: {len(findings)} hallazgo(s).")
        for finding in findings:
            print(f"  - {finding}")
        return 1
    summary = contract.config_summary(config)
    print(
        "Contrato válido: "
        f"schema_version={summary['schema_version']}, "
        f"artifact_max_bytes={summary['artifact_max_bytes']}, "
        f"meta_max_bytes={summary['meta_max_bytes']}, "
        f"ops={summary['ops_table']}; "
        f"{checked} fixture(s) o artefacto(s) validado(s)."
    )
    return 0


def _convergence(args):
    required_rfs = None
    if args.config_dir:
        try:
            config = contract.load_config(args.config_dir)
        except (OSError, ValueError) as exc:
            print(
                f"Convergencia imposible: no se pudo leer la configuración: {exc}",
                file=sys.stderr,
            )
            return 2
        config_errors = contract.validate_config(config)
        if config_errors:
            print(
                f"Convergencia imposible: configuración inválida ({len(config_errors)} hallazgo(s)).",
                file=sys.stderr,
            )
            for error in config_errors:
                print(f"  - {error}", file=sys.stderr)
            return 2
        required_rfs = config.get("required_rfs")
    try:
        result = convergence.check_convergence(
            args.check,
            require_green=args.require_green,
            required_rfs=required_rfs,
        )
    except (OSError, ValueError) as exc:
        print(f"No se pudo leer la matriz: {exc}", file=sys.stderr)
        return 2
    states = ", ".join(f"{state}={count}" for state, count in sorted(result["by_status"].items()))
    if result["ok"]:
        print(
            f"Matriz de convergencia válida: {result['rows']} RF "
            f"({states or 'sin filas'})."
        )
        return 0
    print(f"Matriz de convergencia con problemas: {len(result['invalid'])} hallazgo(s).")
    if result["missing"]:
        print(f"  - RF sin fila: {', '.join(result['missing'])}")
    for problem in result["invalid"]:
        print(f"  - {problem}")
    return 1


def _parse_segment_options(values):
    """Parse repeatable ``--segment field=value`` options (bank segment filters)."""
    segments = {}
    for raw in values or []:
        if not isinstance(raw, str) or "=" not in raw:
            raise ValueError(
                "cada --segment debe tener la forma campo=valor "
                f"(campos: {', '.join(evaluate.SEGMENT_FIELDS)})"
            )
        key, _separator, value = raw.partition("=")
        key = key.strip()
        value = value.strip()
        if key not in evaluate.SEGMENT_FIELDS:
            raise ValueError(
                f"segmento no permitido: {key or '(vacío)'} "
                f"(usa {', '.join(evaluate.SEGMENT_FIELDS)})"
            )
        if not value:
            raise ValueError(f"segmento {key} inválido: el valor no puede estar vacío")
        segments[key] = value
    return segments


def _format_segment_metrics(segment_metrics):
    lines = []
    for field in ("language", "role", "seniority", "style"):
        buckets = segment_metrics.get(field) or {}
        parts = []
        for label in sorted(buckets):
            entry = buckets[label]
            metric_parts = []
            for name in sorted(entry["metrics"]):
                stats = entry["metrics"][name]
                metric_parts.append(
                    f"{name}={stats['value']:.6f} "
                    f"[{stats['ci_low']:.6f},{stats['ci_high']:.6f}]"
                )
            parts.append(f"{label}(n={entry['n']}): " + ", ".join(metric_parts))
        lines.append(f"Segmento {field}: " + ("; ".join(parts) if parts else "sin datos"))
    return lines


def _eval(args):
    def impossible(message):
        print(f"Evaluación imposible: {message}", file=sys.stderr)
        return 2

    try:
        segment_filters = _parse_segment_options(getattr(args, "segment", None))
    except ValueError as exc:
        return impossible(str(exc))
    try:
        contract_config = contract.load_config(contract.PACKAGE_DIR)
    except (OSError, ValueError) as exc:
        return impossible(f"no se pudo leer la configuración del contrato: {exc}")
    contract_errors = contract.validate_config(contract_config)
    if contract_errors:
        print(
            "Evaluación imposible: configuración del contrato inválida "
            f"({len(contract_errors)} hallazgo(s)).",
            file=sys.stderr,
        )
        for error in contract_errors:
            print(f"  - {error}", file=sys.stderr)
        return 2
    thresholds = None
    try:
        if args.thresholds:
            thresholds, _ = _read_json_object(args.thresholds)
            threshold_errors = evaluate.validate_thresholds_config(
                thresholds, Path(args.thresholds).name
            )
            if threshold_errors:
                print(
                    "Evaluación imposible: umbrales inválidos "
                    f"({len(threshold_errors)} hallazgo(s)).",
                    file=sys.stderr,
                )
                for error in threshold_errors:
                    print(f"  - {error}", file=sys.stderr)
                return 2
    except (OSError, ValueError) as exc:
        return impossible(f"no se pudieron cargar los umbrales: {exc}")
    try:
        retrieval_config = None
        if getattr(args, "retrieval_config", None):
            retrieval_config, _ = _read_json_object(args.retrieval_config)
            retrieval_errors = retrieval.validate_retrieval_config(
                retrieval_config, Path(args.retrieval_config).name
            )
            if retrieval_errors:
                print(
                    "Evaluación imposible: config de retrieval inválida "
                    f"({len(retrieval_errors)} hallazgo(s)).",
                    file=sys.stderr,
                )
                for error in retrieval_errors:
                    print(f"  - {error}", file=sys.stderr)
                return 2
        rerank_config = None
        if getattr(args, "rerank_config", None):
            rerank_config, _ = _read_json_object(args.rerank_config)
            rerank_errors = ranking.validate_rerank_config(
                rerank_config, Path(args.rerank_config).name
            )
            if rerank_errors:
                print(
                    "Evaluación imposible: config de rerank inválida "
                    f"({len(rerank_errors)} hallazgo(s)).",
                    file=sys.stderr,
                )
                for error in rerank_errors:
                    print(f"  - {error}", file=sys.stderr)
                return 2
    except (OSError, ValueError) as exc:
        return impossible(f"no se pudieron cargar las configs de evaluación: {exc}")
    try:
        bank = evaluate.load_bank(args.bank)
    except (OSError, ValueError) as exc:
        return impossible(str(exc))
    try:
        artifact, raw_bytes = _read_json_object(args.artifact)
    except (OSError, ValueError) as exc:
        return impossible(f"no se pudo leer el artefacto: {exc}")
    artifact_errors = contract.validate_artifact(
        artifact, contract_config, raw_bytes=raw_bytes, today=None
    )
    if artifact_errors:
        print(
            "Evaluación imposible: artefacto inválido contra el contrato "
            f"({len(artifact_errors)} hallazgo(s)).",
            file=sys.stderr,
        )
        for error in artifact_errors:
            print(f"  - {error}", file=sys.stderr)
        return 2
    if thresholds is None:
        artifact_thresholds = artifact.get("thresholds_version")
        if artifact_thresholds in evaluate.THRESHOLDS_VERSIONS:
            thresholds = evaluate.get_thresholds_config(artifact_thresholds)
        else:
            thresholds = evaluate.get_default_thresholds_config()
    try:
        artifact_taxonomy = artifact.get("taxonomy_version")
        if artifact_taxonomy in taxonomy.SUPPORTED_TAXONOMY_VERSIONS:
            loaded_taxonomy = taxonomy.load_taxonomy(
                taxonomy_version=artifact_taxonomy
            )
        else:
            loaded_taxonomy = taxonomy.load_taxonomy()
    except (OSError, ValueError) as exc:
        return impossible(f"no se pudo cargar la taxonomía: {exc}")
    try:
        outcome = evaluate.evaluate_bank(
            bank,
            artifact,
            loaded_taxonomy,
            thresholds,
            splits=getattr(args, "split", None) or None,
            segments=segment_filters or None,
            diagnostics=bool(getattr(args, "diagnostics", False)),
            retrieval_config=retrieval_config,
            rerank_config=rerank_config,
        )
    except (ValueError, TypeError) as exc:
        return impossible(str(exc))
    report = outcome.report
    report_errors = schema.validate_eval_report(report)
    if report_errors:
        return impossible(
            "el informe de evaluación no cumple el esquema: " + "; ".join(report_errors)
        )
    if args.report:
        try:
            rendered = (
                json.dumps(
                    report, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False
                )
                + "\n"
            )
            Path(args.report).write_text(rendered, encoding="utf-8", newline="\n")
        except (OSError, ValueError) as exc:
            return impossible(f"no se pudo escribir el informe: {exc}")
    details = outcome.details
    metrics_text = ", ".join(
        f"{key}={value}" for key, value in sorted(report["metrics"].items())
    )
    header = (
        f"model_version={report['model_version']}, data_date={report['data_date']}, "
        f"bank_version={report['bank_version']}, "
        f"thresholds_version={report['thresholds_version']}, "
        f"evaluation_version={report.get('evaluation_version', 'eval_v1')}"
    )
    if report["passed"]:
        print(
            f"Evaluación válida: {header}; {details['retrieval_queries']} consultas de "
            f"recuperación ({details['signal_queries']} de banco + "
            f"{details['holdout_queries']} holdout), {details['cases_total']} casos de "
            "abstención; umbrales cumplidos."
        )
    else:
        print(
            f"Evaluación válida: {header}; umbrales no cumplidos "
            f"({len(report['failures'])} fallo(s))."
        )
        for failure in report["failures"]:
            print(f"  - {failure}")
    print(f"Métricas: {metrics_text}")
    selection_parts = []
    if getattr(args, "split", None):
        selection_parts.append("splits=" + ",".join(details["splits"]["selected"]))
    if segment_filters:
        selection_parts.append(
            "segmentos="
            + ",".join(f"{key}={value}" for key, value in sorted(segment_filters.items()))
        )
    if selection_parts:
        print("Selección: " + "; ".join(selection_parts))
    holdout = report.get("holdout_metrics")
    if isinstance(holdout, dict):
        print(
            "Holdout sin fuga (leave-one-out): "
            f"consultas={holdout['queries']}/{holdout['queries_total']}, "
            f"descartadas_sin_relevantes={holdout['queries_skipped_no_relevant']}, "
            f"abstenciones={holdout['abstained_queries']}, "
            f"recall_at_10={holdout['recall_at_10']}, "
            f"precision_at_5={holdout['precision_at_5']}, "
            f"mrr={holdout['mrr']}, ndcg_at_10={holdout['ndcg_at_10']}, "
            f"hidden_skill_recovery_at_5={holdout['hidden_skill_recovery_at_5']}"
        )
    if getattr(args, "diagnostics", False):
        diagnostics = report.get("diagnostics") or details["diagnostics"]
        failure_text = ", ".join(
            f"{reason}={count}"
            for reason, count in diagnostics["failure_counts"].items()
        )
        print(
            f"Diagnóstico: consultas={diagnostics['queries_total']}, "
            f"banco={diagnostics['bank_queries']}, "
            f"holdout={diagnostics['holdout_queries']}, "
            f"fallidas={diagnostics['failed_queries']}"
            + (f"; motivos={failure_text}" if failure_text else "")
        )
        for line in _format_segment_metrics(report.get("segment_metrics") or {}):
            print(line)
        for record in diagnostics["queries"]:
            reason = record.get("failure_reason")
            if reason is None:
                continue
            print(
                f"  fallo {record['query_id']}: {reason} "
                f"(split={record['split']}, "
                f"primera_relevante={record['first_relevant_rank']}, "
                f"relevantes={record['relevant_total']}, "
                f"cobertura={record['query_skill_coverage']['rate']})"
            )
    if args.require_thresholds and not report["passed"]:
        return 1
    return 0


def _calibrate(args):
    """Run the offline calibration harness and emit its canonical report."""

    def impossible(message):
        print(f"Calibración imposible: {message}", file=sys.stderr)
        return 2

    base = Path(args.config_dir) if args.config_dir else contract.PACKAGE_DIR
    if (base / contract.CONFIG_FILENAME).is_file():
        config_directory = base
    else:
        config_directory = base / "config"
    try:
        report = evaluate.calibrate(
            config_dir=config_directory,
            corpus_dir=getattr(args, "corpus", None),
            bank_dir=getattr(args, "bank", None),
            grid_path=getattr(args, "grid", None),
            data_date=getattr(args, "data_date", None),
        )
        payload = evaluate.calibration_report_bytes(report)
    except (OSError, ValueError, TypeError) as exc:
        return impossible(str(exc))
    selection = report["selection"]
    excluded = ", ".join(
        f"{split}={count}" for split, count in sorted(report["bank_cases_excluded"].items())
    )
    summary = (
        f"Calibración válida: grid={report['grid_version']}, "
        f"candidatos={len(report['candidates'])}, "
        f"splits={'+'.join(report['splits_used'])}, "
        f"test_medido={str(report['test_split_measured']).lower()}"
        + (f", excluidos={excluded}" if excluded else "")
        + "; "
        f"seleccionado={selection['selected_candidate']} "
        f"(baseline={str(selection['selected_is_baseline']).lower()}, "
        f"motivo={selection['reason']})."
    )
    if args.output:
        try:
            output_path = Path(args.output)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_bytes(payload)
        except OSError as exc:
            return impossible(f"no se pudo escribir el informe: {exc}")
        print(summary)
        return 0
    print(summary, file=sys.stderr)
    sys.stdout.write(payload.decode("utf-8") + "\n")
    return 0


def _match_impossible(message):
    print(f"Recomendación imposible: {message}", file=sys.stderr)
    return 2


def _read_cv_text(cv_path):
    """Read a CV path in memory and return its text (never persisted/logged)."""
    try:
        data = Path(cv_path).read_bytes()
    except OSError:
        raise ValueError(
            "no se pudo leer el CV (ruta no encontrada o sin permiso)"
        ) from None
    if not data:
        raise ValueError("el CV está vacío")
    suffix = Path(cv_path).suffix.lower()
    is_pdf = suffix == ".pdf" or (
        suffix != ".txt" and pdf_extract.looks_like_pdf(data)
    )
    if is_pdf:
        text = pdf_extract.extract_pdf_text(data)
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise ValueError("el CV no está en UTF-8 válido") from None
    if not text.strip():
        raise ValueError("el CV no contiene texto utilizable")
    return text


def _read_apply_urls(path):
    payload, _raw = _read_json_object(path)
    mapping = {}
    for key, value in payload.items():
        if not isinstance(key, str) or not key.strip():
            raise ValueError("las claves deben ser job_id no vacíos")
        if not isinstance(value, str) or not value.strip():
            raise ValueError("los enlaces deben ser texto no vacío")
        if "\n" in value or "\r" in value:
            raise ValueError("los enlaces no pueden tener saltos de línea")
        mapping[key] = value.strip()
    return mapping


def _format_value(value):
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return json.dumps(value, ensure_ascii=False, allow_nan=False)
    return str(value)


def _format_match_report(payload):
    lines = [
        "Informe cv-match",
        (
            f"model_version={payload['model_version']}; "
            f"data_date={payload['data_date']}; "
            f"report_version={payload['report_version']}; "
            f"top_k={payload['top_k']}; "
            f"ranking_version={_format_value(payload.get('ranking_version'))}; "
            f"retrieval_version={payload['retrieval_version']}; "
            f"rerank_version={payload['rerank_version']}; "
            f"salary_version={payload['salary_version']}"
        ),
        (
            f"estado: {'abstención' if payload['abstained'] else 'recomendaciones'}; "
            f"recomendaciones={len(payload['recommendations'])}; "
            f"motivo={_format_value(payload.get('reason'))}"
        ),
    ]
    spans = payload.get("skill_spans") or []
    if spans:
        reference_text = "; ".join(
            f"{item['skill']}@cv[{item['start']}:{item['end']}]" for item in spans
        )
        lines.append(f"skills del CV (referencias): {reference_text}")
    else:
        lines.append("skills del CV (referencias): ninguna")
    if payload["abstained"]:
        lines.append(f"Abstención: {_format_value(payload.get('reason'))}")
        return "\n".join(lines)
    for item in payload["recommendations"]:
        lines.append(
            f"#{item['rank']} job_id={item['job_id']} score={_format_value(item['score'])}"
        )
        matched_parts = []
        for entry in item.get("matched_skills") or []:
            detail = [entry.get("offer_field", "—")]
            reference = entry.get("cv_evidence_redacted")
            if reference:
                detail.append(reference)
            matched_parts.append(f"{entry['skill']} ({', '.join(detail)})")
        lines.append(
            "  skills coincidentes: "
            + ("; ".join(matched_parts) if matched_parts else "ninguna")
        )
        missing = item.get("missing_skills") or []
        lines.append(
            "  skills ausentes: " + ("; ".join(missing) if missing else "ninguna")
        )
        breakdown = item.get("score_breakdown") or {}
        lines.append(
            "  desglose: "
            + "; ".join(
                f"{key}={_format_value(value)}"
                for key, value in sorted(breakdown.items())
            )
        )
        salary = item.get("salary_range")
        if salary is None:
            lines.append("  salario: no disponible")
        elif salary.get("status") == "ok":
            lines.append(
                f"  salario: {_format_value(salary['min_eur'])}-"
                f"{_format_value(salary['max_eur'])} EUR "
                f"(mediana={_format_value(salary['median_eur'])}, "
                f"n={salary['n']}, cobertura={_format_value(salary['coverage'])})"
            )
        else:
            lines.append(
                "  salario: abstención "
                f"(motivo={_format_value(salary.get('reason'))}, n={salary['n']}, "
                f"cobertura={_format_value(salary['coverage'])})"
            )
        lines.append(
            f"  enlace: {item.get('apply_url') or 'no disponible'}"
        )
    return "\n".join(lines)


def _match(args):
    cv_path = args.cv_option if getattr(args, "cv_option", None) else getattr(
        args, "cv_path", None
    )
    if not cv_path:
        return _match_impossible("falta la ruta del CV (--cv)")
    if args.top_k is not None and (
        args.top_k < 1 or args.top_k > MATCH_TOP_K_MAX
    ):
        return _match_impossible(
            f"--top-k debe estar entre 1 y {MATCH_TOP_K_MAX}"
        )
    explain_llm = bool(getattr(args, "explain_llm", False))
    llm_module = None
    llm_transport = None
    llm_ledger_path = None
    if explain_llm:
        from cv_recommender import llm_explain as llm_module

        try:
            llm_transport = llm_module.resolve_transport()
            llm_ledger_path = llm_module.resolve_ledger_path()
        except llm_module.LlmError as exc:
            return _match_impossible(f"explicación LLM: {exc}")
    try:
        contract_config = contract.load_config(contract.PACKAGE_DIR)
    except (OSError, ValueError) as exc:
        return _match_impossible(
            f"no se pudo leer la configuración del contrato: {exc}"
        )
    contract_errors = contract.validate_config(contract_config)
    if contract_errors:
        print(
            "Recomendación imposible: configuración del contrato inválida "
            f"({len(contract_errors)} hallazgo(s)).",
            file=sys.stderr,
        )
        for error in contract_errors:
            print(f"  - {error}", file=sys.stderr)
        return 2
    try:
        cv_text = _read_cv_text(cv_path)
    except (OSError, ValueError) as exc:
        return _match_impossible(str(exc))
    redacted_text = extract.redact_pii(cv_text)
    del cv_text
    try:
        artifact, raw_bytes = _read_json_object(args.artifact)
    except (OSError, ValueError) as exc:
        return _match_impossible(f"no se pudo leer el artefacto: {exc}")
    artifact_errors = contract.validate_artifact(
        artifact, contract_config, raw_bytes=raw_bytes, today=None
    )
    if artifact_errors:
        print(
            "Artefacto inválido contra el contrato "
            f"({len(artifact_errors)} hallazgo(s)).",
            file=sys.stderr,
        )
        for error in artifact_errors:
            print(f"  - {error}", file=sys.stderr)
        return 1
    apply_urls = None
    if args.apply_urls:
        try:
            apply_urls = _read_apply_urls(args.apply_urls)
        except (OSError, ValueError) as exc:
            return _match_impossible(f"mapa de enlaces inválido: {exc}")
    try:
        artifact_taxonomy = artifact.get("taxonomy_version")
        if artifact_taxonomy in taxonomy.SUPPORTED_TAXONOMY_VERSIONS:
            loaded_taxonomy = taxonomy.load_taxonomy(
                taxonomy_version=artifact_taxonomy
            )
        else:
            loaded_taxonomy = taxonomy.load_taxonomy()
    except (OSError, ValueError) as exc:
        return _match_impossible(f"no se pudo cargar la taxonomía: {exc}")
    try:
        extraction = extract.extract_cv(redacted_text, loaded_taxonomy)
        query = extraction.to_cv_query()
        del redacted_text
        query_errors = schema.validate_cv_query(query)
        if query_errors:
            return _match_impossible("consulta de CV inválida")
        payload = report.build_report(
            artifact,
            query,
            top_k=args.top_k,
            backend="pure",
            apply_urls=apply_urls,
        )
    except report.ReportError as exc:
        return _match_impossible(str(exc))
    except (TypeError, ValueError):
        return _match_impossible("no se pudo construir el informe")
    explanation = None
    if explain_llm:
        try:
            explanation = llm_module.explain_report(
                payload,
                query,
                artifact=artifact,
                transport=llm_transport,
                ledger_path=llm_ledger_path,
            )
        except llm_module.LlmError as exc:
            return _match_impossible(f"explicación LLM: {exc}")
    if args.json:
        if explanation is not None:
            payload = dict(payload)
            payload["explanation"] = explanation
            payload["explanation_version"] = llm_module.EXPLANATION_VERSION
        print(report.report_to_json(payload))
    else:
        print(_format_match_report(payload))
        if explanation is not None:
            print(llm_module.format_explanation_text(explanation))
    if explanation is not None:
        warning = llm_module.ledger_warning_text(explanation)
        if warning:
            print(warning, file=sys.stderr)
    return 0


def _model_info(args):
    def impossible(message):
        print(f"Información de modelo imposible: {message}", file=sys.stderr)
        return 2

    try:
        contract_config = contract.load_config(contract.PACKAGE_DIR)
    except (OSError, ValueError) as exc:
        return impossible(f"no se pudo leer la configuración del contrato: {exc}")
    config_errors = contract.validate_config(contract_config)
    if config_errors:
        print(
            "Información de modelo imposible: configuración del contrato inválida "
            f"({len(config_errors)} hallazgo(s)).",
            file=sys.stderr,
        )
        for error in config_errors:
            print(f"  - {error}", file=sys.stderr)
        return 2
    try:
        artifact, raw_bytes = _read_json_object(args.artifact)
    except (OSError, ValueError) as exc:
        return impossible(f"no se pudo leer el artefacto: {exc}")
    meta = None
    if args.meta:
        try:
            meta, _meta_raw = _read_json_object(args.meta)
        except (OSError, ValueError) as exc:
            return impossible(f"no se pudo leer meta.json: {exc}")
    if meta is not None:
        errors = contract.validate_pair(
            artifact, meta, raw_bytes, contract_config, today=None
        )
    else:
        errors = contract.validate_artifact(
            artifact, contract_config, raw_bytes=raw_bytes, today=None
        )
    if errors:
        print(
            f"Modelo inválido contra el contrato ({len(errors)} hallazgo(s)).",
            file=sys.stderr,
        )
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        return 1
    model = artifact.get("model") if isinstance(artifact.get("model"), dict) else {}
    skill_vocab = model.get("skill_vocab")
    role_vocab = model.get("role_vocab")
    offer_index = model.get("offer_index")
    info = {
        "model_version": artifact["model_version"],
        "data_date": artifact["data_date"],
        "gate_status": artifact["gate_status"],
        "taxonomy_version": artifact["taxonomy_version"],
        "ranking_version": artifact["ranking_version"],
        "thresholds_version": artifact["thresholds_version"],
        "embedding_dim": artifact["embedding_dim"],
        "seed": artifact["seed"],
        "git_commit": artifact["git_commit"],
        "trained_at": artifact["trained_at"],
        "content_sha256": artifact["content_sha256"],
        "skill_vocab_size": len(skill_vocab) if isinstance(skill_vocab, list) else 0,
        "role_vocab_size": len(role_vocab) if isinstance(role_vocab, list) else 0,
        "offers_indexed": len(offer_index) if isinstance(offer_index, list) else None,
        "meta_validated": meta is not None,
    }
    if args.json:
        print(contract.canonical_json_bytes(info).decode("utf-8"))
    else:
        print("Información del modelo:")
        for key in sorted(info):
            print(f"  {key}={_format_value(info[key])}")
    return 0


def _rollback(args):
    try:
        config = contract.load_config(args.config_dir)
    except (OSError, ValueError) as exc:
        print(
            "Rollback imposible: no se pudo leer la configuración "
            f"({type(exc).__name__}).",
            file=sys.stderr,
        )
        return 2
    config_errors = contract.validate_config(config)
    if config_errors:
        print(
            "Rollback imposible: configuración del contrato inválida "
            f"({len(config_errors)} hallazgo(s)).",
            file=sys.stderr,
        )
        for error in config_errors:
            print(f"  - {error}", file=sys.stderr)
        return 2
    try:
        publish.versioned_artifact_path(config, args.version)
        publish.normalize_export_prefix(args.export_prefix)
        storage = publish.FileSystemPublicationStorage(args.storage_root)
    except publish.PublishError as exc:
        print(f"Rollback imposible: {exc}", file=sys.stderr)
        return 2
    try:
        outcome = publish.rollback_to_version(
            args.version,
            storage=storage,
            config=config,
            export_prefix=args.export_prefix,
            alias_setter=None,
        )
    except publish.PublishError as exc:
        print(f"Rollback rechazado: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(
            f"Rollback rechazado: error interno ({type(exc).__name__})", file=sys.stderr
        )
        return 1
    if args.json:
        print(
            json.dumps(
                outcome.to_dict(),
                sort_keys=True,
                ensure_ascii=False,
                allow_nan=False,
            )
        )
        return 0
    print(
        "Rollback completado: "
        f"versión={outcome.model_version}, data_date={outcome.data_date}, "
        f"content_sha256={outcome.content_sha256}; "
        f"copia pública actualizada={'sí' if outcome.public_updated else 'no'}, "
        f"latest actualizado={'sí' if outcome.latest_updated else 'no'} "
        f"(repuesto={'sí' if outcome.latest_recreated else 'no'}), "
        f"versión previa en latest={outcome.previous_version or 'ninguna'}; "
        "alias champion=omitido (solo disponible en el clúster)."
    )
    return 0


def build_parser():
    parser = argparse.ArgumentParser(
        description="Contrato de artefacto y convergencia del recomendador de CVs (offline)."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    validate_parser = subparsers.add_parser(
        "validate", help="valida la configuración y los artefactos del recomendador"
    )
    validate_parser.add_argument(
        "--config-dir",
        required=True,
        help="directorio del paquete con config/contract_v1.json",
    )
    validate_parser.add_argument("--artifact", help="recommender.json a validar")
    validate_parser.add_argument("--meta", help="meta.json del artefacto (junto con --artifact)")
    validate_parser.set_defaults(func=_validate)

    convergence_parser = subparsers.add_parser(
        "convergence", help="comprueba la matriz RF -> comando -> evidencia -> estado"
    )
    convergence_parser.add_argument(
        "--check", required=True, metavar="MATRIZ", help="convergence.md"
    )
    convergence_parser.add_argument(
        "--require-green",
        action="store_true",
        help="exige Verde o Desviación aprobada en todas las filas",
    )
    convergence_parser.add_argument(
        "--config-dir",
        help="directorio con config/contract_v1.json para los RF requeridos",
    )
    convergence_parser.set_defaults(func=_convergence)

    calibrate_parser = subparsers.add_parser(
        "calibrate",
        help=(
            "calibra retrieval/ranking/embeddings offline con la rejilla "
            "pre-registrada (solo calibración/validación, nunca test)"
        ),
    )
    calibrate_parser.add_argument(
        "--config-dir",
        default=str(contract.PACKAGE_DIR),
        help="directorio del paquete (con config/ y fixtures/)",
    )
    calibrate_parser.add_argument(
        "--corpus",
        help="directorio del corpus real (profiles.jsonl y manifest.json)",
    )
    calibrate_parser.add_argument(
        "--bank",
        help="directorio del banco sintético (por defecto fixtures/synthetic_cvs_v2)",
    )
    calibrate_parser.add_argument(
        "--grid",
        help=(
            "JSON de la rejilla pre-registrada (por defecto "
            "config/calibration_grid_v2b.json, la rejilla de la selección persistida; "
            "la ronda 1 se reproduce con --grid config/calibration_grid_v2.json)"
        ),
    )
    calibrate_parser.add_argument(
        "--output", help="ruta del informe canónico JSON de calibración"
    )
    calibrate_parser.add_argument(
        "--data-date",
        help="fecha de datos YYYY-MM-DD si el corpus no declara manifest",
    )
    calibrate_parser.set_defaults(func=_calibrate)

    eval_parser = subparsers.add_parser(
        "eval",
        help="evalúa el recomendador offline contra el banco sintético y los umbrales",
    )
    eval_parser.add_argument(
        "--bank",
        required=True,
        help="directorio del banco sintético (manifest.json y CV listados)",
    )
    eval_parser.add_argument("--artifact", required=True, help="recommender.json a evaluar")
    eval_parser.add_argument(
        "--thresholds",
        help=(
            "JSON de umbrales (por defecto la versión declarada por el artefacto; "
            "si no, thresholds_v2.json del paquete)"
        ),
    )
    eval_parser.add_argument(
        "--require-thresholds",
        action="store_true",
        help="sale con código 1 si no se cumplen los umbrales",
    )
    eval_parser.add_argument(
        "--report", help="ruta donde escribir el informe de evaluación JSON"
    )
    eval_parser.add_argument(
        "--split",
        action="append",
        metavar="SPLIT",
        help=(
            "split del banco a evaluar (calibration, validation o test; "
            "repetible; por defecto los eval_splits del banco, "
            "calibration + validation; test solo explícito)"
        ),
    )
    eval_parser.add_argument(
        "--segment",
        action="append",
        metavar="CAMPO=VALOR",
        help=(
            "filtra los casos del banco por segmento (language, role, seniority, "
            "style, country o kind; repetible)"
        ),
    )
    eval_parser.add_argument(
        "--diagnostics",
        action="store_true",
        help=(
            "añade diagnóstico por consulta, métricas por segmento con intervalo "
            "bootstrap y resumen de fallos al informe"
        ),
    )
    eval_parser.add_argument(
        "--retrieval-config",
        help=(
            "JSON de config de retrieval (por defecto la versión emparejada con "
            "ranking_version del artefacto: retrieval_v2 para ranking_v2)"
        ),
    )
    eval_parser.add_argument(
        "--rerank-config",
        help=(
            "JSON de config de rerank (por defecto la versión emparejada con "
            "ranking_version del artefacto: rerank_v2 para ranking_v2)"
        ),
    )
    eval_parser.set_defaults(func=_eval)

    match_parser = subparsers.add_parser(
        "match",
        help=(
            "recomienda ofertas para un CV local de texto o PDF "
            "(determinista y sin red salvo --explain-llm explícito)"
        ),
    )
    match_parser.add_argument(
        "cv_path",
        nargs="?",
        help="ruta local del CV en texto o PDF (alternativa a --cv)",
    )
    match_parser.add_argument(
        "--cv", dest="cv_option", help="ruta local del CV en texto o PDF"
    )
    match_parser.add_argument(
        "--artifact", required=True, help="recommender.json que cumple el contrato"
    )
    match_parser.add_argument(
        "--apply-urls",
        help="JSON opcional con el mapa job_id -> URL de aplicación",
    )
    match_parser.add_argument(
        "--top-k",
        type=int,
        help="número de recomendaciones (por defecto top_k del rerank del artefacto = 5)",
    )
    match_parser.add_argument(
        "--json",
        action="store_true",
        help="emite el informe como JSON canónico determinista",
    )
    match_parser.add_argument(
        "--explain-llm",
        action="store_true",
        help="añade una explicación opcional con LLM gobernado (desactivada por defecto)",
    )
    match_parser.set_defaults(func=_match)

    model_parser = subparsers.add_parser(
        "model", help="consulta los metadatos del artefacto del recomendador"
    )
    model_subparsers = model_parser.add_subparsers(
        dest="model_command", required=True
    )
    model_info_parser = model_subparsers.add_parser(
        "info", help="muestra versión, fecha y resumen del artefacto"
    )
    model_info_parser.add_argument(
        "--artifact", required=True, help="recommender.json que cumple el contrato"
    )
    model_info_parser.add_argument(
        "--meta", help="meta.json opcional para validar el par artefacto/meta"
    )
    model_info_parser.add_argument(
        "--json", action="store_true", help="emite la información como JSON canónico"
    )
    model_info_parser.set_defaults(func=_model_info)

    rollback_parser = subparsers.add_parser(
        "rollback",
        help="republica una versión versionada como campeón (copia pública y latest)",
    )
    rollback_parser.add_argument(
        "--version", required=True, help="versión vYYYYMMDD-xxxxxxxx a restaurar"
    )
    rollback_parser.add_argument(
        "--storage-root",
        required=True,
        help="directorio raíz del almacén local con gold/recommender_model y export",
    )
    rollback_parser.add_argument(
        "--config-dir",
        required=True,
        help="directorio del paquete con config/contract_v1.json",
    )
    rollback_parser.add_argument(
        "--export-prefix",
        required=True,
        help="prefijo relativo de la copia pública (p. ej. gold/web_export_dev)",
    )
    rollback_parser.add_argument(
        "--json",
        action="store_true",
        help="emite el resultado del rollback como JSON",
    )
    rollback_parser.set_defaults(func=_rollback)
    return parser


def _configure_utf8_streams():
    """Force UTF-8 output so redirected streams never emit locale-encoded bytes."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="backslashreplace")
        except (AttributeError, OSError, ValueError):
            pass


def main(argv=None):
    _configure_utf8_streams()
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
