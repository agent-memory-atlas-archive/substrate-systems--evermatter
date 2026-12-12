## ADDED Requirements

### Requirement: A store-mode corpus read with a live watcher does not list owned folders

In store mode, while this process's file watcher is live, a corpus read SHALL NOT list a folder that the store owns by the ownership rule, except the walk's anchor and the managed root. It SHALL list the unowned subtrees that it reaches from them, the collection layers included.

#### Scenario: A store-mode find lists only the unowned part of the vault

- **WHEN** a caller runs find, with a live watcher, on store-mode vaults of two sizes that hold the same unowned files
- **THEN** both requests make the same number of folder listings, listed entries and stats
- **AND** neither lists an owned folder other than the anchor and the managed root

#### Scenario: An outside change in a layer shows at once

- **WHEN** a person creates or deletes an unowned Markdown file in a collection layer
- **THEN** the next corpus read lists the new file and drops the deleted one

### Requirement: Without a live watcher a corpus read walks as today

The file watcher SHALL count as live only when it has an importer, its seed sweep completed and succeeded, and its dispatch thread, reconcile thread and observer are alive. Without a live watcher, or with the rollback setting on, a store-mode corpus read SHALL walk as it does today. A file-mode corpus read SHALL walk as it does today.

#### Scenario: Without a live watcher the read walks as today

- **WHEN** a CLI process, or a service whose watcher is disabled or has not completed its seed sweep, runs find on a store-mode vault
- **THEN** the request walks the tree as it does today

#### Scenario: File mode keeps its walk

- **WHEN** a caller runs find on a file-mode vault
- **THEN** the request walks the tree as it does today
- **AND** its results equal the results before this change

### Requirement: Rows serve the unowned files below owned folders

While the watcher is live, a store-mode corpus read SHALL list every unowned Markdown file below an owned folder that the caller's walk would yield. It SHALL take their paths from the importer's lexical and identity rows and queued refresh intents in its store snapshot, without listing an owned folder. It SHALL read each listed file from the disk.

#### Scenario: Part folders and hand-made dot entries are listed

- **WHEN** an owned folder holds a part folder with a surplus part, an orphan part folder, a dot-named Markdown file and a hand-made dot-named folder
- **THEN** a store-mode corpus read with a live watcher lists each of their Markdown files that today's walk lists

#### Scenario: Edits and deletions show at once

- **WHEN** a person edits or deletes a dot-named Markdown file below an owned folder
- **THEN** the next corpus read returns the new contents, or drops the file

#### Scenario: A new file shows after the importer commits

- **WHEN** a person creates a dot-named Markdown file below an owned folder
- **THEN** a corpus read does not list it until the importer commits its refresh
- **AND** the read lists it from that commit on

#### Scenario: The sweep backs up a missed event

- **WHEN** the watcher misses the event of a new dot-named Markdown file below an owned folder
- **THEN** a corpus read lists the file after the next sweep

#### Scenario: A part folder's new path lags its page's move

- **WHEN** a Source page moves and the writer renames its part folder after the commit
- **THEN** a corpus read stops listing the old part paths at once
- **AND** it lists the new part paths once the importer refreshes them

### Requirement: A store-mode corpus read applies the caller's entry rule

A store-mode corpus read SHALL apply the caller's walk entry rule to every entry it lists, and to every row-served path by an `lstat` of the file and of each folder between the managed root and the file. The managed root, below the anchor, SHALL itself pass the caller's entry rule as a directory.

#### Scenario: A refused folder refuses what lies below it

- **WHEN** a row-served file lies below a symlinked or junction folder, or on Windows below a reparse point
- **THEN** the corpus read does not list it, as the caller's walk would not

#### Scenario: A refused file is not listed though its rows lag

- **WHEN** a row-served file becomes a symlink or gains a second hard link before the importer refreshes it
- **THEN** the corpus read does not list it

### Requirement: The corpus census mirrors the store-mode read

The census walks that prove a cached corpus current SHALL take the store-mode read's rule: with a live watcher they SHALL NOT list an owned folder other than the anchor and the managed root, and SHALL take the unowned files below owned folders from the same rows. Each census SHALL keep its own entry rule.

#### Scenario: A new row-served file fails the cached corpus's proof

- **WHEN** the importer commits rows for a new dot-named Markdown file below an owned folder
- **THEN** the census no longer matches the cached corpus, and the next build reads the file

### Requirement: Every corpus walk applies the shared entry rule

Every corpus walk SHALL refuse a symlinked or junction folder, a symlinked file, a file with another hard link, a conflict copy and a reserved path, at every level. On Python 3.11, which cannot detect a junction, the managed-root walks SHALL treat a junction as they do today.

#### Scenario: The working-set walk does not follow a symlinked folder

- **WHEN** the managed root holds a symlinked folder, a hard-linked Markdown file and a conflict copy
- **THEN** the activation index and the context catalogue list none of them, in file mode and in store mode

### Requirement: Each corpus walk keeps its own name rule

Each corpus walk SHALL keep its own name rule: the managed-root walk keeps its excluded folders, and the working-set walk skips dot-named entries and the convention's skip folders. A stored page SHALL be listed by each walk's path rule as its file would be.

#### Scenario: Excluded folders stay excluded

- **WHEN** the managed root holds an excluded folder with Markdown files
- **THEN** no corpus walk lists them, in file mode and in store mode
