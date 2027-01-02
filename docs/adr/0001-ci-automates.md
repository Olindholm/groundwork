# 1. CI automates, it doesn't obfuscate

**Status:** Proposed, 2027-01-02

## Decision

**Everything that CI does should also be possible locally, with the same commands.** CI only decides
when to run them, and passes in what they need to know.

- **Tools don't depend on CI.** They get everything as arguments, and never read the variables of a
  specific CI.
- **Scripts that need a service are kept apart**, such as those that open a pull request on GitHub.
  Running tests or deciding a version needs no service, so those scripts must work without one.
- **Exceptions are documented**, with how to do the same without CI where that is possible.

| Layer                  | Example                              | Knows about           |
| ---------------------- | ------------------------------------ | --------------------- |
| **Tools**              | Run the tests, write the changelog   | Only the repository   |
| **Scripts for GitHub** | Open a pull request, change settings | GitHub, but not CI    |
| **Workflows**          | Run the tests on every pull request  | The CI that runs them |

Each layer only uses the ones above it.

## Why

- **CI is infrastructure, and has no version in the repository.** An old commit is run by the CI of
  today. The less a project depends on it, the less breaks when it changes.
- **A stable interface works with any CI.** When the commands and their arguments are well defined,
  it doesn't matter what runs them.
- **CI being down must not stop the work**, such as releasing an urgent fix.
- **Problems can be found locally**, instead of by pushing and waiting.
- **You can see what happens** by reading a script, without knowing the CI.

## Consequences

- Some things are more work than using a ready-made action.
- Not everything can be local. Publishing needs credentials, and testing on Windows needs Windows.
