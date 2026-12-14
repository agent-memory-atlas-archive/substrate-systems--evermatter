## MODIFIED Requirements

### Requirement: A Search Restricted To Pictures Ranks By Picture Match

A search SHALL be restricted to pictures when the caller's own filters require `page.file_type` to be `image` or `video`, or name recognised people. Such a search SHALL NOT withhold a picture that does not clear the chance band. In its CLIP lane only a picture that clears the band SHALL vote, with the setting `clip_media_restricted_weight` in place of the intent weight. Every other lane, and every other search, SHALL keep its weights and the chance band.

#### Scenario: A weak picture match is ranked among pictures

- **WHEN** a search is restricted to images and the query's best image similarity does not clear the chance maximum
- **THEN** the search still lists the images, and those that no other lane found follow by similarity
- **AND** the trace reports the band as `applied`, `media_restricted` as true and the count of pictures without a vote

#### Scenario: A picture that the query describes leads

- **WHEN** a search is restricted to images and one picture clears the chance band
- **THEN** that picture ranks above an image page that only shares a word with the query

#### Scenario: A restriction that admits notes keeps the band

- **WHEN** the caller's filters admit images and notes
- **THEN** the CLIP lane applies the chance band as for an unfiltered search

#### Scenario: A filter that names no picture kind keeps the band

- **WHEN** the caller's filters name no file kind and every page they admit happens to be a picture
- **THEN** the CLIP lane applies the chance band as for an unfiltered search

## ADDED Requirements

### Requirement: A Chance Picture Match Is Listed Without A Vote

In a search restricted to pictures, a picture that does not clear the chance band and that no other lane found SHALL rank below every page that has a vote, ordered by similarity. When the library has no measurable chance level, every picture SHALL vote with the CLIP lane's intent weight.

#### Scenario: A word written in a picture leads pictures that match by chance

- **WHEN** a search is restricted to images or to videos, one eligible page holds a query word, and no picture clears the chance band
- **THEN** that page ranks first, even when its picture is the least similar one
- **AND** it still ranks first when the query adds a word that no page holds

#### Scenario: A small library gives no picture a raised vote

- **WHEN** a search is restricted to images in a library too small to measure chance
- **THEN** the CLIP lane votes with its intent weight

### Requirement: A Failed Word Lane Is Reported

When the BM25 lane fails during a search and the search continues without it, the result SHALL name `bm25` in `degraded`, as it does for a failed vector or CLIP lane.

#### Scenario: The word index fails

- **WHEN** the BM25 lane raises an error and another lane finds pages
- **THEN** the search returns those pages
- **AND** `degraded` names `bm25`
