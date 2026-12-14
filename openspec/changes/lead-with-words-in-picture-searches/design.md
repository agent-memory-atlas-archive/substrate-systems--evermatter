## Context

Search fuses word, text-vector and picture-vector lanes by rank. Rank fusion sees only an order, so the best of many unrelated pictures looks the same as a true match. The chance band makes that difference: it measures what similarity the best unrelated picture reaches. An earlier change switched the band off under a picture restriction, because the band would hide the weak match that the person means.

## Goals / Non-Goals

- A restriction to pictures changes which pages the search lists. It does not turn a chance match into evidence.
- A picture that the query describes still leads.
- Non-goal: a new threshold, a new setting or a rule that reads the words of the query.

## Decisions

**A picture votes only when it clears the band. The others are listed.** The vote keeps the raised weight of 5. Listed pictures get a fusion weight that orders them by similarity and cannot outrank a vote. This is the band's existing rule, with "hide" replaced by "list".

Alternatives:

- *Raise every picture when any picture clears the band.* One chance clearance brings the old failure back for the whole search.
- *Keep the normal weight for pictures below the band.* With two query words the keyword lane is empty, so a chance picture ties with the page that holds the rare word.
- *Raise the keyword lane too.* It puts more exact words first. That lane matches substrings, so a short description such as "cat" would put every page that holds "category" above the photo.
- *No raised weight at all.* Pictures that the query describes lose first place to pages that share a word with it.

**A library too small to measure chance keeps equal votes.** Nothing shows that a picture match is real there, so nothing earns the raised weight.

## Risks / Trade-offs

- [The band lets an unrelated picture clear now and then] → that picture leads, and the page with the word follows it.
- [A description whose picture does not clear the band depends on the word and text lanes] → the picture stays listed by similarity.
