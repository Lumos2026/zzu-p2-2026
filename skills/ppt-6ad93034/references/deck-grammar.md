# Deck grammar

| Element | Rule |
|---|---|
| title | a sentence that asserts something; <= 12 words |
| body | <= 6 lines, <= 18 words each; parallel grammatical form |
| figure | one per page, inside the content placeholder, aspect preserved |
| notes | 1-2 sentences of narration + the evidence block |
| footer | owned by the template, never re-created by hand |
| section | a divider only when the talk has more than ~10 pages |

Anti-patterns that the audit catches: text past the slide edge (E007), text taller
than its placeholder (E001), a page with no evidence (E003), notes that repeat the
bullets (E005 fires when no locator is present).
