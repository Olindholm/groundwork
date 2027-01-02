# 1. CI automates, it doesn't obfuscate

**Status:** Proposed, 2027-01-02

## Decision

**Everything that CI does can also be done locally, with the same commands.** CI only decides when
to run them.

- **The work is done by scripts and ordinary tools.** A workflow calls them, and passes in what they
  need to know.
- **Scripts don't know which CI runs them.** They don't read its variables or call its API, unless
  that is their whole purpose, such as opening a pull request.
- **Steps that need CI are documented**, with how to do them without it.

## Why

- **CI being down must not stop the work**, such as releasing an urgent fix.
- **Problems can be found locally**, instead of by pushing and waiting.
- **Another CI can be used** by calling the same scripts from there.
- **You can see what happens** by reading a script, without knowing the CI.

## Consequences

- Some things are more work than using a ready-made action.
- Not everything can be local. Publishing needs credentials, and testing on Windows needs Windows.
- Checks that run locally can be skipped. CI is still what enforces them.
