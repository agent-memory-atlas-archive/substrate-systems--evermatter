## Why

A person who limits a search to pictures and types a word that is written in one of them often does not get that picture. The restriction switches the chance band off and raises the fusion weight of the CLIP lane for every picture. A picture that matches only by chance then outvotes the page that both word lanes rank first. The same search without the restriction finds the page.

## What Changes

- In a search restricted to pictures, only a picture that clears the chance band votes, and it votes with the raised weight.
- Every other picture stays in the results. Its similarity orders it among the pictures that no lane voted for.
- In a library too small to measure chance, every picture votes with the normal weight.
- A failed BM25 lane adds `bm25` to the caller's `degraded` list, as the vector and CLIP lanes do.

## Capabilities

### Modified Capabilities

- `search-lane-relevance`: a restriction to pictures no longer lets a chance match lead, and a failed word lane is reported.

## Impact

`find_candidates.py`, `clip_index.py`, the comment on `clip_media_restricted_weight`, and their tests. No stored data, tool schema or setting changes. Restrictions by file kind and by recognised person share the rule.
