## ADDED Requirements

### Requirement: A store-mode corpus read does not list owned folders

In store mode, a corpus read SHALL NOT list a folder that the store owns by the ownership rule, except the walk's anchor, the managed root and an ancestor of a start folder. It SHALL list the unowned subtrees, each collection layer folder and each part folder that a stored page names. It SHALL read the disk on each request. In file mode, a corpus read SHALL walk as it does today.

#### Scenario: A store-mode find lists only the unowned part of the vault

- **WHEN** a caller runs find on store-mode vaults of two sizes that hold the same unowned files and part folders
- **THEN** both requests make the same number of folder listings
- **AND** neither lists an owned folder that is not the anchor, the managed root or a start folder's ancestor

#### Scenario: An outside change shows at once

- **WHEN** a person creates or deletes an unowned Markdown file in a collection layer while no watcher runs
- **THEN** the next corpus read lists the new file and drops the deleted one

#### Scenario: File mode keeps its walk

- **WHEN** a caller runs find on a file-mode vault
- **THEN** the request walks the tree as it does today
- **AND** its results equal the results before this change

### Requirement: A store-mode corpus read applies the caller's entry rule

A store-mode corpus read SHALL apply the caller's walk entry rule to every entry it lists and to each ancestor of a start folder. It SHALL follow each ancestor's spelling on disk, so a case-variant folder is listed as the caller's walk lists it.

#### Scenario: A refused ancestor refuses its start folder

- **WHEN** a part folder or a collection layer lies below a symlinked or junction folder, or on Windows below a reparse point
- **THEN** the corpus read lists nothing below it, as the caller's walk would

#### Scenario: A case-variant folder keeps its disk spelling

- **WHEN** a stored Source page's folder is spelled on disk in another letter case
- **THEN** the corpus read lists its part folder under the disk's spelling, as the caller's walk would

### Requirement: A store-mode corpus read lists what the walk lists, except one class

For each caller, a store-mode corpus read SHALL list what the caller's walk lists today, without the files at paths that the store owns. It SHALL NOT list Markdown below a dot-named entry inside an owned folder below the managed root, unless a stored page names that entry as its part folder. It SHALL find each part folder from the store's record of its page's part count, and list every entry of it that the walk admits.

#### Scenario: Declared part folders are listed

- **WHEN** a stored Source page declares more than one part and its part folder holds a surplus part
- **THEN** the corpus read lists every part in the folder that the walk admits, the surplus part included

#### Scenario: An undeclared dot-named folder is not listed

- **WHEN** an owned folder below the managed root holds a dot-named folder that no stored page names as its part folder
- **THEN** a store-mode corpus read does not list its Markdown
- **AND** a file-mode corpus read lists it

### Requirement: Every corpus walk applies the shared entry rule

Every corpus walk SHALL refuse a symlinked or junction folder, a symlinked file, a file with another hard link, a conflict copy and a reserved path, at every level. The working-set walk SHALL keep its own name rule for dot-named entries and the convention's skip folders. A stored page SHALL be listed by each walk's path rule as its file would be.

#### Scenario: The working-set walk does not follow a symlinked folder

- **WHEN** the managed root holds a symlinked folder, a hard-linked Markdown file and a conflict copy
- **THEN** the activation index and the context catalogue list none of them, in file mode and in store mode
