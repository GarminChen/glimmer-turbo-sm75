#!/usr/bin/env bash
# Never change the source files referenced by BLOBS or replace an existing model.
set -euo pipefail
cd "$(dirname "$0")"
. ./versions.env
dir=${MODELS:-models}
mkdir -p "$dir"
verify() {
    local sum
    sum=$(sha256sum < "$1")
    [[ ${sum%% *} == "$2" ]]
}
get_model() {
    local name=$1 sha=$2 f="$dir/$1" part="$dir/$1.part"
    if [[ ! -e $f && ! -L $f && -n ${BLOBS:-} && -r $BLOBS/sha256-$sha ]]; then
        verify "$BLOBS/sha256-$sha" "$sha" || { echo "Hash mismatch in BLOBS for $name" >&2; exit 1; }
        ln -s "$(realpath "$BLOBS/sha256-$sha")" "$f"
        echo "Verified and linked $name"
        return
    fi
    if [[ -e $f || -L $f ]]; then
        [[ -f $f ]] && verify "$f" "$sha" || { echo "Check $f. Missing target or wrong SHA-256." >&2; exit 1; }
        echo "Verified $name"
        return
    fi
    [[ ${OFFLINE:-0} != 1 ]] || { echo "Missing $f in offline mode" >&2; exit 1; }
    [[ ! -L $part ]] || { echo "Refusing symlink $part" >&2; exit 1; }
    echo "Downloading $name from Meta on Hugging Face"
    curl --proto '=https' --proto-redir '=https' -fL --retry 3 --connect-timeout 10 \
        --speed-time 60 --speed-limit 1024 --max-time 3600 -C - "$HF_BASE/$name" -o "$part"
    verify "$part" "$sha" || { echo "Wrong SHA-256. Move $part aside before retrying." >&2; exit 1; }
    mv -n "$part" "$f"
    echo "Verified $name"
}
get_model "$TARGET" "$TARGET_SHA"
get_model "$DRAFT" "$DRAFT_SHA"
if [[ ${VISION:-0} == 1 ]]; then get_model "$VISION_FILE" "$VISION_SHA"; fi
