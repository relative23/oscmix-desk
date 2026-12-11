#!/usr/bin/env bash
# Shared file selection for per-user installation and package staging.
# The caller supplies install_file MODE SOURCE TARGET (backup-aware for
# the source installer, plain install -D for an empty package stage).

payload_runtime() {
    local project="$1" destination="$2" module
    mkdir -p "$destination"
    for module in "$project/src/oscmix_desk/"*.py; do
        install_file 644 "$module" "$destination/$(basename "$module")"
    done
}

payload_entry_points() {
    local project="$1" bin_dir="$2"
    install_file 755 "$project/bin/oscmix-session" "$bin_dir/oscmix-session"
}

# The backend and its bridge. The upstream GTK mixer of the same source is
# no part of what is installed, even where a build made it.
payload_backend() {
    local backend="$1" bin_dir="$2" data_dir="$3"
    install_file 755 "$backend/oscmix" "$bin_dir/oscmix"
    install_file 755 "$backend/alsaseqio" "$bin_dir/alsaseqio"
    install_file 644 "$backend/.oscmix-desk-source.json" \
        "$data_dir/oscmix-desk/backend-source.json"
}
