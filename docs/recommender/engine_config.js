/**
 * Versioned recommendation parameters used by the in-browser engine.
 *
 * These objects mirror the core Python configuration files under
 * `databricks_notebooks/cv_recommender/config/` (spec 017, T-09/T-16):
 * `{retrieval_v1, rerank_v1, salary_v1, retrieval_v2, rerank_v2}.json`. The
 * Node parity test asserts deep equality with those files, so changing a
 * parameter requires updating both the core config and this module. BM25
 * statistics, embeddings and ranking fusion weights come from the published
 * artifact (`model.bm25`, `model.embeddings`, `model.ranking_weights`); the
 * `features_v2.json`/`ranking_v2.json` parameters consumed by the engine live
 * inside the artifact, not in this module.
 *
 * Config selection (T-16): the artifact's `ranking_version` selects the
 * versioned set used by `retrieve`/`rerank`/`buildReport`:
 *   - `ranking_v1` -> `retrieval_v1` + `rerank_v1` + `salary_v1` (rollback)
 *   - `ranking_v2` -> `retrieval_v2` + `rerank_v2` + `salary_v1`
 * The artifact contract carries `ranking_version` (it has no separate
 * retrieval/rerank version fields), so publishing an older artifact with
 * `ranking_version: "ranking_v1"` rolls the public page back to v1 without a
 * code change. Unknown ranking versions are rejected. A bare `model` mapping
 * without metadata keeps the previous v1 default; explicit `retrievalConfig`
 * or `rerankConfig` options still override the selected set.
 *
 * The engine implements `fusion_method` "weighted_sum" and "rrf" and only
 * `skill_weighting` "uniform" (the active value in `retrieval_v2.json`); the
 * optional Python `"idf"` weighting is not active in v2 and is rejected
 * explicitly instead of silently diverging.
 */

const RETRIEVAL_V1 = {
  retrieval_version: "retrieval_v1",
  fusion_method: "weighted_sum",
  weights: null,
  rrf_k: 60,
  min_hybrid_score: 0.005,
  default_top_n: 10,
  skill_weighting: "uniform",
};

const RERANK_V1 = {
  rerank_version: "rerank_v1",
  weights: {
    hybrid: 0.35,
    skills_matched: 0.25,
    skills_missing: -0.1,
    role: 0.15,
    seniority: 0.08,
    location: 0.07,
    salary: 0.05,
    freshness: 0.05,
  },
  top_k: 5,
  neutral_component: 0.5,
  freshness_half_life_days: 180,
  seniority_bands: [
    { label: "Junior", min_years: 0, max_years: 1.5 },
    { label: "Mid-Senior", min_years: 1.5, max_years: 5 },
    { label: "Senior", min_years: 5, max_years: 10 },
    { label: "Executive", min_years: 10, max_years: null },
  ],
};

const SALARY_V1 = {
  salary_version: "salary_v1",
  min_offers: 3,
  segment_fields: ["role_category", "seniority", "country"],
  round_digits: 2,
};

const RETRIEVAL_V2 = {
  retrieval_version: "retrieval_v2",
  fusion_method: "weighted_sum",
  weights: null,
  rrf_k: 60,
  min_hybrid_score: 0.005,
  default_top_n: 10,
  skill_weighting: "uniform",
};

const RERANK_V2 = {
  rerank_version: "rerank_v2",
  weights: {
    hybrid: 0.55,
    skills_matched: 0.18,
    skills_missing: -0.1,
    role: 0.1,
    seniority: 0.06,
    location: 0.04,
    salary: 0.03,
    freshness: 0.04,
  },
  top_k: 5,
  neutral_component: 0.5,
  freshness_half_life_days: 180,
  seniority_bands: [
    { label: "Junior", min_years: 0, max_years: 1.5 },
    { label: "Mid-Senior", min_years: 1.5, max_years: 5 },
    { label: "Senior", min_years: 5, max_years: 10 },
    { label: "Executive", min_years: 10, max_years: null },
  ],
};

export const ENGINE_CONFIG = {
  // Backwards-compatible aliases: v1 stays the default for bare models.
  retrieval: RETRIEVAL_V1,
  rerank: RERANK_V1,
  salary: SALARY_V1,
  retrieval_v1: RETRIEVAL_V1,
  rerank_v1: RERANK_V1,
  salary_v1: SALARY_V1,
  retrieval_v2: RETRIEVAL_V2,
  rerank_v2: RERANK_V2,
  ranking_versions: {
    ranking_v1: { retrieval: RETRIEVAL_V1, rerank: RERANK_V1, salary: SALARY_V1 },
    ranking_v2: { retrieval: RETRIEVAL_V2, rerank: RERANK_V2, salary: SALARY_V1 },
  },
  expected: {
    schema_version: 1,
    // Kept for backwards compatibility (legacy v1 default); the engine accepts
    // both taxonomy versions since T-17 activated the v2 catalog (140 skills).
    taxonomy_version: "v1",
    taxonomy_versions: ["v1", "v2"],
  },
};

/**
 * Return the versioned engine configs for an artifact `ranking_version`.
 * Returns null for unsupported or missing version strings so callers can
 * reject them explicitly (or fall back to v1 for bare model mappings).
 */
export function configsForRankingVersion(rankingVersion) {
  if (
    typeof rankingVersion !== "string"
    || !Object.prototype.hasOwnProperty.call(ENGINE_CONFIG.ranking_versions, rankingVersion)
  ) {
    return null;
  }
  return ENGINE_CONFIG.ranking_versions[rankingVersion];
}
