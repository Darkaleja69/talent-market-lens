/**
 * Deterministic ES/EN CV text normalization, PII redaction and skill extraction.
 *
 * Pure ES module (no DOM, no network, no storage). Mirrors the core Python
 * modules `taxonomy.py` and `extract.py` (spec 017, T-03/T-09/T-10) so the
 * public page can run in the browser with golden parity. The taxonomy and
 * alias map come from the published artifact (`model.skill_vocab` and
 * `model.skill_aliases`); case-sensitive canonical forms (v1: Go, R) are
 * derived from the artifact by the same rule as the core taxonomy.
 */

const SNIPPET_MAX_LENGTH = 120;
const LANGUAGE_CODES = ["es", "en"];

const MARKERS = new Map([
  ["URL", "[URL]"],
  ["EMAIL", "[EMAIL]"],
  ["ID", "[ID]"],
  ["PHONE", "[PHONE]"],
]);

// --- Code-point aware helpers (Python indices are code points) -------------
export function cpLength(text) {
  let count = 0;
  for (const _char of text) count += 1;
  return count;
}

export function cpSlice(text, start, end) {
  return Array.from(text).slice(start, end).join("");
}

function utf16ToCpIndex(text, utf16Index) {
  if (utf16Index <= 0) return 0;
  return cpLength(text.slice(0, utf16Index));
}

function charsSlice(chars, start, end) {
  return chars.slice(start, end).join("");
}

export function cpCompare(left, right) {
  const a = Array.from(left);
  const b = Array.from(right);
  const limit = Math.min(a.length, b.length);
  for (let i = 0; i < limit; i += 1) {
    if (a[i] !== b[i]) return a[i] < b[i] ? -1 : 1;
  }
  if (a.length === b.length) return 0;
  return a.length < b.length ? -1 : 1;
}

function isUnicodeSpace(char) {
  return /^\s$/u.test(char);
}

// --- Normalization ----------------------------------------------------------
export function normalizeText(text) {
  if (typeof text !== "string") {
    throw new TypeError("el texto debe ser una cadena");
  }
  const decomposed = text.normalize("NFKD");
  let stripped = "";
  for (const char of decomposed) {
    if (!/\p{M}/u.test(char)) stripped += char;
  }
  return stripped.toLowerCase().replace(/\s+/gu, " ").trim();
}

export function normalizeWithOffsets(text) {
  if (typeof text !== "string") {
    throw new TypeError("el texto debe ser una cadena");
  }
  const originalChars = Array.from(text);
  const chars = [];
  const starts = [];
  const ends = [];
  for (let index = 0; index < originalChars.length; index += 1) {
    const decomposed = originalChars[index].normalize("NFKD");
    let stripped = "";
    for (const char of decomposed) {
      if (!/\p{M}/u.test(char)) stripped += char;
    }
    for (const lowered of Array.from(stripped.toLowerCase())) {
      chars.push(lowered);
      starts.push(index);
      ends.push(index + 1);
    }
  }
  const outChars = [];
  const outStarts = [];
  const outEnds = [];
  for (let index = 0; index < chars.length; index += 1) {
    const char = chars[index];
    if (isUnicodeSpace(char)) {
      if (!outChars.length) continue;
      if (outChars[outChars.length - 1] === " ") {
        outEnds[outEnds.length - 1] = ends[index];
      } else {
        outChars.push(" ");
        outStarts.push(starts[index]);
        outEnds.push(ends[index]);
      }
    } else {
      outChars.push(char);
      outStarts.push(starts[index]);
      outEnds.push(ends[index]);
    }
  }
  if (outChars.length && outChars[outChars.length - 1] === " ") {
    outChars.pop();
    outStarts.pop();
    outEnds.pop();
  }
  return {
    normalized: outChars.join(""),
    starts: outStarts,
    ends: outEnds,
  };
}

// --- Redaction patterns -----------------------------------------------------
// Unicode-aware word boundaries close to Python's `\w` semantics.
const W_START = "(?<![\\p{L}\\p{N}_])";
const EMAIL_SOURCE = "[A-Za-z0-9._%+\\-]+@[A-Za-z0-9.\\-]+\\.[A-Za-z]{2,}";
const URL_SOURCE = [
  "(?:",
  `${W_START}(?:https?|ftp)://[^\\s<>()\\[\\]{}\"']+`,
  `|${W_START}www\\.[^\\s<>()\\[\\]{}\"']+`,
  `|${W_START}(?:www\\.)?(?:linkedin|github|gitlab)\\.com/[^\\s<>()\\[\\]{}\"']+`,
  `|${W_START}mailto:[^\\s<>()\\[\\]{}\"']+`,
  ")",
].join("");

function redactionPatterns() {
  return [
    ["URL", new RegExp(URL_SOURCE, "giu")],
    ["EMAIL", new RegExp(EMAIL_SOURCE, "gu")],
    ["ID", /(?<![A-Za-z0-9])\d{8}[A-Za-z](?![A-Za-z0-9])/gu],
    ["ID", /(?<![A-Za-z0-9])[XYZxyz]\d{7}[A-Za-z](?![A-Za-z0-9])/gu],
    ["ID", /(?<!\d)\d{3}-\d{2}-\d{4}(?!\d)/gu],
    ["ID", /(?<![A-Za-z0-9])[A-Za-z]{1,2}\d{7,8}(?![A-Za-z0-9])/gu],
    ["PHONE", /(?<![\p{L}\p{N}_+])\+\d{1,3}(?:[\s.\-]?\(?\d{1,4}\)?){1,5}(?!\d)/gu],
    ["PHONE", /(?<![\d.])\d{3}[\s.\-]\d{3}[\s.\-]\d{3}(?!\d)/gu],
    ["PHONE", /(?<![\d.])\d{9}(?!\d)/gu],
  ];
}

function overlaps(start, end, spans) {
  return spans.some(([spanStart, spanEnd]) => start < spanEnd && spanStart < end);
}

export function findRedactionSpans(text) {
  if (typeof text !== "string") {
    throw new TypeError("el texto debe ser una cadena");
  }
  const spans = [];
  for (const [markerKey, pattern] of redactionPatterns()) {
    for (const match of text.matchAll(pattern)) {
      let start = utf16ToCpIndex(text, match.index);
      let end = utf16ToCpIndex(text, match.index + match[0].length);
      if (markerKey === "URL") {
        const trimmed = match[0].replace(/[.,;:!?]+$/u, "");
        end = start + cpLength(trimmed);
      }
      if (end <= start) continue;
      if (overlaps(start, end, spans)) continue;
      spans.push([start, end, MARKERS.get(markerKey)]);
    }
  }
  spans.sort((a, b) => a[0] - b[0] || a[1] - b[1] || cpCompare(a[2], b[2]));
  return spans;
}

function redactedDocument(text, spans) {
  if (!spans.length) return text;
  const chars = Array.from(text);
  const parts = [];
  let position = 0;
  for (const [start, end, marker] of spans) {
    parts.push(charsSlice(chars, position, start));
    parts.push(marker);
    position = end;
  }
  parts.push(charsSlice(chars, position, chars.length));
  return parts.join("");
}

export function redactPii(text) {
  if (typeof text !== "string") {
    throw new TypeError("el texto debe ser una cadena");
  }
  return redactedDocument(text, findRedactionSpans(text));
}

function redactedPosition(position, spans) {
  let delta = 0;
  for (const [start, end, marker] of spans) {
    if (end <= position) {
      delta += cpLength(marker) - (end - start);
    } else {
      break;
    }
  }
  return position + delta;
}

// --- Snippets ---------------------------------------------------------------
function buildSnippet(redactedText, matchStart, matchEnd, maxLength = SNIPPET_MAX_LENGTH) {
  const tokens = [];
  const pattern = /\S+/gu;
  for (const match of redactedText.matchAll(pattern)) {
    const start = utf16ToCpIndex(redactedText, match.index);
    const end = start + cpLength(match[0]);
    tokens.push({ text: match[0], start, end });
  }
  if (!tokens.length) return "";
  let first = null;
  let last = null;
  tokens.forEach((token, index) => {
    if (token.end > matchStart && token.start < matchEnd) {
      if (first === null) first = index;
      last = index;
    }
  });
  const chars = Array.from(redactedText);
  if (first === null) {
    const raw = charsSlice(chars, matchStart, matchEnd);
    return Array.from(raw.split(/\s+/u).filter(Boolean).join(" "))
      .slice(0, maxLength)
      .join("");
  }
  let lo = first;
  let hi = last;
  let current = tokens.slice(lo, hi + 1).map((token) => token.text).join(" ");
  if (cpLength(current) > maxLength) {
    const raw = charsSlice(chars, matchStart, matchEnd);
    return Array.from(raw.split(/\s+/u).filter(Boolean).join(" "))
      .slice(0, maxLength)
      .join("");
  }
  for (;;) {
    let expanded = false;
    if (lo > 0) {
      const candidate = `${tokens[lo - 1].text} ${current}`;
      if (cpLength(candidate) <= maxLength) {
        lo -= 1;
        current = candidate;
        expanded = true;
      }
    }
    if (hi + 1 < tokens.length) {
      const candidate = `${current} ${tokens[hi + 1].text}`;
      if (cpLength(candidate) <= maxLength) {
        hi += 1;
        current = candidate;
        expanded = true;
      }
    }
    if (!expanded) break;
  }
  return current;
}

// --- Taxonomy derived from the artifact -------------------------------------
function escapeRegex(value) {
  return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function isWordChar(char) {
  return /[\p{L}\p{N}_]/u.test(char);
}

function aliasPattern(alias, flags = "gu") {
  const chars = Array.from(alias);
  const last = chars[chars.length - 1];
  const endBoundary = /[\p{L}\p{N}_]/u.test(last) ? "(?![\\p{L}\\p{N}_])" : "(?![\\p{L}_])";
  return new RegExp(`${W_START}${escapeRegex(alias)}${endBoundary}`, flags);
}

export function buildTaxonomy(artifact) {
  if (!artifact || typeof artifact !== "object" || !artifact.model || typeof artifact.model !== "object") {
    throw new Error("artefacto inválido: falta model");
  }
  const model = artifact.model;
  const vocab = Array.isArray(model.skill_vocab) ? model.skill_vocab : null;
  if (!vocab || !vocab.length) {
    throw new Error("artefacto inválido: model.skill_vocab debe ser una lista no vacía");
  }
  const skills = vocab.map((item, index) => {
    if (!item || typeof item.name !== "string" || !item.name.trim()) {
      throw new Error(`artefacto inválido: model.skill_vocab[${index}].name`);
    }
    return { name: item.name, category: item.category };
  });
  const skillNames = skills.map((skill) => skill.name);
  const aliases = model.skill_aliases && typeof model.skill_aliases === "object"
    ? model.skill_aliases
    : {};
  const matchableBySkill = new Map();
  const caseSensitiveForms = [];
  const caseSensitiveNormalized = new Set();
  for (const name of skillNames) {
    const norm = normalizeText(name);
    const rawList = Array.isArray(aliases[name]) ? aliases[name].filter((item) => typeof item === "string") : [];
    const hasExplicitList = Object.prototype.hasOwnProperty.call(aliases, name) && rawList.length > 0;
    if (hasExplicitList && !rawList.includes(norm)) {
      // Case-sensitive canonical form (v1: Go, R): exact-case token only.
      caseSensitiveForms.push({ form: name, canonical: name });
      caseSensitiveNormalized.add(norm);
      matchableBySkill.set(name, Array.from(new Set(rawList)).sort(cpCompare));
    } else {
      const entries = new Set(rawList);
      entries.add(norm);
      matchableBySkill.set(name, Array.from(entries).sort(cpCompare));
    }
  }
  const matchAliases = [];
  for (const canonical of skillNames) {
    for (const alias of matchableBySkill.get(canonical) || []) {
      if (caseSensitiveNormalized.has(alias)) continue;
      matchAliases.push([alias, canonical]);
    }
  }
  matchAliases.sort((a, b) => cpCompare(a[0], b[0]) || cpCompare(a[1], b[1]));
  caseSensitiveForms.sort((a, b) => cpCompare(a.form, b.form) || cpCompare(a.canonical, b.canonical));
  return {
    taxonomyVersion: artifact.taxonomy_version || "v1",
    skillNames,
    skills,
    matchAliases,
    caseSensitiveForms,
    caseSensitiveNormalized,
    matchableBySkill,
  };
}

// --- Extraction -------------------------------------------------------------
function collectCandidates(originalChars, normalized, starts, ends, taxonomy, redactionSpans) {
  const candidates = [];
  for (const [alias, canonical] of taxonomy.matchAliases) {
    if (!normalized.includes(alias)) continue;
    const pattern = aliasPattern(alias, "gu");
    for (const match of normalized.matchAll(pattern)) {
      const normStart = utf16ToCpIndex(normalized, match.index);
      const normEnd = normStart + cpLength(match[0]);
      if (normStart >= starts.length || normEnd - 1 >= ends.length) continue;
      const origStart = starts[normStart];
      const origEnd = ends[normEnd - 1];
      if (overlaps(origStart, origEnd, redactionSpans)) continue;
      candidates.push({
        start: origStart,
        end: origEnd,
        canonical,
        alias,
        matchedText: charsSlice(originalChars, origStart, origEnd),
      });
    }
  }
  for (const { form, canonical } of taxonomy.caseSensitiveForms) {
    const pattern = aliasPattern(form, "gu");
    const original = originalChars.join("");
    for (const match of original.matchAll(pattern)) {
      const origStart = utf16ToCpIndex(original, match.index);
      const origEnd = origStart + cpLength(match[0]);
      if (!caseContextOk(originalChars, origStart, origEnd, form)) continue;
      if (overlaps(origStart, origEnd, redactionSpans)) continue;
      candidates.push({
        start: origStart,
        end: origEnd,
        canonical,
        alias: normalizeText(form),
        matchedText: match[0],
      });
    }
  }
  return candidates;
}

function caseContextOk(chars, start, end, form) {
  if (cpLength(form) !== 1) return true;
  let left = start - 1;
  while (left >= 0 && isUnicodeSpace(chars[left])) left -= 1;
  let right = end;
  while (right < chars.length && isUnicodeSpace(chars[right])) right += 1;
  if (left >= 0 && chars[left] === "&") return false;
  if (right < chars.length && chars[right] === "&") return false;
  return true;
}

function selectCandidates(candidates) {
  const ordered = candidates.slice().sort((a, b) => {
    const lengthDiff = (b.end - b.start) - (a.end - a.start);
    if (lengthDiff !== 0) return lengthDiff;
    if (a.start !== b.start) return a.start - b.start;
    const canonicalDiff = cpCompare(a.canonical, b.canonical);
    if (canonicalDiff !== 0) return canonicalDiff;
    return cpCompare(a.alias, b.alias);
  });
  const selected = [];
  for (const candidate of ordered) {
    const conflict = selected.some(
      (chosen) => candidate.start < chosen.end && chosen.start < candidate.end,
    );
    if (conflict) continue;
    selected.push(candidate);
  }
  selected.sort((a, b) => (
    a.start - b.start
    || a.end - b.end
    || cpCompare(a.canonical, b.canonical)
    || cpCompare(a.alias, b.alias)
  ));
  return selected;
}

function dedupeSkills(selected, redactedText, redactionSpans) {
  const bySkill = new Map();
  for (const candidate of selected) {
    if (!bySkill.has(candidate.canonical)) bySkill.set(candidate.canonical, []);
    bySkill.get(candidate.canonical).push(candidate);
  }
  const extracted = [];
  for (const [canonical, occurrences] of bySkill.entries()) {
    const first = occurrences[0];
    const redactedStart = redactedPosition(first.start, redactionSpans);
    const redactedEnd = redactedPosition(first.end, redactionSpans);
    const snippet = buildSnippet(redactedText, redactedStart, redactedEnd);
    extracted.push({
      skill: canonical,
      start: first.start,
      end: first.end,
      snippetRedacted: snippet,
      matchedText: first.matchedText,
      normalized: first.alias,
      mentions: occurrences.length,
    });
  }
  extracted.sort((a, b) => a.start - b.start || cpCompare(a.skill, b.skill));
  return extracted;
}

// --- Language detection -----------------------------------------------------
const ES_LANGUAGE_RAW = `
  a al algo algun alguna algunas alguno algunos ante antes aqui asi aun aunque
  cada como con contra cual cuales cuando de del desde donde durante e el ella
  ellas ellos en entre era eran es esa esas ese eso esos esta estas este esto
  estos fue fueron ha han hasta hay la las le les lo los mas me mi mis mucho
  muy no nos o os otra otras otro otros para pero poco por porque que quien
  quienes se sea sean segun ser si sin sobre son su sus tambien tan tanto te
  tiene tienen todo todos tu tus un una unas uno unos y ya
  experiencia experiencias laboral profesional formacion educativo educacion
  habilidades conocimientos idiomas nivel anos ano meses empresa empresas puesto
  proyectos responsabilidades logros herramientas tecnologias datos analisis
  desarrollo gestion trabajo equipo
`.trim().split(/\s+/u);

const EN_LANGUAGE_RAW = `
  a about above after again against all am an and any are as at be because
  been before being below between both but by can could did do does doing down
  during each few for from further had has have having he her here hers herself
  him himself his how i if in into is it its itself just me more most my myself
  no nor not now of off on once only or other our ours ourselves out over own
  same she should so some such than that the their theirs them themselves then
  there these they this those through to too under until up very was we were
  what when where which while who whom why will with would you your yours
  yourself yourselves
  experience experiences professional summary profile skills education
  language languages data analysis development management team teams project
  projects responsibilities achievements tools technologies company role degree
  years year months month built designed applied managed collaboration
`.trim().split(/\s+/u);

const SHARED = new Set(ES_LANGUAGE_RAW.filter((word) => EN_LANGUAGE_RAW.includes(word)));
const ES_STOPWORDS = new Set(ES_LANGUAGE_RAW.filter((word) => !SHARED.has(word)));
const EN_STOPWORDS = new Set(EN_LANGUAGE_RAW.filter((word) => !SHARED.has(word)));

function countOccurrences(haystack, needle) {
  return haystack.split(needle).length - 1;
}

function detectLanguageFromRedacted(redactedText) {
  const normalized = normalizeText(redactedText);
  const words = normalized.match(/[a-z]+/gu) || [];
  let esScore = 0;
  let enScore = 0;
  for (const word of words) {
    if (ES_STOPWORDS.has(word)) esScore += 1;
    if (EN_STOPWORDS.has(word)) enScore += 1;
  }
  const lowered = redactedText.toLowerCase();
  esScore += countOccurrences(lowered, "ñ") + countOccurrences(lowered, "¿") + countOccurrences(lowered, "¡");
  if (esScore > enScore) return "es";
  if (enScore > esScore) return "en";
  return null;
}

export function detectLanguage(text) {
  if (typeof text !== "string") {
    throw new TypeError("el texto debe ser una cadena");
  }
  return detectLanguageFromRedacted(redactPii(text));
}

// --- Unknown technical tokens ----------------------------------------------
const CANDIDATE_STOPWORDS = new Set(`
  de la el los las un una y e o u en por para con sin del al se su sus mi mis
  tu tus que como mas muy pero porque cuando donde entre desde hasta sobre
  tambien ya ni si no the and for with of to in on at by or an as is are it
  if this that these those from not but all any can has have was were will
  your you we our their his her its they them who how why when where which
  what then than also more most each other some such about over under into
  via per using used use work working years year months month nivel level
  advanced avanzado native nativo intermediate intermedio basico basic fluent
  alto high medio medium bajo low grado degree ingenieria engineering ciencia
  science analisis analysis desarrollo development gestion management equipo
  team trabajo liderazgo leadership comunicacion communication resolucion
  problemas problem solving proyectos proyecto project perfil profile sintetico
  synthetic profesional professional ocupacion occupation objetivo objective
  formacion academica academic meritos honors referencias references
  disponibilidad availability inmediata immediate movilidad mobility
  geografica geographic datos data experiencia experience educacion education
  habilidades skills idiomas languages contacto contact nombre name direccion
  address puesto cargo empresa company logros achievements certificaciones
  certifications herramientas tools tecnologias technologies otros other
  curriculum vitae cv email mail telefono phone mobile tel fax nif dni nie
  ssn id ids url www http https ok e.g i.e etc vs ie eg p.ej pej
  es en fr de it pt nl ca eu gl es/en en/es
`.trim().split(/\s+/u));

function isInitialContext(chars, start) {
  let lineStart = start;
  while (lineStart > 0 && chars[lineStart - 1] !== "\n") lineStart -= 1;
  const prefix = charsSlice(chars, lineStart, start);
  const stripped = prefix.trim();
  if (!stripped) return true;
  const last = stripped[stripped.length - 1];
  if (".!?:;".includes(last)) return true;
  if (cpLength(stripped) === 1 && "-*•·>–—".includes(stripped)) return true;
  return false;
}

function looksTechnical(token, chars, start) {
  const tokenChars = Array.from(token);
  if (!tokenChars.some((char) => /\p{L}/u.test(char))) return false;
  if (token.includes("+") || token.includes("#")) return true;
  if (token.includes(".")) {
    const parts = token.split(".");
    if (parts.length >= 2 && parts.every((part) => cpLength(part) >= 2)) return true;
  }
  if (token.includes("/")) {
    const parts = token.split("/");
    if (parts.length >= 2 && parts.every((part) => cpLength(part) >= 2)) return true;
  }
  for (let index = 1; index < tokenChars.length; index += 1) {
    if (/\p{Lu}/u.test(tokenChars[index]) && /\p{Ll}/u.test(tokenChars[index - 1])) {
      return true;
    }
  }
  if (tokenChars.length >= 2 && tokenChars.length <= 8
    && tokenChars.every((char) => /\p{Lu}/u.test(char) || /\p{Nd}/u.test(char))) {
    if (tokenChars.filter((char) => /\p{Lu}/u.test(char)).length >= 2) return true;
  }
  if (
    /\p{Lu}/u.test(tokenChars[0])
    && tokenChars.every((char) => /\p{L}/u.test(char))
    && tokenChars.slice(1).every((char) => !/\p{Lu}/u.test(char))
    && !isInitialContext(chars, start)
  ) {
    return true;
  }
  return false;
}

function unknownStats(text, selected, redactionSpans) {
  const chars = Array.from(text);
  const candidates = new Set();
  const unknowns = new Set();
  const pattern = /[\p{L}\p{N}][\p{L}\p{N}_+#./\-]*/gu;
  for (const match of text.matchAll(pattern)) {
    const start = utf16ToCpIndex(text, match.index);
    const token = match[0].replace(/[.,;:!?/_-]+$/u, "");
    if (!token) continue;
    const end = start + cpLength(token);
    const normalized = normalizeText(token);
    if (!normalized || CANDIDATE_STOPWORDS.has(normalized)) continue;
    if (overlaps(start, end, redactionSpans)) continue;
    const covered = selected.some((chosen) => start < chosen.end && chosen.start < end);
    if (covered) {
      candidates.add(normalized);
      continue;
    }
    if (cpLength(token) < 2) continue;
    if (!looksTechnical(token, chars, start)) continue;
    candidates.add(normalized);
    unknowns.add(normalized);
  }
  if (!candidates.size) return [0, 0, 0];
  return [unknowns.size / candidates.size, candidates.size, unknowns.size];
}

// --- Public extraction API --------------------------------------------------
export function extractCv(text, taxonomy, language = null) {
  if (typeof text !== "string") {
    throw new TypeError("el texto debe ser una cadena");
  }
  if (!taxonomy || !Array.isArray(taxonomy.skillNames)) {
    throw new TypeError("el parámetro taxonomy debe ser una taxonomía válida");
  }
  if (language !== null && language !== undefined && !LANGUAGE_CODES.includes(language)) {
    throw new Error("language debe ser 'es', 'en' o null");
  }
  const redactionSpans = findRedactionSpans(text);
  const redactedText = redactedDocument(text, redactionSpans);
  const originalChars = Array.from(text);
  const normalizedInfo = normalizeWithOffsets(text);
  const candidates = collectCandidates(
    originalChars,
    normalizedInfo.normalized,
    normalizedInfo.starts,
    normalizedInfo.ends,
    taxonomy,
    redactionSpans,
  );
  const selected = selectCandidates(candidates);
  const skills = dedupeSkills(selected, redactedText, redactionSpans);
  const detectedLanguage = language !== null && language !== undefined
    ? language
    : detectLanguageFromRedacted(redactedText);
  const [unknownRate, candidateCount, unknownCount] = unknownStats(text, selected, redactionSpans);
  return {
    skills,
    language: detectedLanguage,
    taxonomyVersion: taxonomy.taxonomyVersion,
    unknownRate,
    candidateCount,
    unknownCount,
  };
}

export function extractionToDict(extraction) {
  return {
    skills: extraction.skills.map((item) => ({
      skill: item.skill,
      evidence: {
        start: item.start,
        end: item.end,
        snippet_redacted: item.snippetRedacted,
      },
      matched_text: item.matchedText,
      normalized: item.normalized,
      mentions: item.mentions,
    })),
    language: extraction.language,
    taxonomy_version: extraction.taxonomyVersion,
    unknown_rate: extraction.unknownRate,
    candidate_count: extraction.candidateCount,
    unknown_count: extraction.unknownCount,
  };
}

export function extractionToCvQuery(extraction) {
  return {
    language: extraction.language,
    skills: extraction.skills.map((item) => ({
      skill: item.skill,
      evidence: {
        start: item.start,
        end: item.end,
        snippet_redacted: item.snippetRedacted,
      },
    })),
    years_experience: null,
    preferences: null,
    taxonomy_version: extraction.taxonomyVersion,
  };
}

// Exported helpers used by the PDF parity tests.
export { isWordChar };
