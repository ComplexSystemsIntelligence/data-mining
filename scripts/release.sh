#!/usr/bin/env bash
# Prepare a release: copy the PDF and EPUB built by the GitHub workflow and published on the gh-pages
# branch into the release/ folder, so that Zenodo also archives the readable book together with the
# source package of the GitHub release. Before running it, update the version number and the date
# (CITATION.cff, .zenodo.json and the \peverzio line of _extensions/pannon/pannon-header.tex), and the
# build of the version pushed to the main branch must have completed successfully.
set -euo pipefail
cd "$(dirname "$0")/.."
git fetch -q --depth=1 origin gh-pages
mkdir -p release
git show FETCH_HEAD:data-mining.pdf > release/data-mining.pdf
git show FETCH_HEAD:data-mining.epub > release/data-mining.epub
ls -la release
