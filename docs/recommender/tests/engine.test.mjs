/**
 * Offline Node tests for the public recommender engine (spec 017, T-11).
 *
 * Run from the repository root:
 *   node --test docs/recommender/tests/engine.test.mjs
 *
 * Standard library only (`node:test`, `node:assert/strict`, `node:fs`,
 * `node:crypto`, `node:url`). No network. Uses the golden fixtures generated
 * by the Python core and the vendored pdf.js legacy build.
 */
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import crypto from "node:crypto";
import { fileURLToPath } from "node:url";

import {
  buildReport,
  createRecommender,
  estimateSalaryRange,
  pyRound,
  resolveEngineConfigs,
  retrieve,
  validateArtifactBasics,
} from "../engine.js";
import { ENGINE_CONFIG, configsForRankingVersion } from "../engine_config.js";
import {
  buildTaxonomy,
  extractCv,
  extractionToCvQuery,
  extractionToDict,
  redactPii,
} from "../text.js";
import { extractPdfText, looksLikePdf, PdfExtractError } from "../pdf_text.js";
import { parseParquet, ParquetError } from "../parquet.js";
import {
  DATA_URLS,
  loadArtifact,
  loadExportMeta,
  loadPresentation,
} from "../data.js";

const HERE = fileURLToPath(new URL(".", import.meta.url));
const REPO_ROOT = fileURLToPath(new URL("../../../", import.meta.url));
const FIXTURES = `${REPO_ROOT}databricks_notebooks/cv_recommender/fixtures/`;
const CONFIG_DIR = `${REPO_ROOT}databricks_notebooks/cv_recommender/config/`;
const GOLDEN_DIR = `${FIXTURES}site_golden/`;
const BANK_DIR = `${FIXTURES}synthetic_cvs/`;
const BANK_V2_DIR = `${FIXTURES}synthetic_cvs_v2/`;

const golden = JSON.parse(fs.readFileSync(`${GOLDEN_DIR}golden.json`, "utf8"));
const artifact = JSON.parse(fs.readFileSync(`${BANK_DIR}artifact_fixture.json`, "utf8"));
const applyUrls = JSON.parse(fs.readFileSync(`${BANK_DIR}apply_urls_fixture.json`, "utf8"));
const piiText = fs.readFileSync(`${GOLDEN_DIR}pii_sample.txt`, "utf8");
const recommender = createRecommender(artifact);

function sha256(text) {
  return crypto.createHash("sha256").update(text, "utf8").digest("hex");
}

function normalizeReport(payload) {
  return {
    report_version: payload.report_version,
    model_version: payload.model_version,
    data_date: payload.data_date,
    ranking_version: payload.ranking_version ?? null,
    retrieval_version: payload.retrieval_version,
    rerank_version: payload.rerank_version,
    salary_version: payload.salary_version,
    top_k: payload.top_k,
    abstained: payload.abstained,
    reason: payload.reason,
    recommendations: payload.recommendations.map((item) => ({
      rank: item.rank,
      job_id: item.job_id,
      score: item.score,
      score_breakdown: item.score_breakdown,
      matched_skills: item.matched_skills.map((entry) => ({
        skill: entry.skill,
        offer_field: entry.offer_field,
      })),
      missing_skills: item.missing_skills,
      salary_range: item.salary_range,
      apply_url: item.apply_url,
      model_version: item.model_version,
      data_date: item.data_date,
    })),
    skill_names: Array.from(new Set(payload.skill_spans.map((span) => span.skill))).sort(),
  };
}

function normalizeExtraction(payload) {
  return {
    language: payload.language,
    skills: payload.skills.map((item) => item.skill).sort(),
    unknown_rate: payload.unknown_rate,
  };
}

function bankV2Texts() {
  // Only the golden (calibration/validation) ids are decoded from the frozen
  // JSONL; the reserved test split lines are never parsed or used.
  const goldenIds = golden.bank_v2_cases.map((entry) => entry.case_id);
  const lines = fs.readFileSync(`${BANK_V2_DIR}cvs.jsonl`, "utf8")
    .split(/\r?\n/u)
    .filter((line) => line.length > 0);
  const found = new Map();
  for (const line of lines) {
    for (const id of goldenIds) {
      if (line.endsWith(`"id":"${id}"}`)) {
        found.set(id, JSON.parse(line).content);
      }
    }
  }
  return found;
}

test("engine config mirrors the versioned Python configs", () => {
  const files = {
    retrieval_v1: "retrieval_v1.json",
    rerank_v1: "rerank_v1.json",
    salary_v1: "salary_v1.json",
    retrieval_v2: "retrieval_v2.json",
    rerank_v2: "rerank_v2.json",
  };
  for (const [key, filename] of Object.entries(files)) {
    const expected = JSON.parse(fs.readFileSync(`${CONFIG_DIR}${filename}`, "utf8"));
    assert.deepStrictEqual(ENGINE_CONFIG[key], expected, key);
  }
  // Legacy aliases stay on v1 for backwards compatibility.
  assert.deepStrictEqual(ENGINE_CONFIG.retrieval, ENGINE_CONFIG.retrieval_v1);
  assert.deepStrictEqual(ENGINE_CONFIG.rerank, ENGINE_CONFIG.rerank_v1);
  assert.deepStrictEqual(ENGINE_CONFIG.salary, ENGINE_CONFIG.salary_v1);
  // Artifact ranking_version selects the versioned pair (v1 rollback, v2 active).
  assert.deepStrictEqual(configsForRankingVersion("ranking_v1"), {
    retrieval: ENGINE_CONFIG.retrieval_v1,
    rerank: ENGINE_CONFIG.rerank_v1,
    salary: ENGINE_CONFIG.salary_v1,
  });
  assert.deepStrictEqual(configsForRankingVersion("ranking_v2"), {
    retrieval: ENGINE_CONFIG.retrieval_v2,
    rerank: ENGINE_CONFIG.rerank_v2,
    salary: ENGINE_CONFIG.salary_v1,
  });
  assert.equal(configsForRankingVersion("ranking_v3"), null);
  assert.equal(configsForRankingVersion(""), null);
  assert.equal(configsForRankingVersion(undefined), null);
});

test("artifact fixture embeds v2 features and ranking parameters", () => {
  const featuresV2 = JSON.parse(fs.readFileSync(`${CONFIG_DIR}features_v2.json`, "utf8"));
  const rankingV2 = JSON.parse(fs.readFileSync(`${CONFIG_DIR}ranking_v2.json`, "utf8"));
  assert.equal(artifact.ranking_version, "ranking_v2");
  assert.equal(artifact.model.ranking_weights.version, rankingV2.ranking_version);
  assert.equal(artifact.model.ranking_weights.bm25, rankingV2.weights.bm25);
  assert.equal(artifact.model.ranking_weights.vector, rankingV2.weights.vector);
  assert.equal(artifact.model.bm25.k1, featuresV2.bm25.k1);
  assert.equal(artifact.model.bm25.b, featuresV2.bm25.b);
  assert.equal(artifact.embedding_dim, featuresV2.embedding.dim);
  assert.equal(artifact.seed, featuresV2.embedding.seed);
  assert.equal(golden.artifact.sha256, crypto.createHash("sha256")
    .update(fs.readFileSync(`${BANK_DIR}artifact_fixture.json`))
    .digest("hex"));
});

test("taxonomy is derived from the artifact and resolves Go/R case-sensitively", () => {
  const taxonomy = buildTaxonomy(artifact);
  assert.equal(taxonomy.skillNames.length, 95);
  assert.deepStrictEqual(
    taxonomy.caseSensitiveForms.map((item) => item.form).sort(),
    ["Go", "R"],
  );
  const goText = "Built services in Go and R; no go or r aliases accepted.";
  const extraction = extractionToDict(extractCv(redactPii(goText), taxonomy));
  const names = extraction.skills.map((item) => item.skill);
  assert.ok(names.includes("Go"));
  assert.ok(names.includes("R"));
  const lower = extractionToDict(extractCv(redactPii("I like to go home and r svp"), taxonomy));
  assert.ok(!lower.skills.some((item) => item.skill === "Go"));
  assert.ok(!lower.skills.some((item) => item.skill === "R"));
});

test("golden parity for all synthetic text CVs matches the Python core", () => {
  assert.equal(golden.cases.length, 19);
  for (const entry of golden.cases) {
    const text = fs.readFileSync(`${FIXTURES}${entry.source}`, "utf8");
    assert.equal(sha256(text), entry.text_sha256, entry.id);
    assert.equal(sha256(redactPii(text)), entry.redacted_sha256, entry.id);
    const result = recommender.recommend(text, { applyUrls });
    assert.deepStrictEqual(extractionToDict(result.extraction), entry.extraction, entry.id);
    assert.deepStrictEqual(result.report, entry.report, entry.id);
    assert.deepStrictEqual(normalizeExtraction(extractionToDict(result.extraction)), entry.extraction_normalized, entry.id);
    assert.deepStrictEqual(normalizeReport(result.report), entry.report_normalized, entry.id);
  }
});

test("golden parity for the synthetic PII sample and redaction before output", () => {
  const entry = golden.pii_case;
  assert.equal(sha256(piiText), entry.text_sha256);
  assert.equal(sha256(redactPii(piiText)), entry.redacted_sha256);
  const result = recommender.recommend(piiText, { applyUrls });
  assert.deepStrictEqual(extractionToDict(result.extraction), entry.extraction);
  assert.deepStrictEqual(result.report, entry.report);
  const serialized = JSON.stringify({ extraction: extractionToDict(result.extraction), report: result.report });
  for (const marker of [
    "alex.sample@example.invalid",
    "+34 600 000 000",
    "https://example.invalid/profile",
    "12345678Z",
    "Alex Sample",
  ]) {
    assert.ok(!serialized.includes(marker), `salida con PII: ${marker}`);
  }
  // The public report never carries raw CV sentences (the internal
  // extraction evidence snippet is not rendered by the page).
  assert.ok(!JSON.stringify(result.report).includes("UNIQUE-CV-SENTENCE-MARKER"));
  const redacted = redactPii(piiText);
  for (const marker of ["[EMAIL]", "[PHONE]", "[URL]", "[ID]"]) {
    assert.ok(redacted.includes(marker), `marcador ausente: ${marker}`);
  }
  for (const marker of ["alex.sample@example.invalid", "+34 600 000 000", "12345678Z"]) {
    assert.ok(!redacted.includes(marker), `PII sin redactar: ${marker}`);
  }
});

test("golden parity for the no-signal cases yields explicit abstention", () => {
  for (const entry of golden.cases.filter((item) => item.report.abstained)) {
    const text = fs.readFileSync(`${FIXTURES}${entry.source}`, "utf8");
    const result = recommender.recommend(text, { applyUrls });
    assert.equal(result.report.abstained, true, entry.id);
    assert.equal(result.report.recommendations.length, 0, entry.id);
    assert.ok(result.report.reason, entry.id);
    assert.deepStrictEqual(result.report, entry.report, entry.id);
  }
  assert.ok(golden.cases.some((item) => item.report.abstained));
});

test("golden parity for preferences, filters, rrf and non-default topK scenarios", () => {
  const scenarios = golden.scenario_cases;
  assert.equal(scenarios.length, 8);
  const byId = new Map(scenarios.map((item) => [item.id, item]));
  for (const id of [
    "scenario:preferences_location_seniority",
    "scenario:preferences_min_salary",
    "scenario:filters_all",
    "scenario:preferences_filters_override",
    "scenario:filters_abstention",
    "scenario:rrf_top3",
    "scenario:rrf_v2_top3",
    "scenario:top_k_8",
  ]) {
    assert.ok(byId.has(id), id);
  }
  const preferenceKeys = new Set();
  const filterKeys = new Set();
  let sawAbstention = false;
  let sawRrf = false;
  let sawRrfV2 = false;
  for (const entry of scenarios) {
    const text = fs.readFileSync(`${FIXTURES}${entry.source}`, "utf8");
    assert.equal(sha256(text), entry.text_sha256, entry.id);
    assert.equal(sha256(redactPii(text)), entry.redacted_sha256, entry.id);
    const extraction = recommender.extract(text);
    const query = extractionToCvQuery(extraction);
    if (entry.options.preferences !== null) {
      query.preferences = { ...entry.options.preferences };
      Object.keys(entry.options.preferences).forEach((key) => preferenceKeys.add(key));
    }
    if (entry.options.filters !== null) {
      Object.keys(entry.options.filters).forEach((key) => filterKeys.add(key));
    }
    const result = buildReport(artifact, query, {
      applyUrls,
      filters: entry.options.filters ?? undefined,
      topK: entry.options.top_k ?? undefined,
      retrievalConfig: entry.options.retrieval_config ?? undefined,
    });
    assert.deepStrictEqual(result, entry.report, entry.id);
    assert.deepStrictEqual(normalizeReport(result), entry.report_normalized, entry.id);
    if (entry.options.top_k !== null) {
      assert.equal(result.top_k, entry.options.top_k, entry.id);
    }
    if (entry.options.retrieval_config
      && entry.options.retrieval_config.fusion_method === "rrf") {
      sawRrf = true;
      if (entry.options.retrieval_config.retrieval_version === "retrieval_v2") {
        sawRrfV2 = true;
      }
    }
    if (result.abstained) {
      sawAbstention = true;
      assert.equal(result.recommendations.length, 0, entry.id);
    } else {
      assert.equal(result.rerank_version, "rerank_v2", entry.id);
      assert.equal(result.ranking_version, "ranking_v2", entry.id);
    }
  }
  assert.deepStrictEqual(
    Array.from(preferenceKeys).sort(),
    ["country", "min_salary_eur", "seniority", "work_mode"],
  );
  assert.deepStrictEqual(
    Array.from(filterKeys).sort(),
    ["country", "min_salary_eur", "seniority", "work_mode"],
  );
  assert.ok(sawRrf, "falta la rama rrf");
  assert.ok(sawRrfV2, "falta la rama rrf con retrieval_v2");
  assert.ok(sawAbstention, "falta la abstención por filtros");
  assert.equal(byId.get("scenario:filters_abstention").report.reason, "no_candidates");
  assert.equal(byId.get("scenario:rrf_top3").options.top_k, 3);
  assert.equal(byId.get("scenario:rrf_v2_top3").options.top_k, 3);
  assert.equal(byId.get("scenario:top_k_8").options.top_k, 8);
  for (const id of ["scenario:rrf_top3", "scenario:rrf_v2_top3", "scenario:top_k_8"]) {
    const report = byId.get(id).report;
    assert.equal(report.rerank_version, "rerank_v2", id);
    for (const record of report.recommendations) {
      assert.equal(record.score_breakdown.version, "rerank_v2", id);
    }
  }
});

test("golden parity for the varied bank v2 sample uses calibration/validation only", () => {
  const cases = golden.bank_v2_cases;
  assert.equal(cases.length, 13);
  assert.equal(golden.counts.bank_v2_cases, 13);
  const texts = bankV2Texts();
  const manifest = JSON.parse(fs.readFileSync(`${BANK_V2_DIR}manifest.json`, "utf8"));
  const manifestById = new Map(manifest.cases.map((item) => [item.id, item]));
  const languages = new Set();
  const styles = new Set();
  const seniorities = new Set();
  const roles = new Set();
  const kinds = new Set();
  let abstentions = 0;
  for (const entry of cases) {
    assert.equal(entry.kind, "bank_v2", entry.id);
    assert.ok(["calibration", "validation"].includes(entry.split), entry.id);
    assert.notEqual(entry.split, "test", entry.id);
    const meta = manifestById.get(entry.case_id);
    assert.ok(meta, entry.id);
    assert.equal(meta.split, entry.split, entry.id);
    assert.ok(["calibration", "validation"].includes(meta.split), entry.id);
    const text = texts.get(entry.case_id);
    assert.equal(typeof text, "string", entry.id);
    assert.equal(sha256(text), entry.text_sha256, entry.id);
    assert.equal(sha256(redactPii(text)), entry.redacted_sha256, entry.id);
    const result = recommender.recommend(text, { applyUrls });
    assert.deepStrictEqual(extractionToDict(result.extraction), entry.extraction, entry.id);
    assert.deepStrictEqual(result.report, entry.report, entry.id);
    assert.deepStrictEqual(
      normalizeExtraction(extractionToDict(result.extraction)),
      entry.extraction_normalized,
      entry.id,
    );
    assert.deepStrictEqual(normalizeReport(result.report), entry.report_normalized, entry.id);
    assert.equal(result.report.ranking_version, "ranking_v2", entry.id);
    assert.equal(result.report.retrieval_version, "retrieval_v2", entry.id);
    assert.equal(result.report.rerank_version, "rerank_v2", entry.id);
    assert.equal(result.report.abstained, entry.expected_abstention, entry.id);
    if (result.report.abstained) {
      abstentions += 1;
      assert.equal(result.report.recommendations.length, 0, entry.id);
      assert.ok(result.report.reason, entry.id);
    } else {
      assert.ok(result.report.recommendations.length > 0, entry.id);
      for (const record of result.report.recommendations) {
        assert.equal(record.score_breakdown.version, "rerank_v2", entry.id);
      }
    }
    const serialized = JSON.stringify(result.report);
    assert.ok(!serialized.includes("snippet"), entry.id);
    assert.ok(!serialized.includes("description_clean"), entry.id);
    languages.add(entry.language);
    styles.add(entry.style);
    seniorities.add(String(entry.expected_seniority));
    roles.add(String(entry.expected_role));
    kinds.add(entry.expected_kind);
  }
  assert.deepStrictEqual(Array.from(languages).sort(), ["bilingual", "en", "es"]);
  assert.deepStrictEqual(Array.from(styles).sort(), [
    "ats_compact",
    "bullets",
    "career_change",
    "long",
    "mixed",
    "multirole",
    "negations",
    "noisy",
    "prose",
    "short",
  ]);
  assert.deepStrictEqual(Array.from(seniorities).sort(), [
    "Executive",
    "Junior",
    "Mid",
    "Senior",
    "null",
  ]);
  assert.deepStrictEqual(Array.from(roles).sort(), [
    "Analytics Engineer",
    "Data (Other)",
    "Data Analyst & BI",
    "Data Engineer",
    "Data Scientist",
    "Machine Learning & AI",
    "Other",
    "null",
  ]);
  assert.deepStrictEqual(Array.from(kinds).sort(), ["no_signal", "ood", "signal"]);
  assert.ok(abstentions >= 1, "la muestra v2 debe incluir abstención OOD/sin señal");
});

test("ranking_v1 artifact rolls back the engine to v1 configs and matches golden", () => {
  const cases = golden.v1_compat_cases;
  assert.equal(cases.length, 2);
  assert.equal(golden.counts.v1_compat_cases, 2);
  const compatArtifact = JSON.parse(JSON.stringify(artifact));
  compatArtifact.ranking_version = "ranking_v1";
  compatArtifact.model.ranking_weights.version = "ranking_v1";
  const compat = createRecommender(compatArtifact);
  for (const entry of cases) {
    assert.equal(entry.kind, "v1_compat", entry.id);
    assert.deepStrictEqual(entry.artifact_overrides, {
      ranking_version: "ranking_v1",
      "model.ranking_weights.version": "ranking_v1",
    });
    const text = fs.readFileSync(`${FIXTURES}${entry.source}`, "utf8");
    assert.equal(sha256(text), entry.text_sha256, entry.id);
    assert.equal(sha256(redactPii(text)), entry.redacted_sha256, entry.id);
    const result = compat.recommend(text, { applyUrls });
    assert.deepStrictEqual(extractionToDict(result.extraction), entry.extraction, entry.id);
    assert.deepStrictEqual(result.report, entry.report, entry.id);
    assert.equal(result.report.ranking_version, "ranking_v1", entry.id);
    assert.equal(result.report.retrieval_version, "retrieval_v1", entry.id);
    assert.equal(result.report.rerank_version, "rerank_v1", entry.id);
    for (const record of result.report.recommendations) {
      assert.equal(record.score_breakdown.version, "rerank_v1", entry.id);
    }
    const current = recommender.recommend(text, { applyUrls });
    assert.deepStrictEqual(extractionToDict(current.extraction), entry.extraction, entry.id);
    assert.equal(current.report.ranking_version, "ranking_v2", entry.id);
    assert.equal(current.report.rerank_version, "rerank_v2", entry.id);
    assert.deepStrictEqual(
      result.report.recommendations.map((item) => item.job_id),
      current.report.recommendations.map((item) => item.job_id),
      `${entry.id}: el orden de job_id en v1 y v2 debe coincidir`,
    );
    if (!result.report.abstained) {
      assert.ok(
        result.report.recommendations.some(
          (item, index) => item.score !== current.report.recommendations[index]?.score,
        ),
        `${entry.id}: rerank_v2 debe cambiar alguna puntuación`,
      );
    }
  }
  // Selection: full artifact follows ranking_version; bare model keeps v1.
  assert.strictEqual(resolveEngineConfigs(artifact).rerank, ENGINE_CONFIG.rerank_v2);
  assert.strictEqual(resolveEngineConfigs(compatArtifact).rerank, ENGINE_CONFIG.rerank_v1);
  assert.strictEqual(resolveEngineConfigs(artifact.model).rerank, ENGINE_CONFIG.rerank_v1);
  assert.strictEqual(
    resolveEngineConfigs(artifact.model, { rankingVersion: "ranking_v2" }).rerank,
    ENGINE_CONFIG.rerank_v2,
  );
});

test("engine rejects unsupported ranking versions and optional idf weighting", () => {
  const bad = JSON.parse(JSON.stringify(artifact));
  bad.ranking_version = "ranking_v9";
  assert.throws(() => validateArtifactBasics(bad), /ranking_version no soportada/u);
  assert.throws(() => resolveEngineConfigs(bad), /ranking_version no soportada/u);
  assert.throws(() => createRecommender(bad), /ranking_version no soportada/u);
  // INFO-1: ranking_weights.version must match the artifact ranking_version.
  const incoherent = JSON.parse(JSON.stringify(artifact));
  incoherent.model.ranking_weights.version = "ranking_v1";
  assert.throws(
    () => validateArtifactBasics(incoherent),
    /ranking_weights\.version no coincide con ranking_version/u,
  );
  assert.throws(
    () => createRecommender(incoherent),
    /ranking_weights\.version no coincide con ranking_version/u,
  );
  // T-17: taxonomy v2 artifacts are accepted; unknown versions are rejected.
  const taxonomyV2 = JSON.parse(JSON.stringify(artifact));
  taxonomyV2.taxonomy_version = "v2";
  assert.doesNotThrow(() => validateArtifactBasics(taxonomyV2));
  const badTaxonomy = JSON.parse(JSON.stringify(artifact));
  badTaxonomy.taxonomy_version = "v9";
  assert.throws(
    () => validateArtifactBasics(badTaxonomy),
    /taxonomy_version no soportada/u,
  );
  const query = extractionToCvQuery(
    recommender.extract(fs.readFileSync(`${BANK_DIR}cv-ae-en.txt`, "utf8")),
  );
  const idfConfig = { ...ENGINE_CONFIG.retrieval_v2, skill_weighting: "idf" };
  assert.throws(
    () => retrieve(artifact, query, { retrievalConfig: idfConfig }),
    /skill_weighting/u,
  );
  assert.throws(
    () => buildReport(artifact, query, { retrievalConfig: idfConfig }),
    /skill_weighting/u,
  );
  const badFusion = { ...ENGINE_CONFIG.retrieval_v2, fusion_method: "unknown" };
  assert.throws(
    () => retrieve(artifact, query, { retrievalConfig: badFusion }),
    /fusion_method/u,
  );
  // Explicit rerankConfig override still wins over the artifact selection.
  const explicitV1 = buildReport(artifact, query, {
    applyUrls,
    rerankConfig: ENGINE_CONFIG.rerank_v1,
  });
  assert.equal(explicitV1.rerank_version, "rerank_v1");
  assert.equal(explicitV1.retrieval_version, "retrieval_v2");
  assert.equal(explicitV1.ranking_version, "ranking_v2");
});

test("golden parity and pdf matrix for all 7 synthetic PDFs with vendored pdf.js", async () => {
  assert.equal(golden.pdf_cases.length, 7);
  assert.equal(golden.pdf_matrix.length, 7);
  for (const item of golden.pdf_matrix) {
    assert.ok(fs.existsSync(`${FIXTURES}${item.pdf}`), item.pdf);
    assert.ok(fs.existsSync(`${FIXTURES}${item.txt}`), item.txt);
  }
  for (const entry of golden.pdf_cases) {
    const pdfBytes = new Uint8Array(fs.readFileSync(`${FIXTURES}${entry.source}`));
    assert.equal(
      crypto.createHash("sha256").update(pdfBytes).digest("hex"),
      entry.pdf_sha256,
      entry.id,
    );
    assert.equal(looksLikePdf(pdfBytes), true, entry.id);
    const text = await extractPdfText(pdfBytes);
    const result = recommender.recommend(text, { applyUrls });
    const extraction = extractionToDict(result.extraction);
    assert.deepStrictEqual(normalizeExtraction(extraction), entry.extraction_normalized, entry.id);
    assert.deepStrictEqual(normalizeReport(result.report), entry.report_normalized, entry.id);
    assert.deepStrictEqual(result.report, entry.report, `offset parity for ${entry.id}`);
    for (const recommendation of result.report.recommendations) {
      for (const matched of recommendation.matched_skills) {
        assert.match(matched.cv_evidence_redacted, /^.+ @ cv\[\d+:\d+\]$/u);
      }
    }
  }
});

test("pdf extraction rejects invalid, empty and oversized inputs with Spanish errors", async () => {
  await assert.rejects(
    () => extractPdfText(new Uint8Array(0)),
    (error) => error instanceof PdfExtractError && /vacío/u.test(error.message),
  );
  await assert.rejects(
    () => extractPdfText(new TextEncoder().encode("not a pdf")),
    (error) => error instanceof PdfExtractError && /no es un PDF válido/u.test(error.message),
  );
  const oversized = new Uint8Array(5 * 1024 * 1024 + 1);
  oversized.set([0x25, 0x50, 0x44, 0x46, 0x2d]);
  await assert.rejects(
    () => extractPdfText(oversized),
    (error) => error instanceof PdfExtractError && /5 MiB/u.test(error.message),
  );
  assert.equal(looksLikePdf(new TextEncoder().encode("  %PDF-1.7")), true);
  assert.equal(looksLikePdf(new TextEncoder().encode("plain text %PDF-")), false);
});

test("presentation parquet fixture parses and enriches recommendations", () => {
  const fixturePath = `${GOLDEN_DIR}fact_offers_fixture.parquet.b64`;
  assert.equal(
    crypto.createHash("sha256").update(fs.readFileSync(fixturePath)).digest("hex"),
    golden.presentation_fixture.sha256,
  );
  const raw = Buffer.from(fs.readFileSync(fixturePath, "utf8"), "base64");
  assert.equal(raw.subarray(0, 4).toString("ascii"), "PAR1");
  const table = parseParquet(new Uint8Array(raw));
  assert.equal(table.numRows, 16);
  for (const column of ["job_id", "job_url", "title", "company_name", "posted_date", "WorkModeBucket", "SalaryMinAnnual_EUR"]) {
    assert.ok(column in table.columns, column);
  }
  const byJob = new Map(table.columns.job_id.map((jobId, index) => [jobId, index]));
  assert.equal(byJob.size, 16);
  const text = fs.readFileSync(`${BANK_DIR}cv-ae-en.txt`, "utf8");
  const result = recommender.recommend(text, { applyUrls });
  assert.ok(result.report.recommendations.length > 0);
  for (const recommendation of result.report.recommendations) {
    const index = byJob.get(recommendation.job_id);
    assert.notEqual(index, undefined, recommendation.job_id);
    assert.match(table.columns.title[index], /^Synthetic /u);
    assert.match(table.columns.company_name[index], /^Example /u);
    assert.equal(table.columns.job_url[index], `https://example.invalid/offers/${recommendation.job_id}`);
    assert.equal(table.columns.job_url[index], recommendation.apply_url);
    assert.ok(table.columns.posted_date[index] === null || /^\d{4}-\d{2}-\d{2}$/u.test(table.columns.posted_date[index]));
  }
  assert.throws(
    () => parseParquet(new TextEncoder().encode("not parquet at all")),
    ParquetError,
  );
  assert.throws(() => parseParquet(new Uint8Array(32)), ParquetError);
});

test("data loader reads fixed same-origin files and degrades presentation with a notice", async () => {
  const originalFetch = globalThis.fetch;
  const calls = [];
  const artifactBytes = fs.readFileSync(`${BANK_DIR}artifact_fixture.json`);
  const metaBytes = Buffer.from(JSON.stringify({ data_date: "2026-12-16", export_version: 1 }));
  const parquetBytes = Buffer.from(
    fs.readFileSync(`${GOLDEN_DIR}fact_offers_fixture.parquet.b64`, "utf8"),
    "base64",
  );
  globalThis.fetch = async (url, options) => {
    calls.push({ url, options });
    if (url === DATA_URLS.artifact) return new Response(artifactBytes, { status: 200 });
    if (url === DATA_URLS.meta) return new Response(metaBytes, { status: 200 });
    if (url === DATA_URLS.fact_offers) return new Response(parquetBytes, { status: 200 });
    return new Response("", { status: 404 });
  };
  try {
    const artifact = await loadArtifact();
    assert.equal(artifact.model_version, "v20261216-1a2b3c4d");
    const meta = await loadExportMeta();
    assert.equal(meta.data_date, "2026-12-16");
    const presentation = await loadPresentation();
    assert.equal(presentation.notice, null);
    assert.equal(presentation.offersByJob.size, 16);
    assert.equal(Object.keys(presentation.applyUrls).length, 16);
    assert.deepStrictEqual(
      calls.map((call) => call.url).sort(),
      Object.values(DATA_URLS).sort(),
    );
    for (const call of calls) {
      const url = new URL(call.url);
      assert.match(url.pathname, /\/data\/(recommender\.json|meta\.json|fact_offers\.parquet)$/u);
      assert.equal(url.search, "");
      assert.equal(url.hash, "");
      assert.equal(call.options.method, "GET");
      assert.equal(call.options.credentials, "omit");
      assert.equal(call.options.redirect, "error");
      assert.equal(call.options.body, undefined);
    }

    globalThis.fetch = async () => new Response("", { status: 404 });
    const degraded = await loadPresentation();
    assert.match(degraded.notice, /No se pudo cargar el export de presentación/u);
    assert.equal(degraded.applyUrls, null);
    assert.equal(degraded.offersByJob.size, 0);
    assert.equal(await loadExportMeta(), null);
    await assert.rejects(() => loadArtifact(), /no se pudo descargar el artefacto del recomendador/u);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("salary estimator reports range with n/coverage when the segment is sufficient", () => {
  const target = recommender.profiles.find((profile) => profile.job_id === "synth-offer-12");
  const config = {
    salary_version: "salary_v1",
    min_offers: 3,
    segment_fields: ["seniority"],
    round_digits: 2,
  };
  const range = estimateSalaryRange(target, recommender.profiles, config);
  assert.deepStrictEqual(range, {
    status: "ok",
    n: 3,
    coverage: 0.75,
    min_eur: 65000,
    median_eur: 105000,
    max_eur: 150000,
  });
  const emptyTarget = recommender.profiles.find((profile) => profile.job_id === "synth-offer-16");
  const empty = estimateSalaryRange(emptyTarget, recommender.profiles, config);
  assert.equal(empty.status, "abstained");
  assert.equal(empty.reason, "no_salary_data");
  assert.equal(empty.n, 0);
  assert.ok(!("min_eur" in empty) && !("median_eur" in empty) && !("max_eur" in empty));
});

test("rounding, determinism and pure module privacy guards", () => {
  assert.equal(pyRound(0.0078125, 6), 0.007812);
  assert.equal(pyRound(2.675, 2), 2.67);
  assert.equal(pyRound(-0.05, 2), -0.05);
  const text = fs.readFileSync(`${BANK_DIR}cv-da-es.txt`, "utf8");
  const first = JSON.stringify(recommender.recommend(text, { applyUrls }));
  const second = JSON.stringify(recommender.recommend(text, { applyUrls }));
  assert.equal(first, second);
  // Byte-identical determinism across two fresh recommender instances with the v2 artifact.
  const bankText = bankV2Texts().get(golden.bank_v2_cases[0].case_id);
  const third = JSON.stringify(recommender.recommend(bankText, { applyUrls }));
  const fourth = JSON.stringify(createRecommender(artifact).recommend(bankText, { applyUrls }));
  assert.equal(third, fourth);
  assert.ok(third.includes('"rerank_version":"rerank_v2"'));
  assert.ok(third.includes('"retrieval_version":"retrieval_v2"'));
  const goldenRaw = fs.readFileSync(`${GOLDEN_DIR}golden.json`, "utf8");
  for (const marker of [
    "alex.sample@example.invalid",
    "+34 600 000 000",
    "12345678Z",
    "Alex Sample",
    "description_clean",
    "SYNTHETIC INTERNAL TEXT",
    "MUST NOT BE INDEXED",
  ]) {
    assert.ok(!goldenRaw.includes(marker), `golden.json contiene ${marker}`);
  }
  for (const filename of ["text.js", "engine.js", "engine_config.js", "parquet.js", "pdf_text.js"]) {
    const source = fs.readFileSync(`${HERE}../${filename}`, "utf8");
    for (const forbidden of [
      "localStorage",
      "sessionStorage",
      "indexedDB",
      "document.cookie",
      "XMLHttpRequest",
      "sendBeacon",
      "WebSocket",
      "fetch(",
    ]) {
      assert.ok(!source.includes(forbidden), `${filename} contiene ${forbidden}`);
    }
  }
  for (const filename of ["app.js", "data.js", "index.html"]) {
    const source = fs.readFileSync(`${HERE}../${filename}`, "utf8");
    assert.ok(!/https?:\/\/(?!www\.w3\.org)/u.test(source), `${filename} referencia un dominio externo`);
    assert.ok(!source.includes("snippet"), `${filename} no debe mostrar evidencia textual del CV`);
  }
  assert.ok(!fs.readFileSync(`${HERE}../app.js`, "utf8").includes("innerHTML"));
  const scanSource = fs.readFileSync(`${HERE}../app.js`, "utf8");
  for (const forbidden of ["localStorage", "sessionStorage", "indexedDB", "document.cookie", "XMLHttpRequest", "sendBeacon", "FormData"]) {
    assert.ok(!scanSource.includes(forbidden), `app.js contiene ${forbidden}`);
  }
});
