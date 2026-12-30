-- Turns the plain Quarto blocks of the case study into the site's components:
--   a table                     -> a box that scrolls by itself, so the page never does
--   a collapsed callout         -> <details class="note">, which needs no framework script
--   a light and dark image pair -> <figure class="fig"> with an "enlarge" button (case-study.js shows it)

local function html(text) return pandoc.RawBlock("html", text) end

local function escape(text)
  return (text:gsub("&", "&amp;"):gsub("<", "&lt;"):gsub(">", "&gt;"):gsub('"', "&quot;"))
end

local NOTE_HEAD = [[<details class="note glow"><summary>
<svg class="icon note-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h14"/><path class="note-bar" d="M12 5v14"/></svg>
<span class="note-title">%s</span><span class="note-state" aria-hidden="true">Show</span></summary><div class="note-body">]]

local ZOOM = [[<button type="button" class="fig-zoom icon-btn" aria-label="Enlarge figure" hidden>
<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path class="z-tr" d="M15 4h5v5"/><path class="z-bl" d="M9 20H4v-5"/><path class="z-tl" d="M9 4H4v5"/><path class="z-br" d="M15 20h5v-5"/></svg></button></figure>]]

function Table(tbl)
  return pandoc.Div({ tbl }, { class = "table-box" })
end

function Callout(callout)
  local title = escape(pandoc.utils.stringify(callout.title or "Details"))
  local blocks = pandoc.List({ html(NOTE_HEAD:format((title:gsub("%%", "%%%%")))) })
  blocks:extend(quarto.utils.as_blocks(callout.content))
  blocks:insert(html("</div></details>"))
  return blocks
end

function Para(para)
  local images = pandoc.List()
  for _, inline in ipairs(para.content) do
    if inline.t == "Image" and (inline.classes:includes("light-content") or inline.classes:includes("dark-content")) then
      images:insert(inline)
    elseif inline.t ~= "Space" and inline.t ~= "SoftBreak" then
      return nil
    end
  end
  if #images == 0 then return nil end
  return { html('<figure class="fig glow">'), pandoc.Plain(images), html(ZOOM) }
end
