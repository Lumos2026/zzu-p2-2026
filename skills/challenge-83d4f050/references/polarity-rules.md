# Polarity rules

1. Polarity belongs to the relation kind. `activate` is positive, `inhibit` is
   negative; there is no "negative activation".
2. `Edge.__post_init__` rejects `polarity:"negative"` on an `activate` edge. That
   exception is intentional: it is the machine version of "do not draw an
   inhibition as an activation".
3. Negation flips activation to inhibition, never the reverse: "does not inhibit"
   is ambiguous in most papers and should be left out of the figure, with a note.
4. The same pair with both polarities in the source is a conflict. Draw both if the
   source describes a context-dependent switch; otherwise draw neither and put the
   sentence pair in `uncertainty`.
5. Colour is never the only carrier: the head shape differs too, so the figure
   survives greyscale printing.
