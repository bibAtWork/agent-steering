# Sample project

A minimal Java project used by this repository's CI (`tests/sample/run.sh`): it is copied into an
empty repository, its `build.gradle` is created from `gradle/build-snippet.txt`, the templates are
installed with `install.sh`, and `scripts/verify.sh` must pass. `install.sh` never copies this folder.
