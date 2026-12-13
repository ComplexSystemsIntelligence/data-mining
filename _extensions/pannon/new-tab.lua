-- new-tab.lua – links that launch programs open in a new browser tab.
--
-- Colab, Binder, notebook, Python source, app and GitHub source links, as well as every
-- link pointing to another website, get target="_blank" rel="noopener", so the reader can
-- try the code while continuing to read the book on the original tab. Links within the book
-- and to the other volumes of the series stay on the same tab. Affects HTML output only.

local SERIES = "complexsystemsintelligence.github.io"

local PROGRAM = {
  "colab%.research%.google%.com", "mybinder%.org", "jupyterlite",
  "%.ipynb$", "%.ipynb[?#]", "%.py$", "%.py[?#]", "/_downloads/",
  "^apps/", "/apps/", "^alkalmazasok/", "/alkalmazasok/",
  "^notebooks/", "/notebooks/", "^notebookok/", "/notebookok/",
  "github%.com/[^/]+/[^/]+/blob/", "github%.com/[^/]+/[^/]+/tree/", "github%.com/[^/]+/[^/]+/raw/",
}

local function uj_lapon(href)
  if href == nil or href == "" or href:sub(1, 1) == "#" or href:match("^mailto:") then
    return false
  end
  local kis = href:lower()
  for _, minta in ipairs(PROGRAM) do
    if kis:find(minta) then return true end
  end
  local gazda = kis:match("^https?://([^/?#]+)")
  return gazda ~= nil and gazda ~= SERIES
end

function Link(el)
  if not FORMAT:match("html") then return nil end
  if el.attributes["target"] == nil and uj_lapon(el.target) then
    el.attributes["target"] = "_blank"
    local rel = el.attributes["rel"]
    if rel == nil or rel == "" then
      el.attributes["rel"] = "noopener"
    elseif not rel:find("noopener") then
      el.attributes["rel"] = rel .. " noopener"
    end
    return el
  end
  return nil
end
