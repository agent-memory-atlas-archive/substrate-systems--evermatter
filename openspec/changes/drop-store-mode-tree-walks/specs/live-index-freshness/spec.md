## ADDED Requirements

### Requirement: The store sweep traverses the vault once and reports its cost

A store-mode sweep SHALL traverse the vault once per run and list each folder at most once. That traversal SHALL yield the owned files that the owned walk yields, and the unowned files whose rows the sweep checks, each equal to what today's separate walks yield. It SHALL NOT stat the projected file of a stored page outside the owned pass. The sweep report SHALL give the wall time and process CPU of the traversal beside the hashing and the import.

#### Scenario: One traversal yields the sets of today's walks

- **WHEN** a sweep runs on a vault with dot-named folders, conflict copies, symlinks, hard links, reserved families and collection layers
- **THEN** the sweep lists each folder of the vault at most once
- **AND** its owned and row-check sets equal the sets of today's walks

#### Scenario: The report attributes the traversal

- **WHEN** a sweep completes
- **THEN** its report gives the wall time and process CPU of the traversal, the hashing and the import

### Requirement: The sweep reports the Markdown that store-mode reads leave out

A store-mode sweep SHALL count the Markdown files below a dot-named entry inside an owned folder below the managed root that no stored page names as its part folder. The sweep report and store status SHALL show that count.

#### Scenario: A person's dot-named notes stay visible

- **WHEN** an owned folder below the managed root holds a dot-named folder with Markdown files that no stored page names
- **THEN** the next sweep report and store status give the number of those files
