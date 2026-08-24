#!/bin/bash
#
# Stages SKILL.md into post-call-summary-skill/, zips that folder (with the
# skill folder itself as the zip's top-level entry, as Claude's Skills
# upload expects), and drops the zip inside post-call-summary-skill/. The
# staged SKILL.md copy is removed afterward, so SKILL.md's real home stays
# the project root and post-call-summary-skill/ only carries the zip
# between builds. Safe to re-run.

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
SKILL_SOURCE="$SCRIPT_DIR/SKILL.md"
SKILL_DIR="$SCRIPT_DIR/post-call-summary-skill"
SKILL_DIR_NAME="$(basename "$SKILL_DIR")"
OUTPUT_ZIP="$SKILL_DIR/post-call-summary-skill.zip"
TMP_ZIP="$SCRIPT_DIR/.post-call-summary-skill.zip.tmp"

if [ ! -f "$SKILL_SOURCE" ]; then
    echo "SKILL.md not found at $SKILL_SOURCE" >&2
    exit 1
fi

if [ ! -d "$SKILL_DIR" ]; then
    echo "Skill folder not found: $SKILL_DIR" >&2
    exit 1
fi

# Idempotent: clear out any previous zip and staged SKILL.md copy first, so
# neither gets swept into the new zip.
rm -f "$OUTPUT_ZIP" "$TMP_ZIP"
rm -f "$SKILL_DIR/SKILL.md"

cp "$SKILL_SOURCE" "$SKILL_DIR/SKILL.md"

cd "$SCRIPT_DIR"
zip -r "$TMP_ZIP" "$SKILL_DIR_NAME" \
    -x "*.DS_Store" \
    -x "__MACOSX/*" \
    -x "*.zip"

mv "$TMP_ZIP" "$OUTPUT_ZIP"
rm -f "$SKILL_DIR/SKILL.md"

echo "Built $OUTPUT_ZIP"
