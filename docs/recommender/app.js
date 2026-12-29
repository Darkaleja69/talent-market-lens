/**
 * Public CV recommender page controller (spec 017, T-11).
 *
 * Reads the CV only in memory (textarea or local file), never sends it over
 * the network, never writes it to browser storage and never echoes its raw
 * text: the DOM only shows canonical skills, offsets and offer data. All
 * calculations run in the browser with the published artifact.
 */
import { createRecommender, validateArtifactBasics } from "./engine.js";
import { loadArtifact, loadExportMeta, loadPresentation } from "./data.js";

const LANGUAGE_LABELS = new Map([
  ["es", "español"],
  ["en", "inglés"],
]);

const ABSTENTION_REASONS = new Map([
  ["no_known_skills", "no se han detectado skills del catálogo en el CV"],
  ["no_candidates", "ninguna oferta del modelo cumple los filtros"],
  ["insufficient_signal", "la señal del CV es insuficiente para ordenar ofertas"],
]);

const SALARY_ABSTENTION_REASONS = new Map([
  ["no_salary_data", "sin datos salariales en el segmento"],
  ["insufficient_sample", "muestra insuficiente en el segmento"],
]);

const BREAKDOWN_LABELS = new Map([
  ["hybrid", "híbrido"],
  ["skills_matched", "skills coincidentes"],
  ["skills_missing", "skills ausentes"],
  ["role", "rol"],
  ["seniority", "senioridad"],
  ["location", "ubicación"],
  ["salary", "salario"],
  ["freshness", "frescura"],
  ["total", "total"],
]);

const MAX_PDF_BYTES = 5 * 1024 * 1024;

const dom = {
  modelMeta: document.getElementById("model-meta"),
  textarea: document.getElementById("cv-text"),
  file: document.getElementById("cv-file"),
  analyze: document.getElementById("analyze"),
  clear: document.getElementById("clear"),
  status: document.getElementById("status"),
  notices: document.getElementById("notices"),
  results: document.getElementById("results"),
  summary: document.getElementById("summary"),
  skills: document.getElementById("skills"),
  recommendations: document.getElementById("recommendations"),
};

const state = {
  recommender: null,
  profileByJob: new Map(),
  exportMeta: null,
  presentation: { offersByJob: new Map(), applyUrls: null, notice: null },
  loadNotices: [],
};

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = text;
  return node;
}

function showNotice(kind, text) {
  const notice = el("p", `notice notice--${kind}`, text);
  dom.notices.appendChild(notice);
  return notice;
}

function isPdfHeader(bytes) {
  let index = 0;
  if (bytes.length >= 3 && bytes[0] === 0xef && bytes[1] === 0xbb && bytes[2] === 0xbf) index = 3;
  while (index < bytes.length && [0x20, 0x09, 0x0d, 0x0a].includes(bytes[index])) index += 1;
  const header = [0x25, 0x50, 0x44, 0x46, 0x2d];
  if (index + header.length > bytes.length) return false;
  return header.every((byte, offset) => bytes[index + offset] === byte);
}

function formatNumber(value) {
  if (typeof value !== "number" || !Number.isFinite(value)) return String(value);
  if (Number.isInteger(value)) return String(value);
  return String(value);
}

function formatPercent(value) {
  if (typeof value !== "number" || !Number.isFinite(value)) return "—";
  return `${(value * 100).toFixed(1).replace(".", ",")} %`;
}

function formatDate(value) {
  if (typeof value !== "string" || !value) return "—";
  return value;
}

function safeHttpUrl(value) {
  if (typeof value !== "string" || !value.trim()) return null;
  if (value.includes("\n") || value.includes("\r")) return null;
  try {
    const parsed = new URL(value.trim());
    if (parsed.protocol === "http:" || parsed.protocol === "https:") return parsed.href;
  } catch (error) {
    return null;
  }
  return null;
}

function addDefinition(list, label, value) {
  const wrapper = el("div");
  wrapper.appendChild(el("dt", null, label));
  const dd = el("dd", null, value);
  wrapper.appendChild(dd);
  list.appendChild(wrapper);
}

function renderSummary(extraction, report) {
  dom.summary.replaceChildren();
  dom.summary.appendChild(el("h2", null, "Resumen"));
  const list = el("dl", "summary-grid");
  addDefinition(list, "Versión del modelo", report.model_version);
  addDefinition(list, "Fecha de datos del modelo", formatDate(report.data_date));
  if (state.exportMeta && state.exportMeta.data_date) {
    addDefinition(list, "Fecha de datos del export", formatDate(state.exportMeta.data_date));
  }
  addDefinition(
    list,
    "Versiones",
    `ranking=${report.ranking_version ?? "—"} · retrieval=${report.retrieval_version} · rerank=${report.rerank_version} · salary=${report.salary_version}`,
  );
  addDefinition(list, "Idioma detectado", LANGUAGE_LABELS.get(extraction.language) || "no determinado");
  addDefinition(
    list,
    "Skills detectadas",
    `${extraction.skills.length} (tasa de desconocidas: ${formatPercent(extraction.unknownRate)})`,
  );
  if (report.abstained) {
    addDefinition(list, "Estado", `abstención: ${ABSTENTION_REASONS.get(report.reason) || report.reason || "sin señal suficiente"}`);
  } else {
    addDefinition(list, "Estado", `${report.recommendations.length} recomendación(es) de ${report.top_k}`);
  }
  dom.summary.appendChild(list);
}

function renderSkills(extraction) {
  dom.skills.replaceChildren();
  dom.skills.appendChild(el("h2", null, "Skills detectadas en el CV"));
  if (!extraction.skills.length) {
    dom.skills.appendChild(el("p", null, "No se han detectado skills del catálogo en el CV."));
    return;
  }
  const list = el("ul", "skill-list");
  for (const item of extraction.skills) {
    const tag = el("li", "skill-tag");
    tag.appendChild(el("span", null, item.skill));
    tag.appendChild(document.createTextNode(" "));
    tag.appendChild(el("span", "skill-ref", `@ cv[${item.start}:${item.end}]`));
    list.appendChild(tag);
  }
  dom.skills.appendChild(list);
}

function renderRecommendation(recommendation) {
  const article = el("article", "recommendation");
  const offer = state.presentation.offersByJob.get(recommendation.job_id) || null;
  const profile = state.profileByJob.get(recommendation.job_id) || null;

  const head = el("div", "recommendation__head");
  const title = el("h3", "recommendation__title");
  title.appendChild(el("span", "recommendation__rank", `#${recommendation.rank}`));
  title.appendChild(document.createTextNode(offer && offer.title ? offer.title : `Oferta ${recommendation.job_id}`));
  head.appendChild(title);
  head.appendChild(el("span", "recommendation__score", formatNumber(recommendation.score)));
  article.appendChild(head);

  if (offer && offer.company_name) {
    article.appendChild(el("p", "recommendation__company", offer.company_name));
  }

  const metaParts = [`job_id=${recommendation.job_id}`];
  const role = profile ? profile.role_category : null;
  if (role) metaParts.push(role);
  const seniority = (profile && profile.seniority) || (offer && offer.experience_level);
  if (seniority) metaParts.push(seniority);
  const country = (profile && profile.country) || (offer && offer.location_country);
  if (country) metaParts.push(country);
  const workMode = (profile && profile.work_mode) || (offer && offer.work_mode);
  if (workMode) metaParts.push(workMode);
  const employment = profile && profile.employment_type;
  if (employment) metaParts.push(employment);
  const posted = (profile && profile.posted_date) || (offer && offer.posted_date);
  if (posted) metaParts.push(`publicada ${posted}`);
  if (offer && offer.location_city) metaParts.push(offer.location_city);
  article.appendChild(el("p", "recommendation__meta", metaParts.join(" · ")));

  const matchedBlock = el("div", "recommendation__block");
  matchedBlock.appendChild(el("h4", null, "Skills coincidentes"));
  if (recommendation.matched_skills.length) {
    const list = el("ul", "chips");
    for (const item of recommendation.matched_skills) {
      const detail = [item.offer_field];
      if (item.cv_evidence_redacted) detail.push(item.cv_evidence_redacted);
      list.appendChild(el("li", null, `${item.skill} (${detail.join(", ")})`));
    }
    matchedBlock.appendChild(list);
  } else {
    matchedBlock.appendChild(el("p", null, "Ninguna"));
  }
  article.appendChild(matchedBlock);

  const missingBlock = el("div", "recommendation__block");
  missingBlock.appendChild(el("h4", null, "Skills ausentes en el CV"));
  if (recommendation.missing_skills.length) {
    const list = el("ul", "chips");
    for (const skill of recommendation.missing_skills) {
      list.appendChild(el("li", "chip--missing", skill));
    }
    missingBlock.appendChild(list);
  } else {
    missingBlock.appendChild(el("p", null, "Ninguna"));
  }
  article.appendChild(missingBlock);

  const breakdownBlock = el("div", "recommendation__block");
  breakdownBlock.appendChild(el("h4", null, "Desglose de puntuación"));
  const breakdown = el("dl", "breakdown");
  const keys = Object.keys(recommendation.score_breakdown).sort();
  for (const key of keys) {
    const label = BREAKDOWN_LABELS.get(key) ? `${BREAKDOWN_LABELS.get(key)} (${key})` : key;
    const row = el("div");
    row.appendChild(el("dt", null, label));
    row.appendChild(el("dd", null, String(recommendation.score_breakdown[key])));
    breakdown.appendChild(row);
  }
  breakdownBlock.appendChild(breakdown);
  article.appendChild(breakdownBlock);

  const salaryBlock = el("div", "recommendation__block");
  salaryBlock.appendChild(el("h4", null, "Salario estimado del segmento"));
  const salary = recommendation.salary_range;
  if (salary && salary.status === "ok") {
    salaryBlock.appendChild(
      el(
        "p",
        "salary",
        `Rango: ${formatNumber(salary.min_eur)}–${formatNumber(salary.max_eur)} EUR · mediana ${formatNumber(salary.median_eur)} EUR · n=${salary.n} · cobertura=${formatNumber(salary.coverage)}`,
      ),
    );
  } else if (salary) {
    const reason = SALARY_ABSTENTION_REASONS.get(salary.reason) || salary.reason;
    salaryBlock.appendChild(
      el(
        "p",
        "salary salary--abstained",
        `Abstención salarial: ${reason} (motivo=${salary.reason}, n=${salary.n}, cobertura=${formatNumber(salary.coverage)})`,
      ),
    );
  } else {
    salaryBlock.appendChild(el("p", "salary salary--abstained", "Salario no disponible."));
  }
  article.appendChild(salaryBlock);

  const url = safeHttpUrl(recommendation.apply_url);
  const linkParagraph = el("p", "recommendation__link");
  if (url) {
    const link = el("a", null, "Ver oferta original");
    link.href = url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    linkParagraph.appendChild(link);
  } else {
    linkParagraph.textContent = state.presentation.notice
      ? "Enlace no disponible (sin export de presentación)."
      : "Enlace de aplicación no disponible.";
  }
  article.appendChild(linkParagraph);
  return article;
}

function renderResults(extraction, report) {
  dom.results.hidden = false;
  renderSummary(extraction, report);
  renderSkills(extraction);
  dom.recommendations.replaceChildren();
  if (report.abstained) {
    const card = el("section", "card");
    card.appendChild(el("h2", null, "Sin recomendaciones (abstención)"));
    const reason = ABSTENTION_REASONS.get(report.reason) || report.reason || "sin señal suficiente";
    card.appendChild(el("p", "notice notice--warn", `No se muestran ofertas: ${reason}.`));
    dom.recommendations.appendChild(card);
    return;
  }
  for (const recommendation of report.recommendations) {
    dom.recommendations.appendChild(renderRecommendation(recommendation));
  }
}

function resetResults() {
  dom.results.hidden = true;
  dom.summary.replaceChildren();
  dom.skills.replaceChildren();
  dom.recommendations.replaceChildren();
}

async function readCvInput() {
  const file = dom.file.files && dom.file.files[0];
  if (file) {
    const name = (file.name || "").toLowerCase();
    const isPdfName = name.endsWith(".pdf");
    if (isPdfName && file.size > MAX_PDF_BYTES) {
      throw new Error("el PDF supera el límite de 5 MiB");
    }
    let bytes;
    try {
      bytes = new Uint8Array(await file.arrayBuffer());
    } catch (error) {
      throw new Error("no se pudo leer el CV (fichero no accesible)");
    }
    if (!bytes.length) throw new Error("el CV está vacío");
    const treatAsPdf = isPdfName || (!name.endsWith(".txt") && isPdfHeader(bytes));
    if (treatAsPdf) {
      const { extractPdfText } = await import("./pdf_text.js");
      return extractPdfText(bytes);
    }
    let text;
    try {
      text = new TextDecoder("utf-8", { fatal: true }).decode(bytes);
    } catch (error) {
      throw new Error("el CV no está en UTF-8 válido");
    }
    if (!text.trim()) throw new Error("el CV no contiene texto utilizable");
    return text;
  }
  const text = dom.textarea.value;
  if (typeof text !== "string" || !text.trim()) {
    throw new Error("introduce el texto de tu CV o elige un fichero");
  }
  return text;
}

async function handleAnalyze() {
  if (!state.recommender) return;
  dom.analyze.disabled = true;
  dom.status.textContent = "Procesando el CV en tu navegador…";
  dom.notices.replaceChildren();
  for (const item of state.loadNotices) showNotice(item.kind, item.text);
  try {
    let cvText = await readCvInput();
    const { extraction, report } = state.recommender.recommend(cvText, {
      applyUrls: state.presentation.applyUrls,
    });
    cvText = null;
    renderResults(extraction, report);
    dom.status.textContent = "Análisis completado en tu navegador. El CV no se ha enviado ni guardado.";
  } catch (error) {
    resetResults();
    dom.status.textContent = "";
    const message = error && typeof error.message === "string" && error.message
      ? error.message
      : "no se pudo procesar el CV";
    showNotice("error", `No se pudo analizar el CV: ${message}.`);
  } finally {
    dom.analyze.disabled = false;
  }
}

function handleClear() {
  dom.textarea.value = "";
  dom.file.value = "";
  dom.status.textContent = "";
  dom.notices.replaceChildren();
  for (const item of state.loadNotices) showNotice(item.kind, item.text);
  resetResults();
}

async function init() {
  dom.analyze.disabled = true;
  dom.status.textContent = "Cargando modelo y datos públicos…";
  const [artifactResult, exportMetaResult, presentationResult] = await Promise.allSettled([
    loadArtifact(),
    loadExportMeta(),
    loadPresentation(),
  ]);
  if (artifactResult.status === "rejected") {
    dom.modelMeta.textContent = "Modelo no disponible";
    dom.status.textContent = "";
    showNotice(
      "error",
      `No se pudo cargar el modelo público: ${artifactResult.reason && artifactResult.reason.message ? artifactResult.reason.message : "error de carga"}.`,
    );
    return;
  }
  try {
    validateArtifactBasics(artifactResult.value);
    state.recommender = createRecommender(artifactResult.value);
    state.profileByJob = new Map(state.recommender.profiles.map((profile) => [profile.job_id, profile]));
  } catch (error) {
    dom.modelMeta.textContent = "Modelo no disponible";
    dom.status.textContent = "";
    showNotice("error", `El artefacto público no es válido: ${error.message}.`);
    return;
  }
  state.exportMeta = exportMetaResult.status === "fulfilled" ? exportMetaResult.value : null;
  if (presentationResult.status === "fulfilled") {
    state.presentation = presentationResult.value;
  }
  const meta = state.recommender.meta;
  const exportSuffix = state.exportMeta && state.exportMeta.data_date
    ? ` · export ${state.exportMeta.data_date}`
    : "";
  dom.modelMeta.textContent = `Modelo ${meta.model_version} · datos ${meta.data_date}${exportSuffix}`;
  if (state.presentation.notice) {
    state.loadNotices.push({ kind: "warn", text: state.presentation.notice });
  }
  if (!state.exportMeta) {
    state.loadNotices.push({
      kind: "warn",
      text: "No se pudieron cargar los metadatos del export (meta.json); se muestran los datos del artefacto.",
    });
  }
  for (const item of state.loadNotices) showNotice(item.kind, item.text);
  dom.status.textContent = "Listo. Pega el texto de tu CV o elige un fichero.";
  dom.analyze.disabled = false;
}

dom.analyze.addEventListener("click", handleAnalyze);
dom.clear.addEventListener("click", handleClear);
init();
