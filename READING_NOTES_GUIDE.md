# Reading Notes: publishing guide and content contract

This guide is the contract for adding reading notes to
<https://geonextgis.github.io/reading-notes.html>. It is written to be given
directly to the automated (ChatGPT) research task, and is equally valid for
notes written by hand.

**Adding a note never requires editing any site configuration.** Commit one
new folder, and the archive, categories, search index, RSS feed and
previous/next links pick it up on the next deployment.

---

## 1. What one note is

One note explains one peer-reviewed paper (or preprint) in depth for
researchers in agroecosystem science, Earth observation and AI. It is a
personal reading journal, not a news item: precise, critical, and
honest about what was and was not verified.

A note is a single folder:

```
reading-notes/
└── 2026/                                 ← year of the note's `date`
    └── 2026-12-11-smith-transformer-yield/   ← YYYY-MM-DD-slug
        ├── index.qmd                     ← required: the note
        ├── methodology.svg               ← optional: methodology schematic
        ├── results.png                   ← optional: other figures
        └── references.bib                ← optional: works cited in the note
```

The template to copy is [`_templates/reading-note.qmd`](_templates/reading-note.qmd).

## 2. Directory and file rules

| Rule | Detail |
|---|---|
| Location | `reading-notes/<YYYY>/<YYYY-MM-DD>-<slug>/index.qmd` |
| Year folder | Four digits, equal to the year of the note's `date` |
| Folder date | `YYYY-MM-DD` prefix equal to the note's `date` field |
| Slug | lowercase ASCII letters, digits, single hyphens; 3–7 words; **first author surname + 2–5 key title words**, e.g. `2026-12-11-smith-transformer-yield-forecasting`. Whole folder name ≤ 80 characters |
| Stability | Never rename or move a published folder: the folder is the note's permanent URL `https://geonextgis.github.io/reading-notes/<YYYY>/<folder>/` |
| Pages | `index.qmd` is the **only** `.qmd`/`.md`/`.ipynb` file allowed in the folder |
| Assets | Everything the note uses lives in its own folder; reference it by file name only (`methodology.svg`, not a path) |
| File names | lowercase, `a-z 0-9 . _ -`, no spaces |
| Do not touch | Anything outside your new folder (`_quarto.yml`, `reading-notes.qmd`, `reading-notes/_metadata.yml`, templates, styles, scripts, other notes) |

## 3. Front matter (metadata contract)

Machine-readable schema: [`reading-notes/_schema/reading-note.schema.json`](reading-notes/_schema/reading-note.schema.json).
No fields other than those below are allowed.

### Required

| Field | Type | Rule |
|---|---|---|
| `title` | string | Original paper title, exactly as published (sentence case as in the journal). |
| `description` | string, 40–300 chars | One or two plain sentences: what the paper does and its main finding. Shown on cards and in RSS. No Markdown links. |
| `date` | `"YYYY-MM-DD"` | Date the note is published (today). Must equal the folder date. |
| `publication-date` | `"YYYY-MM-DD"`, `"YYYY-MM"` or `"YYYY"` | Paper's publication date (version of record, or online-first if that is all there is). Use the precision you can verify. |
| `paper-authors` | list of strings | All authors in order, each `"Surname, Given names"`. |
| `journal` | string | Full journal / proceedings / preprint-server name, not abbreviated. |
| `doi` | string | **Bare** DOI: `10.1016/j.rse.2025.114321`. No `https://doi.org/`, no `doi:`. |
| `paper-url` | https URL | Publisher landing page. |
| `categories` | list, 1–5 | From the recommended list in §4. New categories are allowed but must not be synonyms or case variants of existing ones. |
| `keywords` | list, 1–12 | 3–8 specific terms: methods, datasets, crops, sensors, regions. |
| `full-text-access` | enum | `open-access` · `free-to-read` · `preprint-available` · `subscription` · `unknown` |
| `verification-status` | enum | **Automated notes must use `ai-assisted-unreviewed`.** Only the site owner changes it, to `ai-assisted-reviewed` after a personal review, or `author-written`. |

### Optional (omit the line entirely when not available; never leave it empty)

| Field | Type | Rule |
|---|---|---|
| `image` | file name | Methodology illustration in the folder (`.svg`, `.png`, `.jpg`, `.webp`). Card thumbnail and social preview. |
| `image-alt` | string | Required whenever `image` is set. One sentence describing the illustration. |
| `bibliography` | file name | `references.bib` in the folder, only if the note cites works with `[@key]`. |
| `code-url` | https URL or list | Code repository, **verified to exist and to belong to the paper**. |
| `dataset-url` | https URL or list | Dataset, verified. |
| `supplement-url` | https URL or list | Supplementary material, verified. |
| `study-region` | string | e.g. `"Brandenburg, Germany"`, `"Sub-Saharan Africa"`, `"Global"`. |
| `volume`, `issue`, `pages` | string | Bibliographic details, as published. |
| `draft` | boolean | `true` keeps the note off the site. |

### Example

```yaml
---
title: "A hybrid process-guided deep learning model for regional maize yield forecasting"
description: "Couples a crop growth model with a temporal transformer to forecast county maize yields two months before harvest, reducing error by about 20% against purely data-driven baselines."
date: "2026-12-11"
publication-date: "2026-09-03"
paper-authors:
  - "Smith, Jane A."
  - "Kumar, Ravi"
journal: "Remote Sensing of Environment"
doi: "10.1016/j.rse.2026.114321"
paper-url: "https://www.sciencedirect.com/science/article/pii/S0034425726001234"
categories:
  - "Yield forecasting"
  - "Scientific machine learning"
  - "Crop modelling"
keywords: ["maize", "hybrid modelling", "transformer", "Sentinel-2", "US Corn Belt"]
full-text-access: "subscription"
verification-status: "ai-assisted-unreviewed"
image: "methodology.svg"
image-alt: "Workflow linking weather and Sentinel-2 inputs through a crop model and a transformer to county yield forecasts"
bibliography: "references.bib"
code-url: "https://github.com/example-lab/hybrid-yield"
study-region: "US Corn Belt"
volume: "331"
pages: "114321"
---
```

(The example values above are illustrative only; never copy them into a note.)

Quote every string value. Dates must be quoted strings.

## 4. Research categories

Use these exact spellings where they fit:

`Agroecosystem modelling` · `Crop modelling` · `Landscape ecology` ·
`Biodiversity and resilience` · `Earth observation` · `Remote sensing` ·
`Geospatial AI` · `Crop mapping` · `Yield forecasting` ·
`Scientific machine learning` · `Deep learning` · `Foundation models` ·
`Climate change`

A new category is created simply by using it. Use British spelling
(`modelling`), sentence case, ≤ 40 characters, and only when no existing
category fits.

## 5. Article structure

Generated automatically, **do not write**: the title block, the
*Publication details* panel (authors, journal, DOI, links, access, reading
time, status), section numbers, the AI-assistance disclosure, and
previous/next links.

Write these sections, in this order, as `##` headings with exactly these
names (no numbers). Subsections are `###`.

| # | Heading | Content | Words |
|---|---|---|---|
| 1 | `## Executive summary` | Bold lead-ins: **Research problem.** **Proposed approach.** **Principal findings.** (with numbers) **Key takeaways.** (3–5 bullets) | 200–300 |
| 2 | `## Research background and knowledge gap` | Context, motivation, gap, the paper's stated objectives | 200–300 |
| 3 | `## Data and experimental design` | Datasets, study area and period, preprocessing, experimental design, validation strategy (spatial/temporal splits). A data table is encouraged | 200–350 |
| 4 | `## Methodology and model architecture` | Technical explanation with key equations; then `### Methodological workflow` (numbered steps) and `### Visual methodology schematic` (the figure) | 300–500 |
| 5 | `## Key results and scientific findings` | Quantitative results and benchmark comparisons, ideally a results table; report numbers exactly as in the paper | 200–350 |
| 6 | `## Scientific novelty and contributions` | What is genuinely new versus prior work | 100–200 |
| 7 | `## Critical evaluation` | `### Strengths` · `### Limitations` · `### Unresolved research questions` · `### Potential improvements` (bullets or short paragraphs) | 250–400 |
| 8 | `## Research implications and future directions` | For the field, for practice, and promising directions | 100–200 |
| 9 | `## Reproducibility and research resources` | Verified links to code, data, supplements, documentation; say explicitly when something is not public | 60–150 |
| 10 | `## Overall assessment` | One balanced paragraph on significance, rigour and usefulness | 80–150 |
| 11 | `## Citation` | `**APA.**` full APA 7 reference; `**DOI.**` link; a fenced ` ```bibtex ` block with one `@article` entry; optional `### References cited in this note` followed by `::: {#refs}` / `:::` | — |
| 12 | `## Verification and limitations` | What was read (abstract only / full text / supplements), which links and numbers were checked against the paper, and anything that could not be verified | 50–150 |

Target length: **1,500–2,500 words** of body text (the validator warns
below 1,200 or above 3,500).

Do not use `#` (level-1) headings, and do not add a "Publication details"
section.

## 6. Formatting reference

| Element | Syntax |
|---|---|
| Inline maths | `$R^2 = 0.82$` |
| Display equation with number | `$$ … $$ {#eq-loss}` then refer with `@eq-loss` |
| Figure | `![Caption sentence.](methodology.svg){#fig-methodology fig-alt="Alt text"}` then `@fig-methodology` |
| Table | Pipe table, then a caption line `: Caption. {#tbl-results}` directly below, refer with `@tbl-results` |
| Citation of other work | `[@key]` or `@key` with the entry in `references.bib`; omit `bibliography` if nothing is cited |
| Code shown (not run) | ` ```python ` … ` ``` ` (no braces) |
| Workflow diagram as text | ` ```{mermaid} ` flowchart (rendered in the browser) |
| Interactive chart | ` ```{ojs} ` with Observable Plot and inline data (rendered in the browser; give it `//| label: fig-…` and `//| fig-cap: "…"`) |
| Callout | `::: {.callout-note}` … `:::` (use sparingly) |

**Never** use executable cells such as ` ```{python} `, ` ```{r} `,
` ```{julia} `: the site cannot run code and the note is excluded from the
build. Charts are static SVG/PNG files, or `{ojs}` blocks with inline data.

Every `@fig-`, `@tbl-`, `@eq-` reference must have a matching label, and every
`[@key]` must exist in `references.bib`.

## 7. Asset specifications

| Asset | Specification |
|---|---|
| Methodology schematic | `methodology.svg` preferred (also accepts `.png`). 16:9 or 16:10 canvas (e.g. `viewBox="0 0 1600 1000"`). Self-contained: no external fonts, images or scripts; text as `<text>` with `font-family="system-ui, sans-serif"`; include `<title>`. Light background (`#FBF7EE` or white). |
| Palette | forest `#36513C`, olive `#6E7350`, sage `#97A083`, burnt orange `#BC5C32`, tan `#DAC6A0`, ink `#2B2620`. Use colour-blind-safe contrasts and don't rely on colour alone. |
| PNG figures | ≥ 1600 px wide, ≤ 1 MB where possible (hard limit 5 MB, warning above 2 MB). |
| Originality | Draw your own schematic of the method. **Do not copy figures from the paper** unless its licence (e.g. CC BY) allows it, and then credit it in the caption. |
| `references.bib` | Valid BibTeX, unique keys (`surnameYEARword`), include `doi` fields. |
| Text | UTF-8, LF line endings. |

## 8. Scientific integrity rules

1. **Verify before writing.** Title, authors, journal, dates, volume/pages and
   DOI must match the publisher page or Crossref record. Resolve the DOI.
2. **No invented links.** Include `code-url`, `dataset-url`, `supplement-url`
   and links in section 9 only after confirming they exist and belong to the
   paper. If not found, write "No public code or data were identified" and
   omit the fields.
3. **No invented numbers.** Every quantitative result must come from the
   paper; if only the abstract was available, say so in section 12 and do not
   fabricate details of methods or results.
4. **Separate reporting from interpretation.** Phrase your own judgements
   ("This note suggests…", "A limitation not discussed by the authors…").
5. **Status.** Use `verification-status: "ai-assisted-unreviewed"`. Never state
   or imply that the site owner has read, reviewed or endorsed the note.
6. **No duplicates.** Before choosing a paper, check its lower-cased bare DOI
   against existing notes (see §9, step 1). One note per DOI.
7. **Respect copyright.** Paraphrase; quote at most a sentence or two, with
   quotation marks.

## 9. Publishing procedure

1. **Check for duplicates**: fetch
   <https://geonextgis.github.io/reading-notes-index.json> (list of published
   notes with normalised DOIs) **and** search the repository for the DOI
   (`doi: "10.…"` under `reading-notes/`). If it exists, choose another paper.
2. **Create the folder** `reading-notes/<YYYY>/<YYYY-MM-DD>-<slug>/` using
   today's date.
3. **Write `index.qmd`** from `_templates/reading-note.qmd`: fill every
   required field, delete optional lines you cannot fill, replace every
   `<…>` placeholder, follow §5–§8.
4. **Add assets** (`methodology.svg`, other figures, `references.bib`) in the
   same folder, referenced by file name.
5. **Self-check** against the checklist in §11 (and, if you can run Python,
   `python3 scripts/validate-reading-notes.py reading-notes/<YYYY>/<folder>`).
6. **Commit** only the new folder, directly to `main`, with the message
   `Add reading note: <first author> (<year>) <short title>`
   (one note per commit).
7. **Done.** The push to `main` triggers the existing GitHub Actions
   deployment (`.github/workflows/quarto_render.yml`); the note is live a few
   minutes later at
   `https://geonextgis.github.io/reading-notes/<YYYY>/<folder>/`.

## 10. Validation and what happens on failure

`scripts/validate-reading-notes.py` runs automatically:

- **On every push/PR touching notes** (`validate-reading-notes.yml`): reports
  problems as annotations and fails the check if there are FATAL or ERROR
  problems. This never blocks deployment.
- **During deployment** (`quarto_render.yml`): notes with **FATAL** problems
  are moved out of that build, so the rest of the site still deploys; the
  note stays in the repository and appears once fixed. It also writes
  `reading-notes-index.json`.

| Severity | Examples | Effect |
|---|---|---|
| FATAL | invalid YAML; wrong folder/file layout; missing or invalid required field; folder date ≠ `date`; duplicate DOI (the newer note); executable code cell; leftover `<…>` placeholder | note excluded from the site until fixed |
| ERROR | `image`/`bibliography` file missing; broken internal link or image; unknown cross-reference or citation key; category differing only in case; unknown front-matter field | note published (missing assets are skipped) but must be fixed |
| WARNING | missing standard section; length outside 1,200–3,500 words; no BibTeX block; new category; DOI with URL prefix; missing `image-alt` | informational |

Local commands (repository root; need Python 3 + PyYAML, and Quarto for `--render`):

```sh
python3 scripts/validate-reading-notes.py                     # all notes
python3 scripts/validate-reading-notes.py reading-notes/2026/2026-12-11-slug
python3 scripts/validate-reading-notes.py --render            # also render a temporary copy of the site
python3 scripts/validate-reading-notes.py --with-fixtures --render   # test the framework with _dev fixtures
```

## 11. Pre-commit checklist

- [ ] DOI not already covered; bare, lower-case comparison done
- [ ] Folder `reading-notes/YYYY/YYYY-MM-DD-slug/`, date = today = `date`
- [ ] All 12 required fields present and quoted; no empty optional fields
- [ ] `verification-status: "ai-assisted-unreviewed"`
- [ ] Bibliographic data checked against the publisher page / Crossref
- [ ] Every URL opened and confirmed
- [ ] 12 sections with the exact headings, no manual numbering, 1,500–2,500 words
- [ ] Methodology schematic created (own drawing), alt text given
- [ ] All `@fig-/@tbl-/@eq-` labels and `[@key]` citations resolve
- [ ] APA reference and BibTeX block in *Citation*
- [ ] *Verification and limitations* states what was and wasn't checked
- [ ] No executable code cells, no `<…>` placeholders
- [ ] Only the new folder is committed

## 12. Contract summary (machine-readable)

```yaml
contract: reading-note/v1
path: "reading-notes/{YYYY}/{YYYY-MM-DD}-{slug}/index.qmd"
slug_regex: "^[0-9]{4}-[0-9]{2}-[0-9]{2}-[a-z0-9]+(-[a-z0-9]+)*$"
max_folder_name_length: 80
schema: "reading-notes/_schema/reading-note.schema.json"
template: "_templates/reading-note.qmd"
required_fields: [title, description, date, publication-date, paper-authors, journal, doi,
                  paper-url, categories, keywords, full-text-access, verification-status]
optional_fields: [image, image-alt, bibliography, code-url, dataset-url, supplement-url,
                  study-region, volume, issue, pages, draft]
verification_status_for_automated_notes: ai-assisted-unreviewed
doi_format: bare, compared lower-case
sections_h2: [Executive summary, Research background and knowledge gap,
              Data and experimental design, Methodology and model architecture,
              Key results and scientific findings, Scientific novelty and contributions,
              Critical evaluation, Research implications and future directions,
              Reproducibility and research resources, Overall assessment, Citation,
              Verification and limitations]
sections_h3:
  Methodology and model architecture: [Methodological workflow, Visual methodology schematic]
  Critical evaluation: [Strengths, Limitations, Unresolved research questions, Potential improvements]
generated_do_not_write: [publication details panel, section numbers, reading time,
                         disclosure, previous/next links]
forbidden: [executable code cells, level-1 headings, template placeholders,
            files outside the note folder, edits to site configuration]
word_count_target: [1500, 2500]
asset_max_bytes: 5242880
existing_notes_index: "https://geonextgis.github.io/reading-notes-index.json"
commit_branch: main
commit_message: "Add reading note: {first author} ({year}) {short title}"
validator: "python3 scripts/validate-reading-notes.py"
```
