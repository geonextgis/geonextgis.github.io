--[[
reading-note.lua — Quarto filter applied to every reading note
(enabled in reading-notes/_metadata.yml).

Builds, from the note's front matter, so that authors never write them by hand:
  * the "Publication details" panel at the top of the note
  * the estimated reading time
  * previous / next note navigation (by note `date`)
  * the standard disclosure at the end of the note

It also makes optional assets safe: a `bibliography` file that does not exist
is dropped with a warning instead of failing the whole site build.

See READING_NOTES_GUIDE.md for the metadata contract.
]]

local WORDS_PER_MINUTE = 200
local MAX_AUTHORS = 12

-- ---------------------------------------------------------------- helpers

local function log_warn(msg)
  if quarto and quarto.log and quarto.log.warning then
    quarto.log.warning("[reading-note] " .. msg)
  else
    io.stderr:write("[reading-note] WARNING: " .. msg .. "\n")
  end
end

local function str(v)
  if v == nil then return nil end
  local s = pandoc.utils.stringify(v)
  s = s:gsub("^%s+", ""):gsub("%s+$", "")
  if s == "" then return nil end
  return s
end

-- Metadata value -> list of non-empty strings (accepts a scalar or a list).
local function str_list(v)
  local out = {}
  if v == nil then return out end
  local t = pandoc.utils.type(v)
  if t == "List" then
    for _, x in ipairs(v) do
      local s = str(x)
      if s then table.insert(out, s) end
    end
  else
    local s = str(v)
    if s then table.insert(out, s) end
  end
  return out
end

local function file_exists(path)
  local f = io.open(path, "r")
  if f then f:close() return true end
  return false
end

local function dirname(path)
  return path:match("^(.*)[/\\][^/\\]*$") or "."
end

local function is_dir(path)
  local ok, entries = pcall(pandoc.system.list_directory, path)
  return ok and entries ~= nil
end

-- "https://doi.org/10.1/ABC", "doi:10.1/abc" -> "10.1/abc"
local function normalize_doi(doi)
  if not doi then return nil end
  local d = doi:lower()
  d = d:gsub("^%s+", ""):gsub("%s+$", "")
  d = d:gsub("^https?://dx%.doi%.org/", "")
  d = d:gsub("^https?://doi%.org/", "")
  d = d:gsub("^doi:%s*", "")
  if d == "" then return nil end
  return d
end

local MONTHS = { "January", "February", "March", "April", "May", "June", "July",
  "August", "September", "October", "November", "December" }

-- "2024-03-07" -> "7 March 2024"; "2024-03" -> "March 2024"; "2024" -> "2024"
local function format_date(s)
  if not s then return nil end
  local y, m, d = s:match("^(%d%d%d%d)%-(%d%d)%-(%d%d)")
  if y then return tonumber(d) .. " " .. MONTHS[tonumber(m)] .. " " .. y end
  y, m = s:match("^(%d%d%d%d)%-(%d%d)$")
  if y then return MONTHS[tonumber(m)] .. " " .. y end
  return s
end

local function link(text, url)
  return pandoc.Link(pandoc.Inlines(text), url)
end

local function inlines_join(list, sep)
  local out = pandoc.Inlines({})
  for i, item in ipairs(list) do
    if i > 1 then out:insert(pandoc.Str(sep)) out:insert(pandoc.Space()) end
    out:extend(item)
  end
  return out
end

-- ------------------------------------------------- labels for enumerations

local ACCESS_LABELS = {
  ["open-access"] = "Open access",
  ["free-to-read"] = "Free to read",
  ["preprint-available"] = "Preprint freely available",
  ["subscription"] = "Subscription / paywalled",
  ["unknown"] = "Not determined",
}

local STATUS = {
  ["ai-assisted-unreviewed"] = {
    label = "AI-assisted, not reviewed by the site author",
    text = "This reading note was prepared with AI assistance. It contains explanations, " ..
      "summaries and independent interpretations of the original publication that have " ..
      "not been reviewed by the site author and may contain errors or omissions. It does " ..
      "not represent the views of the paper's authors. Please consult and cite the " ..
      "original publication rather than this note.",
  },
  ["ai-assisted-reviewed"] = {
    label = "AI-assisted, reviewed by the site author",
    text = "This reading note was prepared with AI assistance and subsequently reviewed by " ..
      "the site author. It contains independent interpretations that may differ from the " ..
      "views of the paper's authors. Please consult and cite the original publication.",
  },
  ["author-written"] = {
    label = "Written by the site author",
    text = "This reading note reflects my own reading and interpretation of the original " ..
      "publication, which may differ from the views of the paper's authors. Please " ..
      "consult and cite the original publication.",
  },
}
local DEFAULT_STATUS = "ai-assisted-unreviewed"

-- ------------------------------------------------------------ word count

local function count_words(blocks)
  local n = 0
  pandoc.Blocks(blocks):walk({
    Str = function(el)
      if el.text:match("%w") then n = n + 1 end
    end,
    -- code and maths are read more slowly; count them as words too
    Code = function(el) for _ in el.text:gmatch("%S+") do n = n + 1 end end,
  })
  return n
end

-- ----------------------------------------------------- previous / next

-- Reads the YAML front matter of a .qmd file into a pandoc Meta table.
local function read_front_matter(path)
  local f = io.open(path, "r")
  if not f then return nil end
  local text = f:read("*a")
  f:close()
  local yaml = text:match("^%s*%-%-%-\r?\n(.-)\r?\n%-%-%-")
  if not yaml then return nil end
  local ok, doc = pcall(pandoc.read, "---\n" .. yaml .. "\n---\n", "markdown")
  if not ok or not doc then return nil end
  return doc.meta
end

local function is_true(v)
  if v == nil then return false end
  if type(v) == "boolean" then return v end
  return str(v) == "true"
end

-- All notes as { year, slug, date, title }, oldest first.
local function collect_notes(notes_root)
  local notes = {}
  local ok, years = pcall(pandoc.system.list_directory, notes_root)
  if not ok then return notes end
  for _, year in ipairs(years) do
    local year_dir = notes_root .. "/" .. year
    if year:match("^%d%d%d%d$") and is_dir(year_dir) then
      local _, slugs = pcall(pandoc.system.list_directory, year_dir)
      for _, slug in ipairs(slugs or {}) do
        local index = year_dir .. "/" .. slug .. "/index.qmd"
        if not slug:match("^[_.]") and file_exists(index) then
          local meta = read_front_matter(index)
          if meta and not is_true(meta.draft) then
            table.insert(notes, {
              year = year, slug = slug,
              date = str(meta.date) or slug:sub(1, 10),
              title = str(meta.title) or slug,
            })
          end
        end
      end
    end
  end
  table.sort(notes, function(a, b)
    if a.date == b.date then return a.slug < b.slug end
    return a.date < b.date
  end)
  return notes
end

local function pager_block(input_file)
  -- notes live at <project>/reading-notes/<year>/<slug>/index.qmd
  local note_dir = dirname(input_file)
  local slug = note_dir:match("([^/\\]+)$")
  local year_dir = dirname(note_dir)
  local notes_root = dirname(year_dir)
  local notes = collect_notes(notes_root)

  local pos
  for i, n in ipairs(notes) do
    if n.slug == slug then pos = i break end
  end
  if not pos then return nil end

  local function cell(note, label, cls)
    if not note then
      return pandoc.Div({}, pandoc.Attr("", { cls, "rn-pager-empty" }))
    end
    local href = "../../" .. note.year .. "/" .. note.slug .. "/index.qmd"
    return pandoc.Div({
      pandoc.Plain({ pandoc.Span(pandoc.Inlines(label), pandoc.Attr("", { "rn-pager-label" })) }),
      pandoc.Plain({ link(note.title, href) }),
    }, pandoc.Attr("", { cls }))
  end

  local prev, nxt = notes[pos - 1], notes[pos + 1]
  if not prev and not nxt then return nil end
  return pandoc.Div({
    cell(prev, "← Previous note", "rn-pager-prev"),
    cell(nxt, "Next note →", "rn-pager-next"),
  }, pandoc.Attr("", { "rn-pager" }, { ["aria-label"] = "Reading note navigation" }))
end

-- --------------------------------------------------- publication panel

local function details_panel(meta, minutes)
  local rows = {}
  local function row(term, inlines)
    if inlines and #inlines > 0 then
      table.insert(rows, { pandoc.Inlines(term), { pandoc.Plain(inlines) } })
    end
  end

  -- Authors
  local authors = str_list(meta["paper-authors"])
  if #authors > 0 then
    local shown = {}
    for i, a in ipairs(authors) do
      if i > MAX_AUTHORS then break end
      table.insert(shown, a)
    end
    local text = table.concat(shown, ", ")
    if #authors > MAX_AUTHORS then text = text .. ", et al." end
    row("Authors", pandoc.Inlines(text))
  end

  -- Journal (+ volume/issue/pages when given)
  local journal = str(meta.journal)
  if journal then
    local j = pandoc.Inlines({ pandoc.Emph(pandoc.Inlines(journal)) })
    local extra = {}
    local vol = str(meta.volume) or ""
    if str(meta.issue) then vol = vol .. "(" .. str(meta.issue) .. ")" end
    if vol ~= "" then table.insert(extra, vol) end
    if str(meta.pages) then table.insert(extra, str(meta.pages)) end
    if #extra > 0 then j:extend(pandoc.Inlines(", " .. table.concat(extra, ", "))) end
    row("Journal", j)
  end

  row("Published", format_date(str(meta["publication-date"])) and pandoc.Inlines(format_date(str(meta["publication-date"]))))

  local doi = normalize_doi(str(meta.doi))
  if doi then
    meta.doi = pandoc.MetaString(doi)  -- bare DOI for Quarto's own <meta> tags
    row("DOI", pandoc.Inlines({ link(doi, "https://doi.org/" .. doi) }))
  end

  local paper_url = str(meta["paper-url"])
  if paper_url then row("Article", pandoc.Inlines({ link("Publisher page", paper_url) })) end

  local access = str(meta["full-text-access"])
  if access then row("Full text", pandoc.Inlines(ACCESS_LABELS[access] or access)) end

  local region = str(meta["study-region"])
  if region then row("Study region", pandoc.Inlines(region)) end

  -- Resources
  local res = {}
  local function add_res(key, label)
    for i, url in ipairs(str_list(meta[key])) do
      local l = label
      if i > 1 then l = label .. " " .. i end
      table.insert(res, pandoc.Inlines({ link(l, url) }))
    end
  end
  add_res("code-url", "Code")
  add_res("dataset-url", "Data")
  add_res("supplement-url", "Supplementary material")
  if #res > 0 then
    row("Resources", inlines_join(res, " ·"))
  else
    row("Resources", pandoc.Inlines("No public code or data identified"))
  end

  local kws = str_list(meta.keywords)
  if #kws > 0 then row("Keywords", pandoc.Inlines(table.concat(kws, "; "))) end

  local note = {}
  local note_date = format_date(str(meta.date))
  if note_date then table.insert(note, "Published " .. note_date) end
  if minutes then table.insert(note, minutes .. " min read") end
  if #note > 0 then row("This note", pandoc.Inlines(table.concat(note, " · "))) end

  local status = str(meta["verification-status"]) or DEFAULT_STATUS
  local s = STATUS[status] or STATUS[DEFAULT_STATUS]
  row("Status", pandoc.Inlines({ link(s.label, "#rn-disclosure") }))

  if #rows == 0 then return nil end
  return pandoc.Div({
    pandoc.Header(2, pandoc.Inlines("Publication details"),
      pandoc.Attr("publication-details", { "unnumbered", "rn-details-title" })),
    pandoc.DefinitionList(rows),
  }, pandoc.Attr("", { "rn-details" }))
end

local function disclosure_block(meta)
  local status = str(meta["verification-status"]) or DEFAULT_STATUS
  if not STATUS[status] then
    log_warn("unknown verification-status '" .. status .. "', treating it as " .. DEFAULT_STATUS)
    status = DEFAULT_STATUS
  end
  return pandoc.Div({
    pandoc.Para({ pandoc.Strong(pandoc.Inlines("About this note.")), pandoc.Space(),
      table.unpack(pandoc.Inlines(STATUS[status].text)) }),
  }, pandoc.Attr("rn-disclosure", { "rn-disclosure" }, { role = "note" }))
end

-- ------------------------------------------------------------------ main

local function input_file()
  if quarto and quarto.doc and quarto.doc.input_file then
    return quarto.doc.input_file
  end
  return PANDOC_STATE.input_files[1]
end

-- Drop bibliography entries whose files do not exist (optional asset).
local function check_bibliography(meta, base)
  if meta.bibliography == nil then return end
  local keep = {}
  for _, b in ipairs(str_list(meta.bibliography)) do
    local path = b
    if not b:match("^/") then path = base .. "/" .. b end
    if file_exists(path) then
      table.insert(keep, b)
    else
      log_warn("bibliography '" .. b .. "' not found next to " .. base .. "; citations will not be resolved")
    end
  end
  if #keep == 0 then
    meta.bibliography = nil
  else
    meta.bibliography = pandoc.List(keep):map(function(x) return pandoc.MetaString(x) end)
  end
end

function Pandoc(doc)
  local meta = doc.meta
  local file = input_file()
  local base = file and dirname(file) or "."

  check_bibliography(meta, base)

  local words = count_words(doc.blocks)
  local minutes = math.max(1, math.ceil(words / WORDS_PER_MINUTE))

  local blocks = pandoc.Blocks({})
  local panel = details_panel(meta, minutes)
  if panel then blocks:insert(panel) end
  blocks:extend(doc.blocks)
  blocks:insert(disclosure_block(meta))
  if file then
    local ok, pager = pcall(pager_block, file)
    if ok and pager then
      blocks:insert(pager)
    elseif not ok then
      log_warn("could not build previous/next navigation: " .. tostring(pager))
    end
  end

  doc.blocks = blocks
  doc.meta = meta
  return doc
end
