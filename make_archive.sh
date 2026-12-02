#!/bin/sh
# Builds the Gradescope source archive: all source, data, cases and results at the current commit,
# plus the git history export. Run from the repo root after committing.
set -e
git log --stat > git_log_stat.txt
git rev-parse HEAD > COMMIT.txt
rm -f source_archive.zip
zip -rq source_archive.zip . -x ".git/*" ".venv/*" "hands.db" "__pycache__/*" "*/__pycache__/*" ".env" "source_archive.zip"
echo "wrote source_archive.zip (commit $(cat COMMIT.txt)) and git_log_stat.txt"
