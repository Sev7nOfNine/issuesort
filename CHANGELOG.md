# Changelog

## v0.1.0

### Features
- detect duplicate issues by embedding similarity, with a tunable threshold
- suggest labels from the repository's own label set using an LLM
- post the triage as an issue comment, and optionally apply the labels
- provider-agnostic: OpenAI, or a local server via `--base-url`
- ship as a composite GitHub Action that triages newly opened issues
- zero runtime dependencies (standard library only)

Initial release.
