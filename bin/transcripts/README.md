# Claude Code Bash transcripts

Build locally with [Blood v0.0.22](https://github.com/anomalyco/blood/releases/tag/v0.0.22) and Clang 16+. The normal install and Linux CI need neither. From this directory run

```sh
blood check && blood lint && blood test && blood build --release -o transcripts
end=$(($(date +%s) * 1000))
find "$HOME/.claude/projects" -type f -name '*.jsonl' -print |
  ./transcripts "$((end - 2592000000))" "$end"
```

Supply one UTF-8 path per line on stdin (16 MiB total, no embedded newlines). Use trusted directories. The reader opens regular files read-only, refuses final symlinks and never opens a database in this example. It reuses a 256 KiB buffer. Extra memory depends on the longest line, unmatched IDs in one file and the path list.

Both events must fall in the half-open Unix millisecond window. Within each file the first result consumes the latest Bash request with that ID. Negative durations, incomplete pairs and malformed JSON lines are ignored. Use Claude's RFC 3339 timestamps with millisecond precision.

Output is one numeric summary. The first three fields are completed calls, errors and error rate in whole basis points rounded down. Up to ten `elapsed_ms@start_ms` pairs follow in descending order, latest first on ties. Exit 1 indicates I/O failure and exit 2 indicates invalid arguments or encoding. Diagnostics omit paths and record contents.
