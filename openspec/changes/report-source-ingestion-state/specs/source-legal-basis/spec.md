## ADDED Requirements

### Requirement: Every Source carries a legal-basis label from a registry

Filing SHALL set one legal-basis label, or the visible state `unlabelled`, on every Source and derivative. The labels SHALL live in the `legal-bases` pack. The shipped labels SHALL be `owned-or-licensed`, `user-private-copy`, `tdm-temporary`, `derived`, `reference` and `personal-data-import`. Code SHALL branch only on a label's closed attributes (`retention`, `natural_person_only`, `declarable`, `default_for`), never on its key.

#### Scenario: A fetched page on Cloud
- **WHEN** a Cloud cell's `link-acquisition` route files a page
- **THEN** the Source carries the label `tdm-temporary`

#### Scenario: A link-only save
- **WHEN** a save keeps only the link
- **THEN** the Source carries the label `reference`

#### Scenario: A derivative
- **WHEN** the service files a frame or a transcript derived from a Source
- **THEN** the derivative carries the label `derived`

### Requirement: Each label has one closed retention behaviour

Each label SHALL name one retention behaviour from the closed set `keep-original`, `delete-after-derivation` and `reference-only`. `keep-original` SHALL keep the original. `reference-only` SHALL keep the link and the metadata and no copy. A vault overlay, or the deployment setting on Cloud, MAY change a label's behaviour.

#### Scenario: A link-only save keeps no copy
- **WHEN** a Source carries a label whose behaviour is `reference-only`
- **THEN** the Source holds the link and the metadata and no copy of the item

### Requirement: Deletion after derivation keeps a receipt

`delete-after-derivation` SHALL delete the original once every applicable enrichment of the Source has settled. The Source SHALL keep a receipt with the size, deletion time, label and a keyed digest of the original under a key the vault holds, never a plaintext file name. The receipt SHALL state when the service's backup and media-store copies expire, or `unknown`. The `original` entry SHALL then read `unavailable`.

#### Scenario: A fetched page under a deleting label
- **WHEN** a label's behaviour is `delete-after-derivation` and every applicable enrichment of a Source has settled
- **THEN** the service deletes the original and keeps the receipt
- **AND** the `original` entry reads `unavailable` with "deleted after derivation; receipt kept"

#### Scenario: The receipt names no file
- **WHEN** an agent reads the receipt of a deleted original
- **THEN** the receipt holds a keyed digest with its algorithm identifier and no file name
- **AND** it states the date when the backup and media-store copies expire

### Requirement: A retention change applies only to later Sources

Filing SHALL read a label's retention behaviour at filing time. A change to a label's behaviour SHALL apply only to Sources filed after the change. No setting change SHALL delete an existing original.

#### Scenario: A setting change does not reach back
- **WHEN** an owner changes a label's behaviour to `delete-after-derivation`
- **THEN** Sources filed before the change keep their originals

### Requirement: No shipped default deletes an original

The shipped pack SHALL NOT give any label a behaviour that deletes an original or stops keeping one that the service keeps today. `tdm-temporary` SHALL ship with `keep-original`. `reference` SHALL ship with `reference-only`, which matches today's link-only save.

#### Scenario: A fetched page under the shipped pack
- **WHEN** a fetch files a page under the shipped pack
- **THEN** the service keeps the page's original, as it does today

### Requirement: The route, the column and the person kind set the label

Filing SHALL take the label from the intake route, the deployment column and the tenant's person kind, through each label's `default_for`. A personal server's own fetch for a natural-person owner SHALL carry `user-private-copy`. A fetch in a Cloud column SHALL carry `tdm-temporary`. An upload by a natural-person tenant SHALL carry `user-private-copy`. A personal server SHALL be a natural-person tenant unless its setting says otherwise.

#### Scenario: A person's upload
- **WHEN** a person in a natural-person tenant uploads a recording
- **THEN** the Source carries `user-private-copy`

#### Scenario: A reserved page kept on a personal server
- **WHEN** a personal server owned by a natural person fetches and keeps a page that reserves text and data mining
- **THEN** the Source carries `user-private-copy`, and its opt-out results record the reservation

### Requirement: Every intake route has a listed label

The shipped `default_for` values SHALL cover these routes: page fetch, link-only save, `save_source` with `content`, `save_source` with `files`, `upload_files`, `evermatter save`, `save_evidence`, `imports.file`, `media.attach_speech`, provider pulls, Cloud vault import and the service's own derivation. Any other route, and an imported Source with no label, SHALL read `unlabelled` with the route named, never a guessed label.

#### Scenario: A speech result attached by the owner's agent
- **WHEN** an agent attaches a transcript with `media.attach_speech`
- **THEN** the transcript carries the label `derived`

#### Scenario: An imported Source without a label
- **WHEN** a Cloud vault import brings in a Source that carries no label
- **THEN** the Source reads `unlabelled`, and the reply names the import route

#### Scenario: An unlabelled Source keeps its original
- **WHEN** a Source reads `unlabelled`
- **THEN** the service keeps its original

### Requirement: A person may declare a declarable label

A person MAY declare a label on an upload with `options={"legal_basis": ...}` only when that label's `declarable` attribute is true. In the shipped pack only `owned-or-licensed` SHALL be declarable. The Source SHALL record who declared the label. Nothing SHALL check the declaration.

#### Scenario: A declared licence
- **WHEN** a person uploads a file with `options={"legal_basis": "owned-or-licensed"}`
- **THEN** the Source carries `owned-or-licensed` and records that the person declared it

#### Scenario: A label that is not declarable
- **WHEN** a caller sends `options={"legal_basis": "tdm-temporary"}`
- **THEN** the service refuses and lists the labels whose `declarable` is true

#### Scenario: A vault makes another label declarable
- **WHEN** a vault overlay sets `declarable: true` on a label of its own
- **THEN** a person may declare that label, with no code change

### Requirement: A legal-person tenant never receives a private-copy label

A legal-person tenant SHALL NOT receive `user-private-copy` or any `natural_person_only` label. A Cloud cell's person kind SHALL come from its deployment column, as the `legal-bases` pack's `columns` map declares. Its configuration SHALL name the label for its uploads.

#### Scenario: A business cell's upload
- **WHEN** a person uploads a file to a cell in a column whose person kind is `legal`
- **THEN** the Source carries the cell's upload label, never `user-private-copy`

### Requirement: The upload label is checked when the column changes

`cellctl` SHALL validate a cell's upload label when an operator changes the cell's column. It SHALL refuse a change to a `legal` column without an upload label, or with a `natural_person_only` one. Reconcile SHALL NOT fail closed. A `legal` cell with a missing or invalid upload label SHALL still render and serve; its uploads SHALL read `unlabelled`, and `cellctl` status SHALL name the setting.

#### Scenario: A column change without an upload label
- **WHEN** an operator moves a cell to a `legal` column and its configuration names no upload label
- **THEN** `cellctl` refuses the change and names the missing setting

#### Scenario: A column change to private copy
- **WHEN** an operator moves a cell to a `legal` column with `user-private-copy` as its upload label
- **THEN** `cellctl` refuses the change and says that a legal person cannot hold private copies

#### Scenario: Reconcile meets a missing upload label
- **WHEN** reconcile renders a `legal` cell whose upload label is missing
- **THEN** the cell renders and serves, its uploads read `unlabelled`, and `cellctl` status names the setting

### Requirement: Nothing inspects private uploads

No code path SHALL inspect the content of an upload to choose a label, to check ownership or to find infringing material.

#### Scenario: An upload is labelled
- **WHEN** a person uploads a file
- **THEN** filing sets its label from the route and the tenant's configuration, without reading the file's content for that purpose

### Requirement: No copy is shared across tenants

The duplicate check, any fetch cache and any transcript cache SHALL answer within one vault. Two tenants that save the same address SHALL cause two fetches and keep two copies. No stored copy, fetch result or transcript of one vault SHALL serve another vault.

#### Scenario: Two tenants save one page
- **WHEN** two tenants each save the same public page
- **THEN** the service fetches the page once for each tenant, and each vault keeps its own copy

#### Scenario: Identical bytes in two vaults
- **WHEN** a file in one vault has the same SHA-256 as a file uploaded to another vault
- **THEN** the duplicate check in the second vault does not find the first vault's file

### Requirement: A takedown acts on one specific notice

The Cloud operator SHALL act on a notice through a `cellctl` takedown command that takes the notice id and a reference that resolves to exactly one item in one vault. The command SHALL disable every read of that item and keep the item unreadable for an appeal. It SHALL record the notice id, time, item and action on the item, and tell the tenant through the cell's existing notice channel.

#### Scenario: A notice names one Source
- **WHEN** the operator runs the takedown command with a notice id and a Source ref
- **THEN** no surface serves that Source, the record names the notice, and the tenant is told

### Requirement: A takedown never searches

The takedown command SHALL NOT search content, list other items or match a hash across vaults. A notice that names no resolvable item SHALL be answered as not actionable, without a search.

#### Scenario: A notice without a resolvable item
- **WHEN** a notice describes material without a reference that resolves to one item
- **THEN** the command answers that the notice is not actionable and searches nothing

### Requirement: A takedown on a vault the operator cannot read uses a visible reference

Where the operator cannot read a vault's content, the takedown command SHALL act only on a reference that the operator can see, such as a shared link or an artefact identifier, or with the tenant's cooperation. It SHALL NOT decrypt or inspect the vault to match a notice.

#### Scenario: A notice that cites a shared link
- **WHEN** a notice cites a shared link to one item in a vault whose content the operator cannot read
- **THEN** the command disables that item through the link's reference without reading the vault's content

### Requirement: Opt-out results are stored as fields

A fetch SHALL store its opt-out results in the Source's `acquisition` block as closed values: `robots` as `allowed`, `disallowed`, `unreachable` or `not-checked`; `tdmrep` as `reserved`, `not-reserved`, `unreachable` or `not-checked`, with any policy address; and `tdm_reservation_header` and `tdm_reservation_meta` each as `present`, `absent` or `not-checked`.

#### Scenario: A personal fetch meets a TDMRep reservation
- **WHEN** a personal server fetches a page whose site reserves text and data mining in `tdmrep.json`
- **THEN** the Source's `acquisition.opt_out.tdmrep` reads `reserved` with the policy address

#### Scenario: A page's meta tag reserves mining
- **WHEN** a fetched page carries a `tdm-reservation` meta tag that reserves text and data mining
- **THEN** the Source's `acquisition.opt_out.tdm_reservation_meta` reads `present`

### Requirement: A reservation is not written into the caller's reason

A fetch SHALL NOT append a reservation to `why_captured`. Existing Sources SHALL keep their text.

#### Scenario: The caller's reason stays its own
- **WHEN** a personal server fetches a page whose site reserves text and data mining
- **THEN** `why_captured` holds only the caller's own reason

### Requirement: A reservation in a site's terms is honoured through a host row

A reservation made in a site's terms SHALL be honoured through a host row in `link-providers` that is link-only in the columns where the service fetches, with a `reason`, as the `terms-forbid-storing` row is. A Source whose fetch such a row limited SHALL record the row key and reason in `acquisition.limited_by`.

#### Scenario: A hosted save of a reserved site
- **WHEN** a Cloud cell saves an address whose host row is link-only in the `hosted` column because of the site's terms
- **THEN** the Source keeps only the link, and `limited_by` names the row and its reason

### Requirement: Provenance and requests stay inside the vault on Cloud

On Cloud, the enrichment record, the provenance, the labels and the acquisition requests SHALL live inside the vault, which the cell's keys encrypt. No control-plane store, such as the control database, SHALL hold their content, titles, source addresses or acquisition queries.

#### Scenario: A canary title
- **WHEN** a Cloud tenant saves a link whose title holds a unique canary string
- **THEN** the canary, the address and the request appear in no control-plane store or schema

### Requirement: Job payloads outside the cell carry only ciphertext

A job record or queue payload for this work that is stored outside the cell SHALL carry only ciphertext under the cell's keys. The broker's fetch SHALL stay a live request that carries only the address it fetches, under a grant that carries that address's SHA-256.

#### Scenario: A queued fetch on Cloud
- **WHEN** a Cloud cell queues a fetch and its enrichments
- **THEN** every job record stored outside the cell is ciphertext, and no plaintext address, title or query is stored there

### Requirement: The privacy text names what the broker sees

The broker that runs a Cloud fetch sees the fetched address and the bytes it returns. Before this change ships on Cloud, the Cloud privacy text SHALL state that the operator can see the address and the content of each link that a cell fetches.

#### Scenario: A tenant reads the privacy text
- **WHEN** a Cloud tenant reads the privacy text after this change ships
- **THEN** it says that the operator can see the address and content of each link that the cell fetches

### Requirement: A vault the operator cannot read fetches through a tunnel

Before a vault that the operator cannot read offers link fetches, its cell SHALL fetch through a tunnel that shows the operator only the destination host. No operator system SHALL see the full address or the fetched bytes. That vault's privacy text SHALL state that the operator sees only the host of each fetch.

#### Scenario: A fetch from a vault the operator cannot read
- **WHEN** such a vault's cell fetches a link
- **THEN** the operator's systems record the destination host, and no full address or fetched byte
