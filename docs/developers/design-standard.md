# Design standard

The rules every page of the map follows, so the interface looks like one
product and is easy to read. The tokens and components are in
[`ui.css`](../../ui.css); a page links it before its own styles. The
"How this map is made" dialog ([`methodology.css`](../../methodology.css))
is the reference page built on it.

## The rules

1. **One brand colour, used for one job.** The yellow-to-orange gradient
   (`--brand-grad`) marks what is chosen or what to do next: the selected
   view, step, card, filter or the one primary button in a view. It is
   never decoration.
2. **Text on the brand is always dark** (`--on-brand`, #16181d): 7.6:1 or
   better along the whole gradient, in both themes.
3. **`--accent` is for text and lines, never a fill behind text.** In the
   light theme it is a dark brown chosen to read on white. Filled behind
   dark text it measured 3.3:1, which is what made selected buttons
   unreadable.
4. **A chosen card gets a brand ring and a faint warm tint, nothing else.**
   Its text stays exactly as readable as its neighbours'.
5. **Show the content, then the detail.** A reader should see what each
   part is without clicking: cards show their first sentence; the full text
   and the developer detail open below the chosen one.
6. **Three control types, each with one meaning.**

   | Control | Use for | Selected looks like |
   | --- | --- | --- |
   | Segmented (`.ui-seg`) | Switching between whole views | Brand fill, dark text |
   | Chips (`.ui-chip`) | Filters, labels with counts | Brand fill when on; outline when off |
   | Tabs (`.ui-tabs`) | Sections of one thing | Ink text, 3 px brand underline |

7. **Buttons come in three weights.** `.ui-btn` (outline) for most actions,
   `.ui-btn.primary` (brand) for the one main action, `.ui-btn.ghost` (text
   only) for previous/next and quiet links. `.sm` inside lists.
8. **Two depths.** Cards sit flat on `--card-2`; a chosen card or an open
   panel lifts with `--shadow-1`; a dialog uses `--shadow-pop`. No other
   shadows.
9. **Fixed scales.** Radius: 8 px (buttons, rows), 12 px (cards), 16 px
   (dialogs), pill (segmented, chips). Spacing: the page's `--s1`…`--s5`
   (4, 8, 12, 16, 22 px). Type: 22 px dialog title, 18 px section, 14 px
   body, 12–12.5 px secondary, 11 px uppercase labels (`.ui-eyebrow`).
10. **Every control shows keyboard focus the same way**: the orange ring
    (`--focus-ring`), on `:focus-visible` only.
11. **Both themes, every time.** The dark theme is the base and
    `html.light` re-colours tokens; a component never hard-codes a colour
    that only works in one theme.
12. **Narrow screens scroll sideways rather than shrink.** Rows of steps or
    views keep their size and scroll; card grids stack; dialogs go full
    screen under 760 px.

## Checking a page

Run in the browser console on the page, in both themes:
[`tools/contrast_check.js`](../../tools/contrast_check.js) (4.5:1 for text)
and [`tools/overflow_check.js`](../../tools/overflow_check.js). Look at it at
375 px and 1400 px wide.

## The map page

`rooftop-solar.html` keeps its own class names, because its script switches
them (`.active`, `.on`), and styles them from `ui.css` tokens in one block
("Map controls on the design standard"); `bill_tool.js` does the same for
the roof card's choices, with fallbacks for a page without `ui.css`.

| Map control | Standard type |
| --- | --- |
| Heat Map / Panel Layout (`.toggle-btn`, desktop and phone), Average / Sunny day (`.curve-seg`), the card's choices (`.sx-seg`) | Segmented |
| Layer switches in Advanced (`.corner-btn.active`, `aria-pressed`), the building filter (`.btype-chip`), report reasons (`.flag-chip`) | Chips |
| Assumptions dialog (`.settings-tab`), chart lightbox (`.sx-bigtabs`) | Tabs |
| Corner and Advanced buttons, search toggle, card actions (`.flag-btn`, `.sx-btn`, `.sx-explore`), edit-panels bar | Secondary button; the edit bar's current tool and Send are primary |
| Collapse, "Totals for all buildings", "Filter buildings", card close and share | Ghost |

Left as they are, because their colour carries meaning rather than marking
a choice: the green saving box and money pills, the heat-map, payback and
facet legends, the slider fills, and the Sun simulation panel.

## Not yet on the standard

`wholesale.html`, `build-maps.html` and the contributor tools
(`mark_roofs.html`, `rate_roofs.html`, `ridge_tracer.html`) predate it and
keep their own styles. Move each onto `ui.css` in its own change, judged on
renders in both themes.
