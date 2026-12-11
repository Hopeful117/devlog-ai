#!/usr/bin/env bash
set -euo pipefail

operation=$1
api="repos/$GITHUB_REPOSITORY"
[[ "$GITHUB_RUN_ATTEMPT" == 1 ]] || { echo "Use a fresh dispatch."; exit 1; }

matching_releases() {
    gh api --paginate "$api/releases?per_page=100" \
        --jq "if type != \"array\" then error(\"Invalid release-list response.\") else
              .[] | if ((.id | type) != \"number\" or (.tag_name | type) != \"string\" or
                         (.draft | type) != \"boolean\") then error(\"Invalid release entry.\") else
                  select(.tag_name == \"$RELEASE_VERSION\") | .id
              end end"
}

check_tag_absent() {
    local response
    if response=$(gh api "$api/git/ref/tags/$RELEASE_VERSION" 2>&1); then
        echo "The release tag already exists."
        return 1
    fi
    if ! grep -Eq '\(HTTP 404\)$' <<< "$response"; then
        echo "Cannot verify release tag availability."
        return 1
    fi
}

check_available() {
    local matches
    matches=$(matching_releases)
    if [[ -n "$matches" ]]; then
        echo "A release or draft already reserves this version."
        return 1
    fi
    check_tag_absent
}

check_visibility() {
    local visibility
    visibility=$(gh api "$api" --jq .visibility)
    [[ "$visibility" == "$REPOSITORY_VISIBILITY" ]] || { echo "Repository visibility changed."; return 1; }
}

read_draft() {
    local matches draft
    matches=$(matching_releases) || return 1
    [[ "$matches" == "$draft_id" ]] || { echo "Draft is no longer the sole version reservation." >&2; return 1; }
    draft=$(gh api "$api/releases/$draft_id") || return 1
    jq -ce --arg version "$RELEASE_VERSION" --arg revision "$SOURCE_SHA" \
        'select(.draft and .prerelease and .tag_name == $version and .target_commitish == $revision)' <<< "$draft"
}

confirm_new_reservation() {
    local attempt matches draft response
    for attempt in 1 2 3; do
        if ! matches=$(matching_releases); then
            echo "Cannot read version reservations; refusing to stage the release." >&2
            return 1
        fi

        if [[ -n "$matches" ]]; then
            if [[ "$matches" != "$draft_id" ]]; then
                echo "A conflicting version reservation was observed; refusing to stage the release." >&2
                return 1
            fi

            if draft=$(gh api "$api/releases/$draft_id" 2>&1); then
                if ! jq -e --arg version "$RELEASE_VERSION" --arg revision "$SOURCE_SHA" \
                    --argjson id "$draft_id" \
                    'select(.id == $id and .draft and .prerelease and .tag_name == $version and
                            .target_commitish == $revision and .assets == [])' <<< "$draft" >/dev/null; then
                    echo "Created reservation identity or state does not match; refusing to stage the release." >&2
                    return 1
                fi
                check_tag_absent || return 1
                return 0
            else
                response=$draft
                if ! grep -Eq '\(HTTP 404\)$' <<< "$response"; then
                    printf '%s\n' "$response" >&2
                    echo "Cannot read the created version reservation; refusing to stage the release." >&2
                    return 1
                fi
            fi
        fi

        if (( attempt < 3 )); then
            sleep "$attempt"
        fi
    done
    echo "Version reservation remained temporarily unobservable after 3 reads; refusing to stage the release." >&2
    return 1
}

upload_asset() {
    local path=$1
    gh api "https://uploads.github.com/$api/releases/$draft_id/assets?name=${path##*/}" \
        --method POST -H 'Content-Type: application/octet-stream' --input "$path" --silent
}

fetch_assets() {
    local draft=$1 destination=$2
    shift 2
    local asset asset_id expected
    expected=$(printf '%s\n' "$@" | jq -Rsc 'split("\n")[:-1] | sort')
    jq -e --argjson expected "$expected" '([.assets[].name] | sort) == $expected' <<< "$draft" >/dev/null
    for asset in "$@"; do
        asset_id=$(jq -er --arg name "$asset" '.assets[] | select(.name == $name and .state == "uploaded") | .id' <<< "$draft")
        gh api "$api/releases/assets/$asset_id" -H 'Accept: application/octet-stream' > "$destination/$asset"
    done
}

asset_snapshot() {
    jq -c '[.assets[] | {name, id, digest, size, state}] | sort_by(.name)' <<< "$1"
}

public_get() {
    curl --disable --fail --silent --show-error --location \
        --proto '=https' --proto-redir '=https' --max-time 120 "$1"
}

case "$operation" in
    check)
        check_available
        ;;
    prepare|reserve)
        directory=$2
        check_available
        check_visibility
        draft_id=$(gh api "$api/releases" --method POST \
            -f tag_name="$RELEASE_VERSION" -f target_commitish="$SOURCE_SHA" -f name="DevLog $RELEASE_VERSION" \
            -f body="Release candidate in preparation. This draft makes no availability or validation claim." \
            -F draft=true -F prerelease=true -f make_latest=false --jq .id)
        [[ "$draft_id" =~ ^[0-9]+$ ]]
        confirm_new_reservation
        printf 'draft_id=%s\n' "$draft_id"
        if [[ "$operation" == prepare ]]; then
            bash "$0" upload "$directory" "$draft_id"
        fi
        ;;
    upload)
        directory=$2
        draft_id=$3
        [[ "$draft_id" =~ ^[0-9]+$ ]]
        draft=$(read_draft)
        jq -e '.assets == []' <<< "$draft" >/dev/null
        upload_asset "$directory/devlog-mcp.jar"
        upload_asset "$directory/devlog-mcp.jar.sha256"
        upload_asset "$directory/$(jq -er '.standalone.asset' "$directory/inventory.json")"
        upload_asset "$directory/$(jq -er '.deploymentManager.asset' "$directory/inventory.json")"
        upload_asset "$directory/$(jq -er '.compatibilityReport.asset' "$directory/inventory.json")"
        ;;
    fetch)
        directory=$2
        draft_id=$3
        [[ "$draft_id" =~ ^[0-9]+$ ]]
        draft=$(read_draft)
        mkdir -p "$directory"
        bundle="devlog-install-${RELEASE_VERSION}-linux-amd64.tar.gz"
        manager="devlog-deploy-${RELEASE_VERSION}.tar.gz"
        compatibility="devlog-compatibility-${RELEASE_VERSION}.json"
        fetch_assets "$draft" "$directory" devlog-mcp.jar devlog-mcp.jar.sha256 "$bundle" \
            "$manager" "$compatibility"
        ;;
    discard)
        # Failure cleanup for this run only: remove one unpublished placeholder that
        # has no assets and matches this version and source revision. Anything else
        # (published, with assets, several matches, another revision) is refused.
        matches=$(matching_releases)
        [[ -n "$matches" ]] || exit 0
        [[ "$(printf '%s\n' "$matches" | wc -l)" == 1 ]] || {
            echo "Several releases match this version; refusing to discard."; exit 1; }
        draft=$(gh api "$api/releases/$matches")
        jq -e --arg version "$RELEASE_VERSION" --arg revision "$SOURCE_SHA" \
            '.draft == true and .prerelease == true and (.assets | length) == 0 and
             .tag_name == $version and .target_commitish == $revision' <<< "$draft" >/dev/null \
            || { echo "The reservation is not this run's empty placeholder; refusing to discard."; exit 1; }
        gh api --method DELETE "$api/releases/$matches" >/dev/null
        echo "Discarded this run's unpublished placeholder."
        ;;
    discard-empty)
        # Workflow cleanup after a run that stopped before publication. An empty
        # placeholder for this exact run is removed. A draft that holds assets is
        # preserved for a continuation, never deleted automatically.
        matches=$(matching_releases)
        [[ -n "$matches" ]] || exit 0
        [[ "$(printf '%s\n' "$matches" | wc -l)" == 1 ]] || {
            echo "Several releases match this version; refusing to touch them."; exit 1; }
        draft=$(gh api "$api/releases/$matches")
        if [[ "$(jq -r '.assets | length' <<< "$draft")" != 0 ]]; then
            echo "Draft release $matches holds assets and is preserved for continuation."
            exit 0
        fi
        jq -e --arg version "$RELEASE_VERSION" --arg revision "$SOURCE_SHA" \
            '.draft == true and .prerelease == true and
             .tag_name == $version and .target_commitish == $revision' <<< "$draft" >/dev/null \
            || { echo "The empty reservation is not this run's placeholder; refusing to discard."; exit 1; }
        gh api --method DELETE "$api/releases/$matches" >/dev/null
        echo "Discarded this run's empty unpublished placeholder."
        ;;
    publish)
        directory=$2
        draft_id=$3
        [[ "$draft_id" =~ ^[0-9]+$ ]]
        check_visibility
        check_tag_absent
        draft=$(read_draft)
        bundle=$(jq -er '.standalone.asset' "$directory/inventory.json")
        manager=$(jq -er '.deploymentManager.asset' "$directory/inventory.json")
        compatibility=$(jq -er '.compatibilityReport.asset' "$directory/inventory.json")
        jq -e --arg bundle "$bundle" \
            --arg manager "$manager" --arg compatibility "$compatibility" \
            '([.assets[].name] | sort) ==
             (["devlog-mcp.jar","devlog-mcp.jar.sha256",$bundle,$manager,$compatibility] | sort)' <<< "$draft" >/dev/null
        upload_asset "$directory/release-manifest.json"

        draft=$(read_draft)
        expected_assets=$(asset_snapshot "$draft")
        readback=$(mktemp -d)
        trap 'rm -f "$readback/devlog-mcp.jar" "$readback/devlog-mcp.jar.sha256" "$readback/$bundle" "$readback/$manager" "$readback/$compatibility" "$readback/release-manifest.json"; rmdir "$readback"' EXIT
        fetch_assets "$draft" "$readback" devlog-mcp.jar devlog-mcp.jar.sha256 "$bundle" \
            "$manager" "$compatibility" release-manifest.json
        for asset in devlog-mcp.jar devlog-mcp.jar.sha256 "$bundle" "$manager" "$compatibility" release-manifest.json; do
            cmp -s "$directory/$asset" "$readback/$asset" || { echo "Draft asset bytes differ: $asset"; exit 1; }
        done

        check_visibility
        check_tag_absent
        # Create-only Git ref: an intervening tag creation is an error, even at the same SHA.
        gh api "$api/git/refs" --method POST -f ref="refs/tags/$RELEASE_VERSION" -f sha="$SOURCE_SHA" --silent
        [[ "$(gh api "$api/git/ref/tags/$RELEASE_VERSION" --jq .object.sha)" == "$SOURCE_SHA" ]]
        draft=$(read_draft)
        [[ "$(asset_snapshot "$draft")" == "$expected_assets" ]] || { echo "Draft assets changed during finalization."; exit 1; }
        gh api "$api/releases/$draft_id" --method PATCH -F draft=false -F prerelease=true -f make_latest=false \
            -f body="Verified Linux/amd64 release candidate. See release-manifest.json for exact artifacts and scope." \
            --silent
        published=$(gh api "$api/releases/$draft_id")
        [[ "$(asset_snapshot "$published")" == "$expected_assets" ]]
        jq -er --arg version "$RELEASE_VERSION" \
            'select(.draft == false and .prerelease == true and .tag_name == $version) | .html_url' <<< "$published"
        [[ "$(gh api "$api/git/ref/tags/$RELEASE_VERSION" --jq .object.sha)" == "$SOURCE_SHA" ]]
        ;;
    verify-public)
        directory=$2
        draft_id=$3
        [[ "$GITHUB_REPOSITORY" == Hopeful117/devlog-ai && "$draft_id" =~ ^[0-9]+$ ]]
        published=$(public_get "https://api.github.com/$api/releases/tags/$RELEASE_VERSION")
        jq -e --argjson id "$draft_id" --arg version "$RELEASE_VERSION" \
            '.id == $id and .draft == false and .prerelease == true and .tag_name == $version and
             all(.assets[]; .state == "uploaded") and ([.assets[].name] | sort) ==
              (["devlog-mcp.jar","devlog-mcp.jar.sha256","release-manifest.json",
                 ("devlog-install-" + $version + "-linux-amd64.tar.gz"),
                 ("devlog-deploy-" + $version + ".tar.gz"),
                 ("devlog-compatibility-" + $version + ".json")] | sort)' <<< "$published" >/dev/null
        ref=$(public_get "https://api.github.com/$api/git/ref/tags/$RELEASE_VERSION")
        jq -e --arg sha "$SOURCE_SHA" '.object.type == "commit" and .object.sha == $sha' <<< "$ref" >/dev/null
        for asset in devlog-mcp.jar devlog-mcp.jar.sha256 \
            "devlog-install-$RELEASE_VERSION-linux-amd64.tar.gz" \
            "devlog-deploy-$RELEASE_VERSION.tar.gz" \
            "devlog-compatibility-$RELEASE_VERSION.json" release-manifest.json; do
            public_get "https://github.com/$GITHUB_REPOSITORY/releases/download/$RELEASE_VERSION/$asset" \
                | cmp -s "$directory/$asset" - || { echo "Public Release asset readback failed: $asset"; exit 1; }
        done
        echo "Public Release assets and tag match the verified candidate."
        ;;
    *) exit 2 ;;
esac
