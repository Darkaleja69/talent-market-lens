/**
 * Same-origin data loading for the public recommender (spec 017, T-11).
 *
 * Only fixed relative site files are requested: the published artifact, the
 * export metadata and the public export presentation Parquet (`fact_offers`).
 * The CV never enters this module: no request URL, query, body, fragment or
 * storage API receives it. Missing export presentation data degrades
 * gracefully with a notice; the recommendation engine only needs the artifact.
 */
import { parseParquet } from "./parquet.js";

export const ARTIFACT_MAX_BYTES = 2 * 1024 * 1024;
export const DATA_URLS = {
  artifact: new URL("../data/recommender.json", import.meta.url).href,
  meta: new URL("../data/meta.json", import.meta.url).href,
  fact_offers: new URL("../data/fact_offers.parquet", import.meta.url).href,
};

async function fetchBytesFixed(url, label) {
  let response;
  try {
    response = await fetch(url, {
      method: "GET",
      credentials: "omit",
      cache: "no-cache",
      redirect: "error",
    });
  } catch (error) {
    throw new Error(`no se pudo descargar ${label}`);
  }
  if (!response.ok) {
    throw new Error(`no se pudo descargar ${label} (HTTP ${response.status})`);
  }
  try {
    return new Uint8Array(await response.arrayBuffer());
  } catch (error) {
    throw new Error(`no se pudo leer ${label}`);
  }
}

export async function loadArtifact() {
  const bytes = await fetchBytesFixed(DATA_URLS.artifact, "el artefacto del recomendador");
  if (!bytes.length) throw new Error("el artefacto del recomendador está vacío");
  if (bytes.length > ARTIFACT_MAX_BYTES) {
    throw new Error("el artefacto del recomendador supera el tamaño máximo de 2 MiB");
  }
  let text;
  try {
    text = new TextDecoder("utf-8", { fatal: true }).decode(bytes);
  } catch (error) {
    throw new Error("el artefacto del recomendador no está en UTF-8 válido");
  }
  try {
    const payload = JSON.parse(text);
    if (!payload || typeof payload !== "object" || Array.isArray(payload)) {
      throw new Error("objeto");
    }
    return payload;
  } catch (error) {
    throw new Error("el artefacto del recomendador no es un JSON válido");
  }
}

export async function loadExportMeta() {
  try {
    const bytes = await fetchBytesFixed(DATA_URLS.meta, "el meta.json del export");
    const payload = JSON.parse(new TextDecoder("utf-8").decode(bytes));
    return payload && typeof payload === "object" && !Array.isArray(payload) ? payload : null;
  } catch (error) {
    return null;
  }
}

function optionalText(value) {
  if (typeof value !== "string") return null;
  const trimmed = value.trim();
  return trimmed || null;
}

function buildPresentation(columns) {
  const required = ["job_id", "job_url", "title", "company_name"];
  for (const name of required) {
    if (!(name in columns)) {
      throw new Error(`falta la columna ${name}`);
    }
  }
  const offersByJob = new Map();
  const applyUrls = {};
  const rowCount = columns.job_id.length;
  for (let index = 0; index < rowCount; index += 1) {
    const jobId = columns.job_id[index];
    if (typeof jobId !== "string" || !jobId) continue;
    const jobUrl = optionalText(columns.job_url ? columns.job_url[index] : null);
    const offer = {
      job_id: jobId,
      job_url: jobUrl,
      title: optionalText(columns.title[index]),
      company_name: optionalText(columns.company_name[index]),
      location_city: columns.location_city ? optionalText(columns.location_city[index]) : null,
      location_region: columns.location_region ? optionalText(columns.location_region[index]) : null,
      location_country: columns.location_country ? optionalText(columns.location_country[index]) : null,
      posted_date: columns.posted_date ? optionalText(columns.posted_date[index]) : null,
      work_mode: columns.WorkModeBucket ? optionalText(columns.WorkModeBucket[index]) : null,
      experience_level: columns.experience_level ? optionalText(columns.experience_level[index]) : null,
      salary_min_eur: columns.SalaryMinAnnual_EUR ? columns.SalaryMinAnnual_EUR[index] : null,
      salary_max_eur: columns.SalaryMaxAnnual_EUR ? columns.SalaryMaxAnnual_EUR[index] : null,
    };
    offersByJob.set(jobId, offer);
    if (jobUrl && !jobUrl.includes("\n") && !jobUrl.includes("\r")) {
      applyUrls[jobId] = jobUrl;
    }
  }
  return { offersByJob, applyUrls };
}

export async function loadPresentation() {
  try {
    const bytes = await fetchBytesFixed(DATA_URLS.fact_offers, "el export de presentación (fact_offers)");
    const table = parseParquet(bytes);
    const { offersByJob, applyUrls } = buildPresentation(table.columns);
    return {
      offersByJob,
      applyUrls,
      notice: null,
    };
  } catch (error) {
    return {
      offersByJob: new Map(),
      applyUrls: null,
      notice: "No se pudo cargar el export de presentación (fact_offers); se muestran los datos del artefacto.",
    };
  }
}
