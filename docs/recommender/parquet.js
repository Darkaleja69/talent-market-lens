/**
 * Minimal Parquet reader for the public export presentation fields (spec 017,
 * T-11). Pure ES module, zero dependencies, no network and no DOM.
 *
 * Supports the flat Parquet files written for the public `fact_offers` export
 * (Spark / parquet-mr and PyArrow compatible): UNCOMPRESSED and SNAPPY codecs,
 * PLAIN / RLE_DICTIONARY (and PLAIN_DICTIONARY) values, RLE/bit-packed
 * definition levels, optional columns, data page v1 and v2, and the physical
 * types used by the export (BOOLEAN, INT32/DATE, INT64, FLOAT, DOUBLE,
 * BYTE_ARRAY strings, FIXED_LEN_BYTE_ARRAY). Nested/repeated schemas, external
 * column chunks and other codecs/encodings throw a readable `ParquetError` so
 * the page can degrade to artifact-only presentation with a notice.
 */

const TEXT_DECODER = new TextDecoder("utf-8");

export class ParquetError extends Error {
  constructor(message) {
    super(message);
    this.name = "ParquetError";
  }
}

const THRIFT_BOOLEAN_TRUE = 1;
const THRIFT_BOOLEAN_FALSE = 2;
const THRIFT_BYTE = 3;
const THRIFT_I16 = 4;
const THRIFT_I32 = 5;
const THRIFT_I64 = 6;
const THRIFT_DOUBLE = 7;
const THRIFT_BINARY = 8;
const THRIFT_LIST = 9;
const THRIFT_SET = 10;
const THRIFT_MAP = 11;
const THRIFT_STRUCT = 12;

function readVarint(bytes, state) {
  let result = 0;
  let factor = 1;
  for (;;) {
    if (state.pos >= bytes.length) throw new ParquetError("varint truncado");
    const byte = bytes[state.pos];
    state.pos += 1;
    result += (byte & 0x7f) * factor;
    if ((byte & 0x80) === 0) return result;
    factor *= 128;
    if (factor > 2 ** 56) throw new ParquetError("varint demasiado largo");
  }
}

function zigzag(value) {
  return value % 2 === 0 ? value / 2 : -(value + 1) / 2;
}

function readThriftValue(bytes, state, type) {
  switch (type) {
    case THRIFT_BOOLEAN_TRUE:
      return true;
    case THRIFT_BOOLEAN_FALSE:
      return false;
    case THRIFT_BYTE: {
      if (state.pos >= bytes.length) throw new ParquetError("byte truncado");
      const value = bytes[state.pos];
      state.pos += 1;
      return value > 127 ? value - 256 : value;
    }
    case THRIFT_I16:
    case THRIFT_I32:
    case THRIFT_I64:
      return zigzag(readVarint(bytes, state));
    case THRIFT_DOUBLE: {
      if (state.pos + 8 > bytes.length) throw new ParquetError("double truncado");
      state.pos += 8;
      return 0;
    }
    case THRIFT_BINARY: {
      const length = readVarint(bytes, state);
      const start = state.pos;
      state.pos += length;
      if (state.pos > bytes.length) throw new ParquetError("binary truncado");
      return TEXT_DECODER.decode(bytes.subarray(start, state.pos));
    }
    case THRIFT_LIST:
    case THRIFT_SET: {
      if (state.pos >= bytes.length) throw new ParquetError("lista truncada");
      const header = bytes[state.pos];
      state.pos += 1;
      const size = (header >> 4) & 0x0f;
      const elementType = header & 0x0f;
      const count = size === 15 ? readVarint(bytes, state) : size;
      const out = [];
      for (let index = 0; index < count; index += 1) {
        out.push(readThriftValue(bytes, state, elementType));
      }
      return out;
    }
    case THRIFT_MAP: {
      const size = readVarint(bytes, state);
      const out = new Map();
      if (size === 0) return out;
      if (state.pos >= bytes.length) throw new ParquetError("mapa truncado");
      const header = bytes[state.pos];
      state.pos += 1;
      const keyType = (header >> 4) & 0x0f;
      const valueType = header & 0x0f;
      for (let index = 0; index < size; index += 1) {
        const key = readThriftValue(bytes, state, keyType);
        const value = readThriftValue(bytes, state, valueType);
        out.set(key, value);
      }
      return out;
    }
    case THRIFT_STRUCT:
      return readStruct(bytes, state);
    default:
      throw new ParquetError(`tipo Thrift no soportado (${type})`);
  }
}

function readStruct(bytes, state) {
  const fields = {};
  let lastId = 0;
  for (;;) {
    if (state.pos >= bytes.length) throw new ParquetError("struct truncado");
    const header = bytes[state.pos];
    state.pos += 1;
    const type = header & 0x0f;
    if (type === 0) return fields;
    const delta = (header >> 4) & 0x0f;
    let id;
    if (delta === 0) {
      id = zigzag(readVarint(bytes, state));
    } else {
      id = lastId + delta;
    }
    lastId = id;
    fields[id] = readThriftValue(bytes, state, type);
  }
}

function readCompactStruct(bytes, offset) {
  const state = { pos: offset };
  const fields = readStruct(bytes, state);
  return { fields, end: state.pos };
}

// --- Snappy (raw block format) ---------------------------------------------
export function decompressSnappy(bytes) {
  const state = { pos: 0 };
  const expected = readVarint(bytes, state);
  const out = new Uint8Array(expected);
  let outPos = 0;
  while (state.pos < bytes.length) {
    const tag = bytes[state.pos];
    state.pos += 1;
    const type = tag & 0x03;
    if (type === 0) {
      let length = tag >> 2;
      if (length < 60) {
        length += 1;
      } else {
        const extra = length - 59;
        length = 0;
        for (let i = 0; i < extra; i += 1) {
          if (state.pos >= bytes.length) throw new ParquetError("snappy literal truncado");
          length += bytes[state.pos] * 2 ** (8 * i);
          state.pos += 1;
        }
        length += 1;
      }
      if (state.pos + length > bytes.length || outPos + length > expected) {
        throw new ParquetError("snappy literal inválido");
      }
      out.set(bytes.subarray(state.pos, state.pos + length), outPos);
      state.pos += length;
      outPos += length;
    } else {
      let length;
      let offset;
      if (type === 1) {
        length = 4 + ((tag >> 2) & 0x07);
        if (state.pos >= bytes.length) throw new ParquetError("snappy copia truncada");
        offset = ((tag >> 5) << 8) | bytes[state.pos];
        state.pos += 1;
      } else if (type === 2) {
        length = 1 + (tag >> 2);
        if (state.pos + 2 > bytes.length) throw new ParquetError("snappy copia truncada");
        offset = bytes[state.pos] | (bytes[state.pos + 1] << 8);
        state.pos += 2;
      } else {
        length = 1 + (tag >> 2);
        if (state.pos + 4 > bytes.length) throw new ParquetError("snappy copia truncada");
        offset = (
          bytes[state.pos]
          | (bytes[state.pos + 1] << 8)
          | (bytes[state.pos + 2] << 16)
          | (bytes[state.pos + 3] << 24)
        ) >>> 0;
        state.pos += 4;
      }
      if (offset === 0 || offset > outPos) throw new ParquetError("snappy copia inválida");
      for (let i = 0; i < length; i += 1) {
        if (outPos >= expected) throw new ParquetError("snappy desbordado");
        out[outPos] = out[outPos - offset];
        outPos += 1;
      }
    }
  }
  if (outPos !== expected) throw new ParquetError("snappy incompleto");
  return out;
}

// --- Parquet decoding primitives -------------------------------------------
function bitWidth(maxValue) {
  let width = 0;
  while (2 ** width <= maxValue) width += 1;
  return width;
}

function decodeRleHybrid(bytes, offset, end, width, count) {
  const values = [];
  let pos = offset;
  const byteWidth = Math.ceil(width / 8);
  if (width === 0) {
    return new Array(count).fill(0);
  }
  while (values.length < count) {
    if (pos >= end) throw new ParquetError("rle truncado");
    let header = 0;
    let factor = 1;
    for (;;) {
      if (pos >= end) throw new ParquetError("rle truncado");
      const byte = bytes[pos];
      pos += 1;
      header += (byte & 0x7f) * factor;
      if ((byte & 0x80) === 0) break;
      factor *= 128;
      if (factor > 2 ** 56) throw new ParquetError("rle inválido");
    }
    if ((header & 1) === 0) {
      const runLength = header / 2;
      let value = 0;
      for (let i = 0; i < byteWidth; i += 1) {
        if (pos >= end) throw new ParquetError("rle truncado");
        value |= bytes[pos] << (8 * i);
        pos += 1;
      }
      for (let i = 0; i < runLength && values.length < count; i += 1) values.push(value);
    } else {
      const groups = header >> 1;
      const total = groups * 8;
      const numBytes = Math.ceil((total * width) / 8);
      if (pos + numBytes > end) throw new ParquetError("bit-packed truncado");
      let bitPos = 0;
      for (let i = 0; i < total && values.length < count; i += 1) {
        let value = 0;
        for (let bit = 0; bit < width; bit += 1) {
          const absoluteBit = bitPos + bit;
          const byteIndex = pos + (absoluteBit >> 3);
          const bitIndex = absoluteBit & 7;
          if (bytes[byteIndex] & (1 << bitIndex)) value |= (1 << bit);
        }
        values.push(value);
        bitPos += width;
      }
      pos += numBytes;
    }
  }
  return values.slice(0, count);
}

function readUint32LE(bytes, pos) {
  return (
    bytes[pos]
    | (bytes[pos + 1] << 8)
    | (bytes[pos + 2] << 16)
    | (bytes[pos + 3] << 24)
  ) >>> 0;
}

function readInt32LE(bytes, pos) {
  return (
    bytes[pos]
    | (bytes[pos + 1] << 8)
    | (bytes[pos + 2] << 16)
    | (bytes[pos + 3] << 24)
  ) | 0;
}

function decodePlainValues(bytes, offset, end, physicalType, count, typeLength) {
  const values = [];
  let pos = offset;
  if (physicalType === 0) { // BOOLEAN
    const numBytes = Math.ceil(count / 8);
    if (pos + numBytes > end) throw new ParquetError("booleano PLAIN truncado");
    for (let i = 0; i < count; i += 1) {
      values.push(((bytes[pos + (i >> 3)] >> (i & 7)) & 1) === 1);
    }
  } else if (physicalType === 1) { // INT32
    if (pos + 4 * count > end) throw new ParquetError("INT32 PLAIN truncado");
    for (let i = 0; i < count; i += 1) {
      values.push(readInt32LE(bytes, pos));
      pos += 4;
    }
  } else if (physicalType === 2) { // INT64
    if (pos + 8 * count > end) throw new ParquetError("INT64 PLAIN truncado");
    for (let i = 0; i < count; i += 1) {
      const low = readUint32LE(bytes, pos);
      const high = readInt32LE(bytes, pos + 4);
      values.push(high * 4294967296 + low);
      pos += 8;
    }
  } else if (physicalType === 4) { // FLOAT
    if (pos + 4 * count > end) throw new ParquetError("FLOAT PLAIN truncado");
    const view = new DataView(bytes.buffer, bytes.byteOffset);
    for (let i = 0; i < count; i += 1) {
      values.push(view.getFloat32(pos, true));
      pos += 4;
    }
  } else if (physicalType === 5) { // DOUBLE
    if (pos + 8 * count > end) throw new ParquetError("DOUBLE PLAIN truncado");
    const view = new DataView(bytes.buffer, bytes.byteOffset);
    for (let i = 0; i < count; i += 1) {
      values.push(view.getFloat64(pos, true));
      pos += 8;
    }
  } else if (physicalType === 6) { // BYTE_ARRAY
    for (let i = 0; i < count; i += 1) {
      if (pos + 4 > end) throw new ParquetError("BYTE_ARRAY PLAIN truncado");
      const length = readUint32LE(bytes, pos);
      pos += 4;
      if (pos + length > end) throw new ParquetError("BYTE_ARRAY PLAIN truncado");
      values.push(TEXT_DECODER.decode(bytes.subarray(pos, pos + length)));
      pos += length;
    }
  } else if (physicalType === 7) { // FIXED_LEN_BYTE_ARRAY
    if (!typeLength || pos + typeLength * count > end) {
      throw new ParquetError("FIXED_LEN_BYTE_ARRAY PLAIN truncado");
    }
    for (let i = 0; i < count; i += 1) {
      values.push(TEXT_DECODER.decode(bytes.subarray(pos, pos + typeLength)));
      pos += typeLength;
    }
  } else {
    throw new ParquetError(`tipo físico no soportado (${physicalType})`);
  }
  return values;
}

function formatDate(days) {
  const date = new Date(Date.UTC(1970, 0, 1) + days * 86400000);
  const year = date.getUTCFullYear();
  const month = String(date.getUTCMonth() + 1).padStart(2, "0");
  const day = String(date.getUTCDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function isDateSchema(schemaElement) {
  if (schemaElement[6] === 6) return true; // ConvertedType DATE
  const logical = schemaElement[10];
  return Boolean(logical && typeof logical === "object" && logical[6] !== undefined);
}

function decodeColumnChunk(bytes, chunk, schemaInfo) {
  const meta = chunk[3] || {};
  const physicalType = meta[1];
  const codec = meta[4];
  const numValues = Number(meta[5]);
  const dataPageOffset = Number(meta[9]);
  const dictionaryPageOffset = meta[11] !== undefined ? Number(meta[11]) : null;
  const totalCompressed = Number(meta[7]);
  if (chunk[1] && String(chunk[1]).length > 0) {
    throw new ParquetError("columnas en ficheros externos no soportadas");
  }
  if (!Number.isFinite(numValues) || !Number.isFinite(dataPageOffset)) {
    throw new ParquetError("metadatos de columna inválidos");
  }
  const offsets = [dataPageOffset];
  if (dictionaryPageOffset !== null && dictionaryPageOffset > 0) offsets.push(dictionaryPageOffset);
  const startOffset = Math.min(...offsets);
  let offset = startOffset;
  const chunkEnd = startOffset + totalCompressed;
  const maxDef = schemaInfo.maxDef;
  const isDate = schemaInfo.isDate;
  const typeLength = schemaInfo.typeLength;
  let dictionary = null;
  const out = [];
  let pages = 0;
  const decodePayload = (rawPage) => {
    if (codec === 0) return rawPage;
    if (codec === 1) return decompressSnappy(rawPage);
    throw new ParquetError(`compresión no soportada (${codec})`);
  };
  const decodeValues = (source, start, count, encoding, pageDictionary) => {
    if (count === 0) return [];
    if (encoding === 0) { // PLAIN
      return decodePlainValues(source, start, source.length, physicalType, count, typeLength);
    }
    if (encoding === 2 || encoding === 8) { // PLAIN_DICTIONARY / RLE_DICTIONARY
      if (!pageDictionary) throw new ParquetError("diccionario ausente");
      if (start >= source.length) throw new ParquetError("índices de diccionario truncados");
      const width = source[start];
      const indices = decodeRleHybrid(source, start + 1, source.length, width, count);
      return indices.map((index) => {
        if (index < 0 || index >= pageDictionary.length) {
          throw new ParquetError("índice de diccionario fuera de rango");
        }
        return pageDictionary[index];
      });
    }
    if (encoding === 3 && physicalType === 0) { // RLE booleans
      if (start + 4 > source.length) throw new ParquetError("RLE booleano truncado");
      const length = readUint32LE(source, start);
      if (start + 4 + length > source.length) throw new ParquetError("RLE booleano truncado");
      return decodeRleHybrid(source, start + 4, start + 4 + length, 1, count).map((value) => value === 1);
    }
    throw new ParquetError(`encoding no soportado (${encoding})`);
  };
  while (out.length < numValues && offset < chunkEnd) {
    pages += 1;
    if (pages > 100000) throw new ParquetError("demasiadas páginas Parquet");
    if (offset >= bytes.length) throw new ParquetError("página Parquet fuera de rango");
    const { fields: header, end: headerEnd } = readCompactStruct(bytes, offset);
    offset = headerEnd;
    const pageType = header[1];
    const compressedSize = header[3];
    if (offset + compressedSize > bytes.length) throw new ParquetError("página Parquet truncada");
    const rawPage = bytes.subarray(offset, offset + compressedSize);
    offset += compressedSize;
    if (pageType === 2) { // DICTIONARY_PAGE
      const dictHeader = header[7] || {};
      const count = dictHeader[1];
      const payload = decodePayload(rawPage);
      dictionary = decodePlainValues(payload, 0, payload.length, physicalType, count, typeLength);
      continue;
    }
    let pageNumValues;
    let encoding;
    let definitionLevels = null;
    let valuesBytes;
    let valuesStart;
    if (pageType === 0) { // DATA_PAGE v1
      const pageHeader = header[5] || {};
      pageNumValues = pageHeader[1];
      encoding = pageHeader[2];
      const payload = decodePayload(rawPage);
      let pos = 0;
      if (maxDef > 0) {
        if (pos + 4 > payload.length) throw new ParquetError("niveles de definición truncados");
        const levelLength = readUint32LE(payload, pos);
        pos += 4;
        if (pos + levelLength > payload.length) {
          throw new ParquetError("niveles de definición truncados");
        }
        definitionLevels = decodeRleHybrid(
          payload,
          pos,
          pos + levelLength,
          bitWidth(maxDef),
          pageNumValues,
        );
        pos += levelLength;
      }
      valuesBytes = payload;
      valuesStart = pos;
    } else if (pageType === 3) { // DATA_PAGE v2
      const pageHeader = header[8] || {};
      pageNumValues = pageHeader[1];
      encoding = pageHeader[4];
      const defLength = pageHeader[5];
      const repLength = pageHeader[6];
      const isCompressed = pageHeader[7] !== false;
      if (rawPage.length < repLength + defLength) {
        throw new ParquetError("niveles DataPageV2 truncados");
      }
      let pos = repLength;
      if (maxDef > 0) {
        const defBytes = rawPage.subarray(pos, pos + defLength);
        definitionLevels = decodeRleHybrid(
          defBytes,
          0,
          defBytes.length,
          bitWidth(maxDef),
          pageNumValues,
        );
      }
      pos += defLength;
      const valueRaw = rawPage.subarray(pos);
      if (isCompressed && codec !== 0) {
        valuesBytes = decodePayload(valueRaw);
      } else {
        valuesBytes = valueRaw;
      }
      valuesStart = 0;
    } else {
      continue; // index pages and unknown page types are not needed
    }
    let nonNull = pageNumValues;
    if (definitionLevels !== null) {
      nonNull = 0;
      for (const level of definitionLevels) if (level === maxDef) nonNull += 1;
    }
    const decodedValues = decodeValues(valuesBytes, valuesStart, nonNull, encoding, dictionary);
    let valueIndex = 0;
    for (let index = 0; index < pageNumValues; index += 1) {
      const present = definitionLevels === null ? true : definitionLevels[index] === maxDef;
      if (!present) {
        out.push(null);
      } else {
        let value = decodedValues[valueIndex];
        valueIndex += 1;
        if (isDate && physicalType === 1) value = formatDate(value);
        out.push(value);
      }
    }
  }
  if (out.length !== numValues) {
    throw new ParquetError(`columna con ${out.length}/${numValues} valores`);
  }
  return out;
}

export function parseParquet(bytes) {
  if (!(bytes instanceof Uint8Array)) throw new ParquetError("se requieren bytes");
  if (bytes.length < 12) throw new ParquetError("Parquet demasiado pequeño");
  const magicStart = String.fromCharCode(...bytes.subarray(0, 4));
  const magicEnd = String.fromCharCode(...bytes.subarray(bytes.length - 4));
  if (magicStart !== "PAR1" || magicEnd !== "PAR1") {
    throw new ParquetError("cabecera Parquet inválida");
  }
  const footerLength = readUint32LE(bytes, bytes.length - 8);
  const footerStart = bytes.length - 8 - footerLength;
  if (footerStart < 4 || footerStart >= bytes.length) {
    throw new ParquetError("footer Parquet inválido");
  }
  const { fields: meta } = readCompactStruct(bytes, footerStart);
  const schemaElements = meta[2] || [];
  if (!Array.isArray(schemaElements) || schemaElements.length < 2) {
    throw new ParquetError("esquema Parquet vacío");
  }
  const root = schemaElements[0];
  if (root[5] !== schemaElements.length - 1) {
    throw new ParquetError("esquema Parquet anidado no soportado");
  }
  const schemaByName = {};
  for (let index = 1; index < schemaElements.length; index += 1) {
    const element = schemaElements[index];
    const name = element[4];
    if (typeof name !== "string" || !name) throw new ParquetError("esquema Parquet inválido");
    const repetition = element[3];
    if (repetition === 2) throw new ParquetError("columnas repetidas no soportadas");
    if (element[5] !== undefined) throw new ParquetError("grupos anidados no soportados");
    schemaByName[name] = {
      physicalType: element[1],
      maxDef: repetition === 1 ? 1 : 0,
      isDate: isDateSchema(element),
      typeLength: element[2],
    };
  }
  const numRows = Number(meta[3]);
  const rowGroups = meta[4] || [];
  const columns = {};
  for (const name of Object.keys(schemaByName)) columns[name] = [];
  for (const rowGroup of rowGroups) {
    const chunks = rowGroup[1] || [];
    for (const chunk of chunks) {
      const chunkMeta = chunk[3] || {};
      const path = chunkMeta[3] || [];
      if (!Array.isArray(path) || path.length !== 1) {
        throw new ParquetError("ruta de columna no plana no soportada");
      }
      const name = path[0];
      const info = schemaByName[name];
      if (!info) throw new ParquetError(`columna desconocida: ${name}`);
      const values = decodeColumnChunk(bytes, chunk, info);
      for (const value of values) columns[name].push(value);
    }
  }
  for (const name of Object.keys(columns)) {
    if (columns[name].length !== numRows) {
      throw new ParquetError(`fila incompleta en la columna ${name}`);
    }
  }
  return { numRows, columns };
}
