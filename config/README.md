# Local configuration

HOP stores its authoritative `state.yaml` here on the first successful save. The directory sits beside `src/` and is independent of the launch working directory.

`state.yaml` contains all user/project records and project-owned layouts in one versioned snapshot. Previous snapshots are retained under `history/`; `.write.lock` coordinates writers. YAML is the persistence format; no database is used.

These runtime files are ignored by source control. Back up this directory. See [the Administrator guide](../admin_readme.md) for schema, save/conflict behavior, and recovery instructions.
