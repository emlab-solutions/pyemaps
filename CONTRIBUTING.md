# Contributing to pyEMAPS

Thank you for your interest in pyEMAPS. There are many ways to help:

- **Report a bug:** open an issue with the
  [bug report form](https://github.com/emlab-solutions/pyemaps/issues/new?template=bug_report.yml).
- **Suggest an idea or ask a question:** start a discussion in
  [Ideas](https://github.com/emlab-solutions/pyemaps/discussions/new?category=ideas) or
  [Q&A](https://github.com/emlab-solutions/pyemaps/discussions/new?category=q-a).
- **Share your work:** tell others how you use pyEMAPS in
  [Show and tell](https://github.com/emlab-solutions/pyemaps/discussions/new?category=show-and-tell).
- **Contribute code, documentation, samples or notebooks:** see below.

## Contributing changes

pyEMAPS is the Python package in this repository: its modules, documentation, sample scripts and
notebooks. Its simulation backend, emaps, is installed from PyPI and isn't open to contributions.

1. For a larger change, start a discussion or an issue first, so we can agree on the approach.
2. Fork the repository and make your change on a branch from `main`.
3. Build, install and test it as [DEVELOPMENT.md](DEVELOPMENT.md) explains: the sanity tests
   run on every pull request, on Python 3.12 to 3.15, and must pass.
4. If you change the documentation, build it and check that it has no warnings.
5. pyEMAPS is licensed under the GPL v3 or later, with an exception for emaps
   ([license-exception.txt](license-exception.txt)). Start each new `.py` file with the license
   header the other files have, and add only GPL-compatible code and dependencies. The License
   check workflow checks both on every pull request.
6. Open a pull request that explains what you changed and why, and where any code from outside
   EMLab came from. It needs an approving review to merge, and a change to the license files or
   the license check needs the maintainer's.

## Using AI coding tools

You can use AI coding tools, such as Claude Code, Codex or GitHub Copilot, to prepare a change.
You're responsible for what you submit, however it was written, so:

- **Say so.** In the pull request, name the tools and say what you used them for.
- **Read the whole change yourself.** Be ready to explain any line of it, and to answer review
  questions yourself.
- **Run the tests yourself.** Say which ones you ran, and with which Python version.
- **Show that it's right.** For a bug fix, add a test that fails without the fix. Check a change to
  a calculation against something independent, such as a formula, published values or another
  program. An AI tool's word isn't enough.
- **Keep each pull request small.** Fix one bug, or a few related ones. If you've found many, list
  them in one issue first, and we'll agree on what to send.
- **Ask before you change stored results.** The files in `test/baseline` are how we notice that a
  result has changed. Explain in an issue why they should change before you replace any.
- **Know where the code came from.** AI tools can repeat code from other projects. Name the source
  and license of anything you recognize, and leave out what you aren't sure you may contribute.

We may close a pull request that doesn't follow these rules, and you're welcome to open it again
once it does.

## Agreements

By contributing, you agree to our [Contributor License Agreement](CLA.md). We follow the
[Contributor Covenant](https://www.contributor-covenant.org/version/2/0/code_of_conduct/) as our
code of conduct; report unacceptable behavior to support@emlabsoftware.com.

More ways to reach us: https://emlab-solutions.github.io/pyemaps/contact.html
