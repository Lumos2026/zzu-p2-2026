# Fit checklist

1. Which layout did each page get? (`result.json.deck.slides` + the per-slide log)
2. Did any text get shortened? (`warnings` — each shortening is named)
3. Are the theme fonts still the theme's fonts? (the builder never sets a family)
4. Is the footer/slide number still the template's? (it was never re-created)
5. Did the PDF render match the PPTX? (compare `deck.pdf` page N with the plan)
6. Was any slide of the supplied deck deleted? (it should not be)
