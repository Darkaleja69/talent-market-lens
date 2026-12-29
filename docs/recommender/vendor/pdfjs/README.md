# pdf.js vendored (spec 017, T-11)

Vendored copy of the Mozilla PDF.js generic **legacy** build, used by the public
CV recommender (`docs/recommender/`) to extract text from a PDF **in the
browser** (and by the offline Node tests). Nothing is loaded from a CDN.

| Field | Value |
|---|---|
| Package | `pdfjs-dist` |
| Version | `6.5.438` (exact) |
| License | Apache-2.0 (`LICENSE` in this directory) |
| Source | `https://registry.npmjs.org/pdfjs-dist/-/pdfjs-dist-6.5.438.tgz` |
| Obtained with | `npm pack pdfjs-dist@6.5.438` in a temporary directory outside the repo (no `node_modules` or npm dependency added to the project) |

## Files

| File | Bytes | SHA-256 | Origin in the npm package |
|---|---:|---|---|
| `pdf.min.mjs` | 537769 | `522ad2c83bc8a0010e7f0cc60d0892b77c8d2bf2c9702dc12288311d94270f42` | `legacy/build/pdf.min.mjs` |
| `pdf.worker.min.mjs` | 1327591 | `b4c8353ded0d88d2e2009574a29eb4e0c3ff7e942ecdf51ef5f71566a9667f31` | `legacy/build/pdf.worker.min.mjs` |
| `LICENSE` | 10174 | `0d542e0c8804e39aa7f37eb00da5a762149dc682d7829451287e11b938e94594` | `LICENSE` |

Total vendored size: **1 875 534 bytes** (three files, unminified maps and
unused builds are not vendored).

## Why the legacy build

The legacy build works both in modern browsers and in Node.js 24 (the Node
tests run the same code path as the browser). The non-legacy `build/pdf.mjs`
requires newer runtime globals and fails under Node 24, so using the legacy
build for both keeps a single vendored implementation and a single parity
path. The module is self-contained; the caller sets
`GlobalWorkerOptions.workerSrc` to the local `pdf.worker.min.mjs` URL
(same-origin, relative).

## Integration rules

- `pdf.min.mjs` is imported by relative path (`./vendor/pdfjs/pdf.min.mjs`)
  and its worker is referenced by relative path
  (`./vendor/pdfjs/pdf.worker.min.mjs`); both are served from GitHub Pages
  with the rest of the site.
- No network access is performed by pdf.js for the CV: the PDF bytes are read
  from the `<input type="file">` in memory and passed to `getDocument({ data })`
  with `useWorkerFetch: false`, `isEvalSupported: false` and
  `disableFontFace: true`.
- Changing the version requires replacing all three files and updating this
  table, `docs/recommender/README.md` and the SHA-256 values asserted by the
  offline tests.
- The Apache-2.0 license text is kept verbatim in `LICENSE`.
