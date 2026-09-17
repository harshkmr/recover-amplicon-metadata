# 02 — Apptainer Definition Static Lexer and Heredoc Extractor

**What to build:** A purely static text parser for Apptainer / Singularity `.def` files that parses top-level headers (`Bootstrap:`, `From:`), sections (`%labels`, `%environment`, `%post`, `%files`, `%runscript`, `%help`), and extracts embedded shell heredocs (`cat <<EOF ... EOF`, `cat << 'EOF' > file`) as virtual text artifacts with provenance line numbers.

**Blocked by:** 01 — Project Scaffolding and Core Domain Models

**Status:** ready-for-agent

- [ ] Parser reads `.def` files as plain text without container tool dependencies.
- [ ] Correctly identifies and segments all standard Apptainer sections.
- [ ] Safely extracts shell heredocs with target paths and content preserved.
- [ ] Unit tests verify parser behavior across various formatting styles.
