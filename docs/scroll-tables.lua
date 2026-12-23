-- Put each table in its own scrolling box, so a wide one scrolls by itself and the page never does.
function Table(tbl)
  return pandoc.Div({ tbl }, { class = "table-responsive" })
end
