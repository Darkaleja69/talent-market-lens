/**
 * Deterministic hybrid retrieval, traceable reranking, salary ranges and
 * report assembly in the browser (spec 017, T-09/T-11).
 *
 * Pure ES module (no DOM, no network, no storage). Mirrors the core Python
 * modules `features.py` (BM25 scoring / offer tokens), `retrieval.py`,
 * `ranking.py`, `salary.py` and `report.py`, including 6-decimal rounding
 * (half-even decimal rounding like Python `round`) and deterministic tie
 * breaks. All public parameters come from the artifact (`model`) and the
 * versioned constants in `engine_config.js`.
 */
import { ENGINE_CONFIG, configsForRankingVersion } from "./engine_config.js";
import {
  buildTaxonomy,
  cpCompare,
  cpLength,
  extractCv,
  extractionToCvQuery,
  redactPii,
} from "./text.js";

const SCORE_DIGITS = 6;
const COVERAGE_DIGITS = 6;
const MAX_SALARY_EUR = 1000000;
const UNSPECIFIED_SEGMENT = "unspecified";
const EVIDENCE_REFERENCE_MAX_LENGTH = 120;
const PLACEHOLDER_LABELS = new Set(["unknown", "(not specified)", "none", "null"]);
const WEIGHT_KEYS = [
  "hybrid",
  "skills_matched",
  "skills_missing",
  "role",
  "seniority",
  "location",
  "salary",
  "freshness",
];
const CATEGORICAL_FILTERS = ["country", "work_mode", "seniority"];
const FILTER_KEYS = ["country", "work_mode", "seniority", "min_salary_eur"];

function isNumber(value) {
  return typeof value === "number" && Number.isFinite(value);
}

function isInt(value) {
  return typeof value === "number" && Number.isInteger(value);
}

function fail(message) {
  throw new Error(message);
}

// --- Python-compatible decimal rounding ------------------------------------
export function pyRound(value, digits) {
  if (!isNumber(value)) fail("puntuación no finita");
  if (value === 0) return 0;
  const negative = value < 0;
  const abs = Math.abs(value);
  if (abs >= 1e21) {
    const factor = Math.pow(10, digits);
    const rounded = Math.round(abs * factor) / factor;
    return rounded === 0 ? 0 : (negative ? -rounded : rounded);
  }
  const text = abs.toFixed(20);
  const dot = text.indexOf(".");
  const intPart = dot === -1 ? text : text.slice(0, dot);
  const fracPart = dot === -1 ? "" : text.slice(dot + 1);
  const keep = fracPart.slice(0, digits).padEnd(digits, "0");
  const nextDigit = fracPart.length > digits ? Number(fracPart[digits]) : 0;
  const remainder = fracPart.slice(digits + 1).replace(/0+$/u, "");
  let digitsArray = Array.from((intPart + keep).replace(/^0+(?=\d)/u, ""));
  let roundUp = false;
  if (nextDigit > 5) {
    roundUp = true;
  } else if (nextDigit === 5) {
    if (remainder.length > 0) {
      roundUp = true;
    } else {
      // Exact tie: round half to even.
      const lastDigit = digitsArray.length ? Number(digitsArray[digitsArray.length - 1]) : 0;
      roundUp = lastDigit % 2 === 1;
    }
  }
  if (roundUp) {
    let index = digitsArray.length - 1;
    while (index >= 0) {
      const digit = Number(digitsArray[index]) + 1;
      if (digit === 10) {
        digitsArray[index] = "0";
        index -= 1;
      } else {
        digitsArray[index] = String(digit);
        break;
      }
    }
    if (index < 0) digitsArray.unshift("1");
  }
  const combined = digitsArray.join("") || "0";
  if (digits === 0) {
    const result = Number(combined);
    return result === 0 ? 0 : (negative ? -result : result);
  }
  const padded = combined.padStart(digits + 1, "0");
  const resultInt = padded.slice(0, padded.length - digits);
  const resultFrac = padded.slice(padded.length - digits);
  const result = Number(`${resultInt}.${resultFrac}`);
  if (result === 0) return 0;
  return negative ? -result : result;
}

function roundScore(value) {
  if (!isNumber(value)) fail("puntuación no finita durante el cálculo");
  const rounded = pyRound(value, SCORE_DIGITS);
  return rounded === 0 ? 0 : rounded;
}

function roundComponent(value) {
  let numeric = Number(value);
  if (!isNumber(numeric)) fail("componente no finito");
  if (numeric < 0) numeric = 0;
  else if (numeric > 1) numeric = 1;
  const rounded = pyRound(numeric, SCORE_DIGITS);
  return rounded === 0 ? 0 : rounded;
}

function roundCoverage(value) {
  const rounded = pyRound(Number(value), COVERAGE_DIGITS);
  return rounded === 0 ? 0 : rounded;
}

function roundEur(value, digits) {
  const rounded = pyRound(Number(value), digits);
  return rounded === 0 ? 0 : rounded;
}

// --- Dates ------------------------------------------------------------------
export function parseIsoDateDays(value) {
  if (typeof value !== "string") return null;
  const match = /^(\d{4})-(\d{2})-(\d{2})$/u.exec(value);
  if (!match) return null;
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  const ms = Date.UTC(year, month - 1, day);
  const date = new Date(ms);
  if (
    date.getUTCFullYear() !== year
    || date.getUTCMonth() !== month - 1
    || date.getUTCDate() !== day
  ) {
    return null;
  }
  return Math.round(ms / 86400000);
}

function resolveAsOf(asOf, fallback) {
  const candidate = asOf !== null && asOf !== undefined ? asOf : fallback;
  if (candidate === null || candidate === undefined) {
    fail("as_of requerido: no hay fecha de referencia disponible");
  }
  const days = parseIsoDateDays(candidate);
  if (days === null) fail("as_of inválido: debe ser una fecha YYYY-MM-DD");
  return days;
}

// --- Artifact tables --------------------------------------------------------
function validateLabel(value, path) {
  if (typeof value !== "string" || !value.trim()) {
    fail(`artefacto inválido: ${path} debe ser texto no vacío`);
  }
  if (value.includes("\n") || value.includes("\r")) {
    fail(`artefacto inválido: ${path} no puede tener saltos de línea`);
  }
  if (cpLength(value) > 80) {
    fail(`artefacto inválido: ${path} supera 80 caracteres`);
  }
  return value;
}

export function validateArtifactBasics(artifact) {
  if (!artifact || typeof artifact !== "object" || Array.isArray(artifact)) {
    fail("artefacto inválido: debe ser un objeto JSON");
  }
  if (artifact.schema_version !== ENGINE_CONFIG.expected.schema_version) {
    fail("artefacto inválido: schema_version no soportado");
  }
  if (typeof artifact.model_version !== "string" || !/^v\d{8}-[0-9a-f]{8}$/u.test(artifact.model_version)) {
    fail("artefacto inválido: model_version no cumple el formato versionado");
  }
  if (parseIsoDateDays(artifact.data_date) === null) {
    fail("artefacto inválido: data_date debe ser una fecha YYYY-MM-DD");
  }
  const supportedTaxonomies = Array.isArray(ENGINE_CONFIG.expected.taxonomy_versions)
    ? ENGINE_CONFIG.expected.taxonomy_versions
    : [ENGINE_CONFIG.expected.taxonomy_version];
  if (!supportedTaxonomies.includes(artifact.taxonomy_version)) {
    fail("artefacto inválido: taxonomy_version no soportada por el motor");
  }
  if (configsForRankingVersion(artifact.ranking_version) === null) {
    fail("artefacto inválido: ranking_version no soportada por el motor");
  }
  if (!artifact.model || typeof artifact.model !== "object" || Array.isArray(artifact.model)) {
    fail("artefacto inválido: model debe ser un objeto JSON");
  }
  const weights = artifact.model.ranking_weights;
  if (weights && typeof weights === "object" && !Array.isArray(weights)
    && typeof weights.version === "string"
    && weights.version !== artifact.ranking_version) {
    fail("artefacto inválido: model.ranking_weights.version no coincide con ranking_version");
  }
}

/**
 * Resolve the versioned engine configs for an artifact (T-16).
 *
 * The full contract artifact selects `ranking_v1`/`ranking_v2` through its
 * `ranking_version` field; a bare `model` mapping (without metadata) keeps the
 * v1 default for backwards compatibility. `options.rankingVersion` overrides
 * the artifact field explicitly. Unsupported versions fail instead of falling
 * back silently.
 */
export function resolveEngineConfigs(artifact, options = {}) {
  const override = options.rankingVersion;
  let selected = null;
  if (typeof override === "string" && override.trim()) {
    selected = override.trim();
  } else if (artifact && typeof artifact === "object" && !Array.isArray(artifact)
    && typeof artifact.ranking_version === "string" && artifact.ranking_version.trim()) {
    selected = artifact.ranking_version;
  }
  if (selected === null) return ENGINE_CONFIG.ranking_versions.ranking_v1;
  const configs = configsForRankingVersion(selected);
  if (configs === null) {
    fail("artefacto inválido: ranking_version no soportada por el motor");
  }
  return configs;
}

export function resolveArtifact(artifact) {
  if (!artifact || typeof artifact !== "object") {
    fail("artefacto inválido: debe ser un objeto JSON");
  }
  if (artifact.model && typeof artifact.model === "object") {
    const meta = {};
    for (const key of ["model_version", "data_date", "ranking_version"]) {
      if (Object.prototype.hasOwnProperty.call(artifact, key)) meta[key] = artifact[key];
    }
    return { model: artifact.model, meta };
  }
  if (artifact.skill_vocab && artifact.embeddings) {
    return { model: artifact, meta: {} };
  }
  fail("artefacto inválido: falta model");
}

function vectorRows(rows, expectedCount, dim, label) {
  if (!Array.isArray(rows)) fail(`artefacto inválido: ${label} debe ser una lista de vectores`);
  if (rows.length !== expectedCount) {
    fail(`artefacto inválido: ${label} debe tener ${expectedCount} vectores`);
  }
  let resolvedDim = dim;
  const result = [];
  rows.forEach((row, rowIndex) => {
    if (!Array.isArray(row)) fail(`artefacto inválido: ${label}[${rowIndex}] debe ser una lista`);
    if (resolvedDim === null || resolvedDim === undefined) {
      resolvedDim = row.length;
      if (resolvedDim <= 0) fail(`artefacto inválido: ${label}[${rowIndex}] no puede estar vacío`);
    }
    if (row.length !== resolvedDim) {
      fail(`artefacto inválido: ${label}[${rowIndex}] debe tener dimensión ${resolvedDim}`);
    }
    const values = row.map((value, componentIndex) => {
      if (!isNumber(value)) {
        fail(`artefacto inválido: ${label}[${rowIndex}][${componentIndex}] debe ser un número finito`);
      }
      return Number(value);
    });
    result.push(values);
  });
  if (resolvedDim === null || resolvedDim === undefined) {
    fail(`artefacto inválido: ${label} no puede estar vacío`);
  }
  return { rows: result, dim: resolvedDim };
}

export function modelTables(artifact) {
  const { model } = resolveArtifact(artifact);
  const skillVocab = model.skill_vocab;
  if (!Array.isArray(skillVocab) || !skillVocab.length) {
    fail("artefacto inválido: model.skill_vocab debe ser una lista no vacía");
  }
  const skillNames = [];
  const skillIndex = new Map();
  const skillIdToIndex = new Map();
  skillVocab.forEach((item, index) => {
    if (!item || typeof item !== "object") fail(`artefacto inválido: model.skill_vocab[${index}]`);
    const name = validateLabel(item.name, `model.skill_vocab[${index}].name`);
    const id = item.id;
    const validId = (isInt(id) && id >= 0) || (typeof id === "string" && id.trim().length > 0);
    if (!validId) fail(`artefacto inválido: model.skill_vocab[${index}].id`);
    if (skillIdToIndex.has(id)) fail("artefacto inválido: id de skill duplicado en skill_vocab");
    if (skillIndex.has(name)) fail("artefacto inválido: nombre de skill duplicado en skill_vocab");
    skillIdToIndex.set(id, index);
    skillIndex.set(name, index);
    skillNames.push(name);
  });
  const embeddings = model.embeddings;
  if (!embeddings || typeof embeddings !== "object") {
    fail("artefacto inválido: model.embeddings debe ser un objeto");
  }
  const skillVectors = vectorRows(embeddings.skill, skillNames.length, null, "model.embeddings.skill");
  const roleVocab = model.role_vocab;
  if (!Array.isArray(roleVocab) || !roleVocab.length) {
    fail("artefacto inválido: model.role_vocab debe ser una lista no vacía");
  }
  const roleNames = roleVocab.map((role, index) => validateLabel(role, `model.role_vocab[${index}]`));
  if (new Set(roleNames).size !== roleNames.length) {
    fail("artefacto inválido: model.role_vocab contiene duplicados");
  }
  const roleVectors = vectorRows(embeddings.role, roleNames.length, skillVectors.dim, "model.embeddings.role");
  const roleIndex = new Map(roleNames.map((name, index) => [name, index]));
  const bm25Raw = model.bm25;
  if (!bm25Raw || typeof bm25Raw !== "object") {
    fail("artefacto inválido: model.bm25 debe ser un objeto");
  }
  for (const key of ["idf", "avg_len", "k1", "b"]) {
    if (!(key in bm25Raw)) fail(`artefacto inválido: model.bm25.${key} es obligatorio`);
  }
  if (!bm25Raw.idf || typeof bm25Raw.idf !== "object") {
    fail("artefacto inválido: model.bm25.idf debe ser un objeto");
  }
  const idf = new Map();
  for (const [token, value] of Object.entries(bm25Raw.idf)) {
    if (!token) fail("artefacto inválido: model.bm25.idf contiene un token inválido");
    if (!isNumber(value)) fail(`artefacto inválido: model.bm25.idf.${token} debe ser un número finito`);
    idf.set(token, Number(value));
  }
  const avgLen = bm25Raw.avg_len;
  const k1 = bm25Raw.k1;
  const bValue = bm25Raw.b;
  if (!isNumber(avgLen) || avgLen < 0) fail("artefacto inválido: model.bm25.avg_len debe ser >= 0");
  if (!isNumber(k1) || k1 <= 0) fail("artefacto inválido: model.bm25.k1 debe ser > 0");
  if (!isNumber(bValue) || bValue < 0 || bValue > 1) {
    fail("artefacto inválido: model.bm25.b debe estar entre 0 y 1");
  }
  const bm25 = { idf, avg_len: Number(avgLen), k1: Number(k1), b: Number(bValue) };
  const weightsRaw = model.ranking_weights;
  if (!weightsRaw || typeof weightsRaw !== "object") {
    fail("artefacto inválido: model.ranking_weights debe ser un objeto");
  }
  const rankingWeights = {};
  for (const key of ["bm25", "vector"]) {
    if (!(key in weightsRaw)) fail(`artefacto inválido: model.ranking_weights.${key} es obligatorio`);
    const value = weightsRaw[key];
    if (!isNumber(value) || value < 0) {
      fail(`artefacto inválido: model.ranking_weights.${key} debe ser un número >= 0`);
    }
    rankingWeights[key] = Number(value);
  }
  if (rankingWeights.bm25 + rankingWeights.vector <= 0) {
    fail("artefacto inválido: los pesos bm25 y vector no pueden ser ambos 0");
  }
  if (weightsRaw.version !== undefined
    && (typeof weightsRaw.version !== "string" || !weightsRaw.version.trim())) {
    fail("artefacto inválido: model.ranking_weights.version debe ser texto no vacío");
  }
  return {
    skill_names: skillNames,
    skill_index: skillIndex,
    skill_id_to_index: skillIdToIndex,
    skill_vectors: skillVectors.rows,
    role_names: roleNames,
    role_index: roleIndex,
    role_vectors: roleVectors.rows,
    embedding_dim: skillVectors.dim,
    bm25,
    ranking_weights: rankingWeights,
  };
}

const PROFILE_FIELDS = [
  "seniority",
  "country",
  "work_mode",
  "salary_min_eur",
  "salary_max_eur",
  "posted_date",
  "employment_type",
];

export function offersFromArtifact(artifact) {
  const { model } = resolveArtifact(artifact);
  if (!Array.isArray(model.skill_vocab) || !model.skill_vocab.length) {
    fail("artefacto inválido: model.skill_vocab debe ser una lista no vacía");
  }
  const skillNames = model.skill_vocab.map((item) => item.name);
  const idToIndex = new Map();
  model.skill_vocab.forEach((item, index) => idToIndex.set(item.id, index));
  const offerIndex = model.offer_index;
  if (!Array.isArray(offerIndex) || !offerIndex.length) {
    fail("artefacto inválido: model.offer_index debe ser una lista no vacía");
  }
  const seen = new Set();
  const profiles = [];
  offerIndex.forEach((item, index) => {
    if (!item || typeof item !== "object") {
      fail(`artefacto inválido: model.offer_index[${index}]: debe ser un objeto`);
    }
    const jobId = item.job_id;
    if (typeof jobId !== "string" || !jobId.trim()) {
      fail(`artefacto inválido: model.offer_index[${index}].job_id`);
    }
    if (seen.has(jobId)) fail("artefacto inválido: job_id duplicado en offer_index");
    seen.add(jobId);
    const role = item.role_category;
    if (typeof role !== "string" || !role.trim()) {
      fail(`artefacto inválido: model.offer_index[${index}].role_category es obligatorio`);
    }
    const rawSkillIds = item.skill_ids === undefined ? [] : item.skill_ids;
    if (!Array.isArray(rawSkillIds)) {
      fail(`artefacto inválido: model.offer_index[${index}].skill_ids debe ser una lista`);
    }
    const positions = [];
    for (const skillId of rawSkillIds) {
      if (!idToIndex.has(skillId)) {
        fail(`artefacto inválido: model.offer_index[${index}].skill_ids referencia un id desconocido`);
      }
      positions.push(idToIndex.get(skillId));
    }
    const skills = Array.from(new Set(positions)).sort((a, b) => a - b).map((position) => skillNames[position]);
    const profile = {
      job_id: jobId,
      role_category: role,
      skills,
      seniority: null,
      country: null,
      work_mode: null,
      salary_min_eur: null,
      salary_max_eur: null,
      posted_date: null,
      employment_type: null,
    };
    for (const key of PROFILE_FIELDS) {
      if (key in item) profile[key] = item[key];
    }
    // Basic shape checks mirroring schema.validate_offer_profile.
    for (const key of ["seniority", "country", "work_mode", "employment_type"]) {
      const value = profile[key];
      if (value !== null && (typeof value !== "string" || !value.trim())) {
        fail(`artefacto inválido: model.offer_index[${index}].${key} inválido`);
      }
    }
    for (const key of ["salary_min_eur", "salary_max_eur"]) {
      const value = profile[key];
      if (value !== null && (!isNumber(value) || value < 0 || value > MAX_SALARY_EUR)) {
        fail(`artefacto inválido: model.offer_index[${index}].${key} inválido`);
      }
    }
    if (isNumber(profile.salary_min_eur) && isNumber(profile.salary_max_eur)
      && profile.salary_min_eur > profile.salary_max_eur) {
      fail(`artefacto inválido: model.offer_index[${index}].salary_min_eur supera salary_max_eur`);
    }
    if (profile.posted_date !== null) {
      if (typeof profile.posted_date !== "string" || parseIsoDateDays(profile.posted_date) === null) {
        fail(`artefacto inválido: model.offer_index[${index}].posted_date inválido`);
      }
    }
    profiles.push(profile);
  });
  profiles.sort((a, b) => cpCompare(a.job_id, b.job_id));
  return profiles;
}

// --- Query vector and similarity --------------------------------------------
export function buildQueryVector(tables, skills) {
  const known = Array.from(
    new Set(skills.filter((skill) => typeof skill === "string" && tables.skill_index.has(skill))),
  ).sort((a, b) => tables.skill_index.get(a) - tables.skill_index.get(b));
  if (!known.length) return null;
  const dim = tables.skill_vectors[0].length;
  const sums = new Array(dim).fill(0);
  for (const skill of known) {
    const vector = tables.skill_vectors[tables.skill_index.get(skill)];
    for (let index = 0; index < dim; index += 1) sums[index] += vector[index];
  }
  const count = known.length;
  return sums.map((total) => total / count);
}

function offerVector(tables, profile) {
  const vectors = [];
  for (const skill of profile.skills) {
    const position = tables.skill_index.get(skill);
    if (position !== undefined) vectors.push(tables.skill_vectors[position]);
  }
  const rolePosition = tables.role_index.get(profile.role_category);
  if (rolePosition !== undefined) vectors.push(tables.role_vectors[rolePosition]);
  if (!vectors.length) return null;
  const dim = vectors[0].length;
  const sums = new Array(dim).fill(0);
  for (const vector of vectors) {
    for (let index = 0; index < dim; index += 1) sums[index] += vector[index];
  }
  const count = vectors.length;
  return sums.map((total) => total / count);
}

export function cosineSimilarity(left, right) {
  if (left === null || left === undefined || right === null || right === undefined) return 0;
  let dot = 0;
  let leftNorm = 0;
  let rightNorm = 0;
  const limit = Math.min(left.length, right.length);
  for (let index = 0; index < limit; index += 1) {
    const a = left[index];
    const b = right[index];
    dot += a * b;
    leftNorm += a * a;
    rightNorm += b * b;
  }
  if (leftNorm <= 0 || rightNorm <= 0) return 0;
  let value = dot / (Math.sqrt(leftNorm) * Math.sqrt(rightNorm));
  if (value > 1) value = 1;
  else if (value < -1) value = -1;
  return value;
}

// --- Offer tokens and BM25 --------------------------------------------------
function semanticValidateToken(token) {
  if (typeof token !== "string" || !token.trim()) fail("el token no puede ser vacío");
  if (token.includes("\n") || token.includes("\r")) fail("el token no puede contener saltos de línea");
  if (cpLength(token) > 80) fail("el token supera 80 caracteres");
  return token;
}

function categoricalToken(prefix, value) {
  if (typeof value !== "string") fail("token categórico: el valor debe ser una cadena");
  const label = value.trim();
  if (!label) fail("token categórico: el valor no puede estar vacío");
  return semanticValidateToken(prefix + label);
}

export function offerTokens(profile) {
  const tokens = [];
  const seen = new Set();
  for (const skill of profile.skills) {
    const token = semanticValidateToken(skill);
    if (!seen.has(token)) {
      seen.add(token);
      tokens.push(token);
    }
  }
  const categorical = [
    ["role:", profile.role_category, true],
    ["seniority:", profile.seniority, false],
    ["country:", profile.country, false],
    ["work_mode:", profile.work_mode, false],
  ];
  for (const [prefix, value, required] of categorical) {
    if (value === null || value === undefined) {
      if (required) fail("role_category: no puede ser nulo");
      continue;
    }
    const token = categoricalToken(prefix, value);
    if (!seen.has(token)) {
      seen.add(token);
      tokens.push(token);
    }
  }
  return tokens;
}

export function bm25Score(queryTokens, documentTokens, stats) {
  const { idf, avg_len: avgLen, k1, b } = stats;
  const query = Array.from(queryTokens);
  const document = Array.from(documentTokens);
  if (!query.length || !document.length || avgLen <= 0) return 0;
  const frequencies = new Map();
  for (const token of document) frequencies.set(token, (frequencies.get(token) || 0) + 1);
  const docLen = document.length;
  let score = 0;
  for (const token of query) {
    if (!idf.has(token)) continue;
    const tf = frequencies.get(token) || 0;
    if (!tf) continue;
    const denominator = tf + k1 * (1 - b + b * docLen / avgLen);
    if (denominator <= 0) continue;
    score += idf.get(token) * (tf * (k1 + 1)) / denominator;
  }
  return score;
}

// --- Retrieval --------------------------------------------------------------
function normalizeFilterValue(key, value) {
  if (value === null || value === undefined) return null;
  if (key === "min_salary_eur") {
    if (!isNumber(value) || value < 0 || value > MAX_SALARY_EUR) {
      fail(`filtro min_salary_eur inválido: debe ser un número entre 0 y ${MAX_SALARY_EUR}`);
    }
    return Number(value);
  }
  if (typeof value === "string") {
    const label = value.trim();
    if (!label) return null;
    if (label.includes("\n") || label.includes("\r")) {
      fail(`filtro ${key} inválido: no puede tener saltos de línea`);
    }
    return [label];
  }
  if (Array.isArray(value)) {
    const labels = [];
    for (const item of value) {
      if (typeof item !== "string" || !item.trim()) {
        fail(`filtro ${key} inválido: debe ser texto o una lista de textos no vacíos`);
      }
      const label = item.trim();
      if (label.includes("\n") || label.includes("\r")) {
        fail(`filtro ${key} inválido: no puede tener saltos de línea`);
      }
      labels.push(label);
    }
    if (!labels.length) return null;
    return Array.from(new Set(labels)).sort(cpCompare);
  }
  fail(`filtro ${key} inválido: debe ser texto o una lista de textos`);
  return null;
}

function mergeFilters(preferences, filters) {
  const active = {};
  if (preferences !== null && preferences !== undefined && typeof preferences === "object") {
    for (const key of FILTER_KEYS) {
      if (key in preferences) {
        const normalized = normalizeFilterValue(key, preferences[key]);
        if (normalized !== null) active[key] = normalized;
      }
    }
  }
  if (filters !== null && filters !== undefined && typeof filters === "object") {
    for (const [key, value] of Object.entries(filters)) {
      if (!FILTER_KEYS.includes(key)) {
        fail(`filtro no permitido: ${key} (usa country, work_mode, seniority o min_salary_eur)`);
      }
      const normalized = normalizeFilterValue(key, value);
      if (normalized !== null) active[key] = normalized;
    }
  }
  return active;
}

function filterOffers(profiles, activeFilters) {
  const eligible = [];
  for (const profile of profiles) {
    let keep = true;
    for (const key of CATEGORICAL_FILTERS) {
      const allowed = activeFilters[key];
      if (allowed === undefined) continue;
      const value = profile[key];
      if (value === null || !allowed.includes(value)) {
        keep = false;
        break;
      }
    }
    if (keep && "min_salary_eur" in activeFilters) {
      const maximum = profile.salary_max_eur;
      if (!isNumber(maximum) || Number(maximum) < activeFilters.min_salary_eur) keep = false;
    }
    if (keep) eligible.push(profile);
  }
  const applied = {};
  for (const key of FILTER_KEYS) {
    if (!(key in activeFilters)) continue;
    applied[key] = key === "min_salary_eur" ? activeFilters[key] : Array.from(activeFilters[key]);
  }
  return {
    eligible,
    filtersApplied: {
      filters: applied,
      total_offers: profiles.length,
      eligible_offers: eligible.length,
      excluded_offers: profiles.length - eligible.length,
    },
  };
}

function queryTokens(knownSkills, preferences) {
  const tokens = [];
  const seen = new Set();
  for (const skill of knownSkills) {
    if (!seen.has(skill)) {
      seen.add(skill);
      tokens.push(skill);
    }
  }
  if (preferences && typeof preferences === "object") {
    const categorical = [
      ["seniority:", "seniority"],
      ["country:", "country"],
      ["work_mode:", "work_mode"],
    ];
    for (const [prefix, key] of categorical) {
      const value = preferences[key];
      if (typeof value !== "string") continue;
      const label = value.trim();
      if (!label) continue;
      if (label.includes("\n") || label.includes("\r")) {
        fail(`preferencia ${key} inválida: no puede tener saltos de línea`);
      }
      const token = prefix + label;
      if (cpLength(token) > 80) {
        fail(`preferencia ${key} inválida: el token supera 80 caracteres`);
      }
      if (!seen.has(token)) {
        seen.add(token);
        tokens.push(token);
      }
    }
  }
  return tokens;
}

function signalRanks(values, jobIds) {
  const positive = [];
  values.forEach((value, index) => {
    if (value > 0) positive.push(index);
  });
  positive.sort((a, b) => (values[b] - values[a]) || cpCompare(jobIds[a], jobIds[b]));
  const ranks = new Array(values.length).fill(null);
  positive.forEach((index, position) => {
    ranks[index] = position + 1;
  });
  return ranks;
}

function normalizeCvQuery(query) {
  if (!query || typeof query !== "object") {
    fail("consulta inválida: debe ser un objeto JSON");
  }
  if (!Array.isArray(query.skills)) fail("consulta de CV inválida: skills debe ser una lista");
  for (const item of query.skills) {
    if (!item || typeof item !== "object" || typeof item.skill !== "string" || !item.evidence
      || typeof item.evidence !== "object") {
      fail("consulta de CV inválida: cada skill requiere skill y evidence");
    }
  }
  if (typeof query.taxonomy_version !== "string" || !query.taxonomy_version.trim()) {
    fail("consulta de CV inválida: taxonomy_version");
  }
  return {
    skills: query.skills,
    taxonomy_version: query.taxonomy_version,
    language: query.language === undefined ? null : query.language,
    years_experience: query.years_experience === undefined ? null : query.years_experience,
    preferences: query.preferences === undefined ? null : query.preferences,
  };
}

export function retrieve(artifact, query, options = {}) {
  const selectedConfigs = resolveEngineConfigs(artifact, options);
  const cfg = options.retrievalConfig || selectedConfigs.retrieval;
  const method = cfg.fusion_method;
  if (method !== "weighted_sum" && method !== "rrf") {
    fail("configuración de retrieval inválida: fusion_method no soportado");
  }
  if (cfg.skill_weighting !== undefined && cfg.skill_weighting !== "uniform") {
    fail("configuración de retrieval no soportada: skill_weighting distinto de uniform");
  }
  const topN = options.topN === null || options.topN === undefined ? cfg.default_top_n : options.topN;
  if (!isInt(topN) || topN < 1) fail("top_n debe ser un entero >= 1");
  const tables = options.tables || modelTables(artifact);
  const cv = normalizeCvQuery(query);
  const profiles = options.offers || offersFromArtifact(artifact);
  const activeFilters = mergeFilters(cv.preferences, options.filters);
  const { eligible, filtersApplied } = filterOffers(profiles, activeFilters);

  const rawNames = [];
  const seenNames = new Set();
  for (const item of cv.skills) {
    const name = item.skill;
    if (!seenNames.has(name)) {
      seenNames.add(name);
      rawNames.push(name);
    }
  }
  const skillIndex = tables.skill_index;
  const knownSkills = rawNames
    .filter((name) => skillIndex.has(name))
    .sort((a, b) => skillIndex.get(a) - skillIndex.get(b));
  const unknownSkills = rawNames.filter((name) => !skillIndex.has(name)).sort(cpCompare);

  const abstained = (reason, best = 0) => ({
    retrieval_version: cfg.retrieval_version,
    fusion_method: cfg.fusion_method,
    query_skills: knownSkills.slice(),
    unknown_skills: unknownSkills.slice(),
    candidates: [],
    abstained: true,
    abstention_reason: reason,
    best_hybrid_score: best,
    filters_applied: JSON.parse(JSON.stringify(filtersApplied)),
  });

  if (!knownSkills.length) return abstained("no_known_skills");
  if (!eligible.length) return abstained("no_candidates");

  const weights = cfg.weights === null || cfg.weights === undefined
    ? tables.ranking_weights
    : { bm25: Number(cfg.weights.bm25), vector: Number(cfg.weights.vector) };
  const weightBm25 = Number(weights.bm25);
  const weightVector = Number(weights.vector);

  const queryVector = buildQueryVector(tables, knownSkills);
  const offerVectors = eligible.map((profile) => offerVector(tables, profile));
  const cosines = offerVectors.map((vector) => cosineSimilarity(queryVector, vector));
  const qTokens = queryTokens(knownSkills, cv.preferences);
  const bm25Values = [];
  const bm25Components = [];
  const vectorComponents = [];
  eligible.forEach((profile, index) => {
    const documentTokens = offerTokens(profile);
    const rawBm25 = bm25Score(qTokens, documentTokens, tables.bm25);
    if (!isNumber(rawBm25)) fail(`puntuación BM25 no finita para la oferta ${profile.job_id}`);
    const component = rawBm25 > 0 ? rawBm25 / (1 + rawBm25) : 0;
    bm25Values.push(Number(rawBm25));
    bm25Components.push(Number(component));
    vectorComponents.push(Math.max(0, Number(cosines[index])));
  });
  const jobIds = eligible.map((profile) => profile.job_id);
  const bm25Ranks = signalRanks(bm25Values, jobIds);
  const vectorRanks = signalRanks(cosines, jobIds);
  const rrfK = Number(cfg.rrf_k);
  const scoreScale = method === "rrf"
    ? (weightBm25 + weightVector) / Number(rrfK + 1)
    : weightBm25 + weightVector;

  const candidates = eligible.map((profile, index) => {
    const rawBm25 = bm25Values[index];
    const cosine = Number(cosines[index]);
    let hybridRaw = 0;
    if (method === "rrf") {
      hybridRaw = 0;
      if (bm25Ranks[index] !== null) hybridRaw += weightBm25 / Number(rrfK + bm25Ranks[index]);
      if (vectorRanks[index] !== null) hybridRaw += weightVector / Number(rrfK + vectorRanks[index]);
    } else {
      hybridRaw = weightBm25 * bm25Components[index] + weightVector * vectorComponents[index];
    }
    if (!isNumber(hybridRaw)) fail(`puntuación híbrida no finita para la oferta ${profile.job_id}`);
    let normalizedRaw = scoreScale > 0 ? hybridRaw / scoreScale : 0;
    if (normalizedRaw < 0) normalizedRaw = 0;
    else if (normalizedRaw > 1) normalizedRaw = 1;
    return {
      job_id: profile.job_id,
      bm25_raw: roundScore(rawBm25),
      bm25_component: roundScore(bm25Components[index]),
      bm25_rank: bm25Ranks[index],
      vector_similarity: roundScore(cosine),
      vector_component: roundScore(vectorComponents[index]),
      vector_rank: vectorRanks[index],
      hybrid_score: roundScore(hybridRaw),
      hybrid_normalized: roundScore(normalizedRaw),
    };
  });
  candidates.sort((a, b) => (b.hybrid_score - a.hybrid_score) || cpCompare(a.job_id, b.job_id));
  const bestScore = candidates.length ? candidates[0].hybrid_score : 0;
  const minimum = Number(cfg.min_hybrid_score);
  if (bestScore < minimum) return abstained("insufficient_signal", bestScore);
  return {
    retrieval_version: cfg.retrieval_version,
    fusion_method: method,
    query_skills: knownSkills.slice(),
    unknown_skills: unknownSkills.slice(),
    candidates: candidates.slice(0, topN),
    abstained: false,
    abstention_reason: null,
    best_hybrid_score: bestScore,
    filters_applied: JSON.parse(JSON.stringify(filtersApplied)),
  };
}

// --- Salary -----------------------------------------------------------------
function coerceProfile(profile) {
  if (!profile || typeof profile !== "object") fail("oferta inválida: debe ser un objeto");
  const result = {
    job_id: profile.job_id,
    role_category: profile.role_category,
    skills: Array.isArray(profile.skills) ? profile.skills.slice() : [],
    seniority: profile.seniority === undefined ? null : profile.seniority,
    country: profile.country === undefined ? null : profile.country,
    work_mode: profile.work_mode === undefined ? null : profile.work_mode,
    salary_min_eur: profile.salary_min_eur === undefined ? null : profile.salary_min_eur,
    salary_max_eur: profile.salary_max_eur === undefined ? null : profile.salary_max_eur,
    posted_date: profile.posted_date === undefined ? null : profile.posted_date,
    employment_type: profile.employment_type === undefined ? null : profile.employment_type,
  };
  return result;
}

export function salaryUsable(profile) {
  const low = profile.salary_min_eur;
  const high = profile.salary_max_eur;
  if ((low === null || low === undefined) && (high === null || high === undefined)) return false;
  const endpoints = [];
  for (const value of [low, high]) {
    if (value === null || value === undefined) continue;
    if (!isNumber(value) || value < 0 || value > MAX_SALARY_EUR) return false;
    endpoints.push(Number(value));
  }
  if (low !== null && low !== undefined && high !== null && high !== undefined && low > high) return false;
  const midpoint = endpoints.length === 2 ? (endpoints[0] + endpoints[1]) / 2 : endpoints[0];
  return midpoint > 0;
}

function segmentValue(profile, field) {
  const value = profile[field];
  if (value === null || value === undefined) return UNSPECIFIED_SEGMENT;
  if (typeof value === "string") {
    const stripped = value.trim();
    return stripped || UNSPECIFIED_SEGMENT;
  }
  return String(value);
}

function median(values) {
  const ordered = values.map((value) => Number(value)).sort((a, b) => a - b);
  const count = ordered.length;
  const middle = Math.floor(count / 2);
  if (count % 2 === 1) return ordered[middle];
  return (ordered[middle - 1] + ordered[middle]) / 2;
}

export function estimateSalaryRange(offerOrProfile, offers, config = ENGINE_CONFIG.salary) {
  const target = coerceProfile(offerOrProfile);
  if (!Array.isArray(offers)) fail("ofertas inválidas: debe ser una lista de perfiles");
  const profiles = offers.map((item) => coerceProfile(item));
  const fields = config.segment_fields;
  const targetKey = fields.map((field) => segmentValue(target, field)).join("\u0000");
  const segment = profiles.filter(
    (profile) => fields.map((field) => segmentValue(profile, field)).join("\u0000") === targetKey,
  );
  const total = segment.length;
  const usable = [];
  for (const profile of segment) {
    if (!salaryUsable(profile)) continue;
    const lowRaw = profile.salary_min_eur !== null && profile.salary_min_eur !== undefined
      ? profile.salary_min_eur
      : profile.salary_max_eur;
    const highRaw = profile.salary_max_eur !== null && profile.salary_max_eur !== undefined
      ? profile.salary_max_eur
      : profile.salary_min_eur;
    usable.push([Number(lowRaw), Number(highRaw)]);
  }
  const n = usable.length;
  const coverage = roundCoverage(total > 0 ? n / total : 0);
  if (n >= config.min_offers && n > 0) {
    const lows = usable.map(([low]) => low);
    const highs = usable.map(([, high]) => high);
    const midpoints = usable.map(([low, high]) => (low + high) / 2);
    const digits = config.round_digits;
    return {
      status: "ok",
      n,
      coverage,
      min_eur: roundEur(Math.min(...lows), digits),
      median_eur: roundEur(median(midpoints), digits),
      max_eur: roundEur(Math.max(...highs), digits),
    };
  }
  const reason = n === 0 ? "no_salary_data" : "insufficient_sample";
  return { status: "abstained", n, coverage, reason };
}

// --- Ranking ----------------------------------------------------------------
function resolveMetadata(artifact, modelVersion, dataDate) {
  const { meta } = resolveArtifact(artifact);
  const resolvedVersion = modelVersion !== null && modelVersion !== undefined
    ? modelVersion
    : meta.model_version;
  if (typeof resolvedVersion !== "string" || !resolvedVersion.trim()) {
    fail("metadatos inválidos: model_version debe ser texto no vacío");
  }
  const resolvedDate = dataDate !== null && dataDate !== undefined ? dataDate : meta.data_date;
  if (parseIsoDateDays(resolvedDate) === null) {
    fail("metadatos inválidos: data_date debe ser una fecha YYYY-MM-DD");
  }
  const rankingVersion = meta.ranking_version === undefined ? null : meta.ranking_version;
  if (rankingVersion !== null && (typeof rankingVersion !== "string" || !rankingVersion.trim())) {
    fail("metadatos inválidos: ranking_version debe ser texto no vacío");
  }
  return { resolvedVersion, resolvedDate, rankingVersion };
}

function bandLabelForYears(bands, years) {
  for (const band of bands) {
    const low = Number(band.min_years);
    const high = band.max_years === null || band.max_years === undefined ? null : Number(band.max_years);
    if (years >= low && (high === null || years < high)) return band.label;
  }
  return null;
}

function seniorityComponent(cfg, cv, profile, neutral) {
  const preferences = cv.preferences || {};
  const preferred = preferences.seniority;
  let target = null;
  if (typeof preferred === "string" && preferred.trim()) {
    target = preferred.trim();
  } else if (cv.years_experience !== null && cv.years_experience !== undefined) {
    target = bandLabelForYears(cfg.seniority_bands, Number(cv.years_experience));
  }
  if (target === null) return neutral;
  let offerSeniority = profile.seniority;
  if (typeof offerSeniority !== "string" || !offerSeniority.trim()) return 0;
  offerSeniority = offerSeniority.trim();
  if (offerSeniority === target) return 1;
  const labels = new Map();
  cfg.seniority_bands.forEach((band, index) => labels.set(band.label, index));
  if (labels.has(target) && labels.has(offerSeniority)) {
    if (Math.abs(labels.get(target) - labels.get(offerSeniority)) === 1) return 0.5;
  }
  return 0;
}

function locationComponent(cv, profile, neutral) {
  const preferences = cv.preferences || {};
  const active = [];
  for (const key of ["country", "work_mode"]) {
    const preferred = preferences[key];
    if (typeof preferred === "string" && preferred.trim()) {
      active.push([profile[key], preferred.trim()]);
    }
  }
  if (!active.length) return neutral;
  let matches = 0;
  for (const [value, preferred] of active) {
    if (typeof value === "string" && value.trim() === preferred) matches += 1;
  }
  return matches / active.length;
}

function salaryComponent(cv, profile, neutral) {
  const preferences = cv.preferences || {};
  const minimum = preferences.min_salary_eur;
  if (minimum === null || minimum === undefined || !isNumber(minimum)) return neutral;
  if (!salaryUsable(profile)) return neutral;
  const effective = profile.salary_max_eur !== null && profile.salary_max_eur !== undefined
    ? profile.salary_max_eur
    : profile.salary_min_eur;
  if (!isNumber(effective)) return neutral;
  if (Number(minimum) <= 0) return 1;
  const value = Number(effective) / Number(minimum);
  if (value < 0) return 0;
  if (value > 1) return 1;
  return value;
}

function freshnessComponent(profile, asOfDays, halfLifeDays, neutral) {
  const posted = profile.posted_date;
  if (typeof posted !== "string") return neutral;
  const postedDays = parseIsoDateDays(posted);
  if (postedDays === null) return neutral;
  let ageDays = asOfDays - postedDays;
  if (ageDays < 0) ageDays = 0;
  const value = Math.pow(2, -Number(ageDays) / Number(halfLifeDays));
  if (value > 1) return 1;
  return value;
}

function evidenceReference(skill, entries) {
  if (!entries || !entries.length) return null;
  const [start, end] = entries[0];
  const reference = `${skill} @ cv[${start}:${end}]`;
  if (reference.includes("\n") || reference.includes("\r")) return null;
  if (cpLength(reference) > EVIDENCE_REFERENCE_MAX_LENGTH) return null;
  return reference;
}

export function rerank(artifact, query, retrievalResult, options = {}) {
  if (!retrievalResult || typeof retrievalResult !== "object"
    || !Array.isArray(retrievalResult.candidates)) {
    fail("resultado de retrieval inválido");
  }
  const selectedConfigs = resolveEngineConfigs(artifact, options);
  const cfg = options.rerankConfig || selectedConfigs.rerank;
  const salaryCfg = options.salaryConfig || selectedConfigs.salary;
  const resolvedTopK = options.topK === null || options.topK === undefined ? cfg.top_k : options.topK;
  if (!isInt(resolvedTopK) || resolvedTopK < 1) fail("top_k debe ser un entero >= 1");
  const cv = normalizeCvQuery(query);
  const { resolvedVersion, resolvedDate, rankingVersion } = resolveMetadata(
    artifact,
    options.modelVersion,
    options.dataDate,
  );
  const { meta } = resolveArtifact(artifact);
  const tables = options.tables || modelTables(artifact);
  const fallbackDate = options.dataDate !== null && options.dataDate !== undefined
    ? options.dataDate
    : (meta.data_date || resolvedDate);
  const asOfDays = resolveAsOf(options.asOf, fallbackDate);
  const profiles = options.offers || offersFromArtifact(artifact);
  const queryVector = buildQueryVector(tables, retrievalResult.query_skills || []);
  const profileByJob = new Map(profiles.map((profile) => [profile.job_id, profile]));

  const skillIndex = tables.skill_index;
  const knownSkills = Array.from(
    new Set((retrievalResult.query_skills || []).filter(
      (skill) => typeof skill === "string" && skillIndex.has(skill),
    )),
  ).sort((a, b) => skillIndex.get(a) - skillIndex.get(b));
  const knownSet = new Set(knownSkills);
  const evidenceEntries = new Map();
  cv.skills.forEach((item, index) => {
    const skill = item.skill;
    if (!knownSet.has(skill)) return;
    if (!evidenceEntries.has(skill)) evidenceEntries.set(skill, []);
    evidenceEntries.get(skill).push([
      Number(item.evidence.start),
      Number(item.evidence.end),
      index,
    ]);
  });
  for (const entries of evidenceEntries.values()) {
    entries.sort((a, b) => a[0] - b[0] || a[1] - b[1] || a[2] - b[2]);
  }
  const spans = [];
  const seenSpans = new Set();
  for (const skill of knownSkills) {
    for (const [start, end] of evidenceEntries.get(skill) || []) {
      const key = `${skill}\u0000${start}\u0000${end}`;
      if (seenSpans.has(key)) continue;
      seenSpans.add(key);
      spans.push({ skill, start, end });
    }
  }

  const abstainedResult = (reason) => ({
    model_version: resolvedVersion,
    data_date: resolvedDate,
    ranking_version: rankingVersion,
    retrieval_version: retrievalResult.retrieval_version,
    rerank_version: cfg.rerank_version,
    salary_version: salaryCfg.salary_version,
    top_k: resolvedTopK,
    abstained: true,
    abstention_reason: reason,
    recommendations: [],
    cv_skill_spans: spans.map((item) => ({ ...item })),
  });

  if (retrievalResult.abstained || !retrievalResult.candidates.length) {
    let reason = retrievalResult.abstention_reason;
    if (reason === null || reason === undefined) reason = "insufficient_signal";
    return abstainedResult(reason);
  }
  if (!knownSkills.length) return abstainedResult("no_known_skills");

  const applyUrls = options.applyUrls === undefined ? null : options.applyUrls;
  if (applyUrls !== null && (typeof applyUrls !== "object" || Array.isArray(applyUrls))) {
    fail("apply_urls inválido: debe ser un mapa job_id -> texto");
  }
  const candidates = retrievalResult.candidates.slice();
  const candidateProfiles = [];
  for (const candidate of candidates) {
    if (!candidate || typeof candidate !== "object") {
      fail("candidato de retrieval inválido: debe ser un objeto JSON");
    }
    const jobId = candidate.job_id;
    if (typeof jobId !== "string" || !profileByJob.has(jobId)) {
      fail("resultado de retrieval incoherente: oferta no encontrada en el corpus");
    }
    if (!isNumber(candidate.hybrid_normalized)) {
      fail("candidato de retrieval inválido: falta hybrid_normalized");
    }
    candidateProfiles.push(profileByJob.get(jobId));
  }

  const roleVectors = candidateProfiles.map((profile) => {
    const position = tables.role_index.get(profile.role_category);
    return position === undefined ? null : tables.role_vectors[position];
  });
  const roleCosines = roleVectors.map((vector) => cosineSimilarity(queryVector, vector));
  const weights = cfg.weights;
  const neutral = roundComponent(cfg.neutral_component);
  const halfLife = Number(cfg.freshness_half_life_days);
  const scored = [];
  candidates.forEach((candidate, index) => {
    const profile = candidateProfiles[index];
    const offerSkillSet = new Set(profile.skills);
    const matchedNames = knownSkills.filter((skill) => offerSkillSet.has(skill));
    const missingNames = Array.from(offerSkillSet)
      .filter((skill) => !knownSet.has(skill))
      .sort((a, b) => {
        const ia = skillIndex.has(a) ? skillIndex.get(a) : skillIndex.size;
        const ib = skillIndex.has(b) ? skillIndex.get(b) : skillIndex.size;
        return (ia - ib) || cpCompare(a, b);
      });
    const matchedComponent = knownSkills.length ? matchedNames.length / knownSkills.length : 0;
    const missingComponent = offerSkillSet.size ? missingNames.length / offerSkillSet.size : 0;
    const rawComponents = {
      hybrid: Number(candidate.hybrid_normalized),
      skills_matched: matchedComponent,
      skills_missing: missingComponent,
      role: Math.max(0, Number(roleCosines[index])),
      seniority: seniorityComponent(cfg, cv, profile, neutral),
      location: locationComponent(cv, profile, neutral),
      salary: salaryComponent(cv, profile, neutral),
      freshness: freshnessComponent(profile, asOfDays, halfLife, neutral),
    };
    const breakdown = { version: cfg.rerank_version };
    let total = 0;
    for (const key of WEIGHT_KEYS) {
      const component = roundComponent(rawComponents[key]);
      const contribution = roundScore(Number(weights[key]) * component);
      breakdown[key] = contribution;
      total += contribution;
    }
    total = roundScore(total);
    breakdown.total = total;
    scored.push({
      job_id: profile.job_id,
      profile,
      score: total,
      score_breakdown: breakdown,
      matched_skills: matchedNames,
      missing_skills: missingNames,
    });
  });
  scored.sort((a, b) => (b.score - a.score) || cpCompare(a.job_id, b.job_id));

  const recommendations = [];
  for (let index = 0; index < Math.min(resolvedTopK, scored.length); index += 1) {
    const entry = scored[index];
    const rank = index + 1;
    const matchedItems = entry.matched_skills.map((skill) => {
      const item = { skill, offer_field: "skills" };
      const reference = evidenceReference(skill, evidenceEntries.get(skill));
      if (reference !== null) item.cv_evidence_redacted = reference;
      return item;
    });
    let applyUrl = null;
    if (applyUrls !== null) {
      const rawUrl = applyUrls[entry.job_id];
      if (rawUrl !== undefined && rawUrl !== null) {
        if (typeof rawUrl !== "string" || !rawUrl.trim()) {
          fail("apply_urls inválido: la URL debe ser texto no vacío");
        }
        if (rawUrl.includes("\n") || rawUrl.includes("\r")) {
          fail("apply_urls inválido: la URL no puede tener saltos de línea");
        }
        applyUrl = rawUrl.trim();
      }
    }
    const salaryRange = estimateSalaryRange(entry.profile, profiles, salaryCfg);
    recommendations.push({
      rank,
      job_id: entry.job_id,
      score: entry.score,
      score_breakdown: { ...entry.score_breakdown },
      matched_skills: matchedItems,
      missing_skills: entry.missing_skills.slice(),
      salary_range: salaryRange,
      apply_url: applyUrl,
      model_version: resolvedVersion,
      data_date: resolvedDate,
    });
  }
  return {
    model_version: resolvedVersion,
    data_date: resolvedDate,
    ranking_version: rankingVersion,
    retrieval_version: retrievalResult.retrieval_version,
    rerank_version: cfg.rerank_version,
    salary_version: salaryCfg.salary_version,
    top_k: resolvedTopK,
    abstained: false,
    abstention_reason: null,
    recommendations,
    cv_skill_spans: spans.map((item) => ({ ...item })),
  };
}

// --- Report -----------------------------------------------------------------
export function buildReport(artifact, query, options = {}) {
  const selectedConfigs = resolveEngineConfigs(artifact, options);
  const retrievalCfg = options.retrievalConfig || selectedConfigs.retrieval;
  const rerankCfg = options.rerankConfig || selectedConfigs.rerank;
  const effectiveTopK = options.topK === null || options.topK === undefined
    ? rerankCfg.top_k
    : options.topK;
  if (!isInt(effectiveTopK) || effectiveTopK < 1) fail("top_k debe ser un entero >= 1");
  let resolvedRetrievalTopN;
  if (options.retrievalTopN === null || options.retrievalTopN === undefined) {
    resolvedRetrievalTopN = Math.max(retrievalCfg.default_top_n, effectiveTopK);
  } else {
    if (!isInt(options.retrievalTopN) || options.retrievalTopN < 1) {
      fail("retrieval_top_n debe ser un entero >= 1");
    }
    if (options.retrievalTopN < effectiveTopK) {
      fail("retrieval_top_n debe ser >= top_k para poder devolver top_k recomendaciones");
    }
    resolvedRetrievalTopN = options.retrievalTopN;
  }
  const tables = options.tables || modelTables(artifact);
  const profiles = options.offers || offersFromArtifact(artifact);
  const retrievalResult = retrieve(artifact, query, {
    offers: profiles,
    tables,
    filters: options.filters,
    topN: resolvedRetrievalTopN,
    retrievalConfig: options.retrievalConfig || selectedConfigs.retrieval,
  });
  const rankingResult = rerank(artifact, query, retrievalResult, {
    offers: profiles,
    tables,
    topK: options.topK,
    asOf: options.asOf,
    applyUrls: options.applyUrls,
    modelVersion: options.modelVersion,
    dataDate: options.dataDate,
    rerankConfig: options.rerankConfig || selectedConfigs.rerank,
    salaryConfig: options.salaryConfig || selectedConfigs.salary,
  });
  return {
    report_version: "report_v1",
    model_version: rankingResult.model_version,
    data_date: rankingResult.data_date,
    ranking_version: rankingResult.ranking_version,
    retrieval_version: rankingResult.retrieval_version,
    rerank_version: rankingResult.rerank_version,
    salary_version: rankingResult.salary_version,
    top_k: rankingResult.top_k,
    abstained: rankingResult.abstained,
    reason: rankingResult.abstention_reason,
    recommendations: rankingResult.recommendations,
    skill_spans: rankingResult.cv_skill_spans,
  };
}

// --- Public facade ----------------------------------------------------------
export function createRecommender(artifact, options = {}) {
  validateArtifactBasics(artifact);
  const taxonomy = buildTaxonomy(artifact);
  const tables = modelTables(artifact);
  const profiles = offersFromArtifact(artifact);
  const meta = {
    model_version: artifact.model_version,
    data_date: artifact.data_date,
    ranking_version: artifact.ranking_version || null,
    schema_version: artifact.schema_version,
    taxonomy_version: artifact.taxonomy_version,
    thresholds_version: artifact.thresholds_version,
    gate_status: artifact.gate_status,
  };
  return {
    artifact,
    taxonomy,
    tables,
    profiles,
    meta,
    extract(cvText) {
      const redacted = redactPii(cvText);
      return extractCv(redacted, taxonomy);
    },
    recommend(cvText, runOptions = {}) {
      const redacted = redactPii(cvText);
      const extraction = extractCv(redacted, taxonomy);
      const query = extractionToCvQuery(extraction);
      const report = buildReport(artifact, query, {
        ...options,
        ...runOptions,
        tables,
        offers: profiles,
      });
      return { extraction, report };
    },
  };
}
