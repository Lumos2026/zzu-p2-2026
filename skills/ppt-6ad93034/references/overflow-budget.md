# Overflow budget

`fit_body` estimates capacity as `chars_per_line = width / (font_pt/72 * k)` with
`k = 1.0` for CJK and `0.5` for latin, and `lines = height / (font_pt/72 * 1.28)`.

Order of remedies:

1. shorten the bullet (keep the claim, drop the qualifier);
2. move detail into the notes;
3. step the font down to 12 pt — never below;
4. split into two pages.

Truncation is a last resort and is recorded in `warnings`, because a truncated
bullet in a submitted deck is a defect, not a style choice.
