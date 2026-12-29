/**
 * Versioned recommendation parameters used by the in-browser engine.
 *
 * These objects mirror the core Python configuration files
 * `databricks_notebooks/cv_recommender/config/{retrieval_v1,rerank_v1,salary_v1}.json`
 * (spec 017, T-09). The Node parity test asserts deep equality with those files,
 * so changing a parameter requires updating both the core config and this module.
 * BM25 statistics and ranking fusion weights come from the published artifact
 * (`model.bm25` and `model.ranking_weights`).
 */

export const ENGINE_CONFIG = {
  retrieval: {
    retrieval_version: "retrieval_v1",
    fusion_method: "weighted_sum",
    weights: null,
    rrf_k: 60,
    min_hybrid_score: 0.005,
    default_top_n: 10,
    skill_weighting: "uniform",
  },
  rerank: {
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
  },
  salary: {
    salary_version: "salary_v1",
    min_offers: 3,
    segment_fields: ["role_category", "seniority", "country"],
    round_digits: 2,
  },
  expected: {
    schema_version: 1,
    taxonomy_version: "v1",
    ranking_version: "ranking_v1",
  },
};
