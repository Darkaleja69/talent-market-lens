/**
 * In-browser PDF text extraction and cleaning (spec 017, T-11).
 *
 * Mirrors the v1 rules of the core CLI `pdf_extract.py`: `%PDF-` header check,
 * 5 MiB / 50 pages limits, repeated header/footer stripping (first/last two
 * lines appearing on >= 2 pages), page-number stripping only for multi-page
 * PDFs, hyphenated line-break joining and soft-hyphen removal. The PDF bytes
 * are processed in memory only; nothing is written or sent over the network.
 * pdf.js is vendored locally (`./vendor/pdfjs/`) and its worker is local too.
 */
import * as pdfjsLib from "./vendor/pdfjs/pdf.min.mjs";

export const PDF_MAX_BYTES = 5 * 1024 * 1024;
export const PDF_MAX_PAGES = 50;
const HEADER_FOOTER_ZONE_LINES = 2;

const PAGE_NUMBER_RE = /^(?:(?:p[aá]g(?:ina)?|page)\.?\s*)?\d+(?:\s*(?:\/|de|of)\s*\d+)?$/iu;
const HYPHEN_BREAK_RE = /(?<=\p{L})[-‐‑][ \t]*\n[ \t]*(?=\p{L})/gu;

export class PdfExtractError extends Error {
  constructor(message) {
    super(message);
    this.name = "PdfExtractError";
  }
}

export function looksLikePdf(data) {
  if (!(data instanceof Uint8Array)) return false;
  const raw = data.subarray(0, Math.min(data.length, 1024));
  let index = 0;
  if (raw.length >= 3 && raw[0] === 0xef && raw[1] === 0xbb && raw[2] === 0xbf) index = 3;
  while (index < raw.length && (raw[index] === 0x20 || raw[index] === 0x09 || raw[index] === 0x0d || raw[index] === 0x0a)) {
    index += 1;
  }
  const header = [0x25, 0x50, 0x44, 0x46, 0x2d]; // %PDF-
  if (index + header.length > raw.length) return false;
  return header.every((byte, offset) => raw[index + offset] === byte);
}

function cleanLines(raw) {
  const normalized = raw.replace(/\r\n/gu, "\n").replace(/\r/gu, "\n").replace(/\u00ad/gu, "");
  const lines = [];
  for (const line of normalized.split("\n")) {
    const cleaned = line.split(/\s+/u).filter(Boolean).join(" ");
    if (cleaned) lines.push(cleaned);
  }
  return lines;
}

function zoneIndices(lines) {
  const indices = new Set();
  for (let index = 0; index < Math.min(HEADER_FOOTER_ZONE_LINES, lines.length); index += 1) {
    indices.add(index);
  }
  for (let index = Math.max(0, lines.length - HEADER_FOOTER_ZONE_LINES); index < lines.length; index += 1) {
    indices.add(index);
  }
  return indices;
}

function normalizedKey(line) {
  return line.toLowerCase().split(/\s+/u).filter(Boolean).join(" ");
}

export function stripPageFurniture(pagesLines) {
  const zones = pagesLines.map((lines) => zoneIndices(lines));
  const counts = new Map();
  pagesLines.forEach((lines, pageIndex) => {
    const keys = new Set();
    for (const index of zones[pageIndex]) keys.add(normalizedKey(lines[index]));
    for (const key of keys) counts.set(key, (counts.get(key) || 0) + 1);
  });
  const repeated = new Set();
  for (const [key, count] of counts.entries()) {
    if (count >= 2) repeated.add(key);
  }
  const stripPageNumbers = pagesLines.length > 1;
  return pagesLines.map((lines, pageIndex) => {
    const keep = [];
    lines.forEach((line, index) => {
      if (zones[pageIndex].has(index)) {
        const key = normalizedKey(line);
        if (repeated.has(key) || (stripPageNumbers && PAGE_NUMBER_RE.test(line))) return;
      }
      keep.push(line);
    });
    return keep;
  });
}

export function cleanPdfText(pagesRaw) {
  const pagesLines = stripPageFurniture(pagesRaw.map(cleanLines));
  let text = pagesLines.flat().join("\n");
  text = text.replace(HYPHEN_BREAK_RE, "").trim();
  if (!text) {
    throw new PdfExtractError(
      "el PDF no contiene texto extraíble; los PDF escaneados (OCR) no están soportados",
    );
  }
  return text;
}

function pageTextFromContent(content) {
  let text = "";
  for (const item of content.items) {
    if (item && typeof item.str === "string") text += item.str;
    if (item && item.hasEOL) text += "\n";
  }
  return text;
}

export async function extractPdfText(data, options = {}) {
  if (!(data instanceof Uint8Array)) {
    throw new TypeError("los datos del PDF deben ser bytes");
  }
  if (!data.length) throw new PdfExtractError("el PDF está vacío");
  if (data.length > PDF_MAX_BYTES) {
    throw new PdfExtractError(
      `el PDF supera el límite de ${PDF_MAX_BYTES / (1024 * 1024)} MiB`,
    );
  }
  if (!looksLikePdf(data)) throw new PdfExtractError("el fichero no es un PDF válido");
  const workerUrl = options.workerSrc
    || new URL("./vendor/pdfjs/pdf.worker.min.mjs", import.meta.url).href;
  pdfjsLib.GlobalWorkerOptions.workerSrc = workerUrl;
  let task;
  try {
    task = pdfjsLib.getDocument({
      data,
      useWorkerFetch: false,
      isEvalSupported: false,
      disableFontFace: true,
      verbosity: 0,
    });
  } catch (error) {
    if (error && error.name === "PasswordException") {
      throw new PdfExtractError(
        "los PDF cifrados o protegidos con contraseña no están soportados",
      );
    }
    throw new PdfExtractError("no se pudo leer el PDF");
  }
  try {
    let doc;
    try {
      doc = await task.promise;
    } catch (error) {
      if (error && error.name === "PasswordException") {
        throw new PdfExtractError(
          "los PDF cifrados o protegidos con contraseña no están soportados",
        );
      }
      throw new PdfExtractError("no se pudo leer el PDF");
    }
    const pageCount = doc.numPages;
    if (!pageCount || pageCount <= 0) throw new PdfExtractError("el PDF no contiene páginas");
    if (pageCount > PDF_MAX_PAGES) {
      throw new PdfExtractError(`el PDF supera el límite de ${PDF_MAX_PAGES} páginas`);
    }
    const pagesRaw = [];
    for (let pageNumber = 1; pageNumber <= pageCount; pageNumber += 1) {
      let page;
      let content;
      try {
        page = await doc.getPage(pageNumber);
        content = await page.getTextContent();
      } catch (error) {
        throw new PdfExtractError("no se pudo extraer el texto del PDF");
      }
      pagesRaw.push(pageTextFromContent(content));
      if (typeof page.cleanup === "function") page.cleanup();
    }
    return cleanPdfText(pagesRaw);
  } finally {
    try {
      if (task && typeof task.destroy === "function") await task.destroy();
    } catch (error) {
      // Ignore cleanup errors: they do not affect the extracted text.
    }
  }
}
