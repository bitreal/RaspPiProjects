#!/bin/bash
skill_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
access_file="$skill_dir/../../../CLAUDE.local.md"

read_access() {
    sed -n "s/^- $1: \`\([^\`]*\)\`.*/\1/p" "$access_file"
}

host=$(read_access IP)
user=$(read_access Пользователь)
export PI_PASSWORD=$(read_access Пароль)
export SSH_ASKPASS="$skill_dir/askpass.sh"
export SSH_ASKPASS_REQUIRE=force

if [ -z "$host" ] || [ -z "$user" ] || [ -z "$PI_PASSWORD" ]; then
    echo "Pi access data not found in CLAUDE.local.md" >&2
    exit 1
fi

exec ssh \
    -o ConnectTimeout=15 \
    -o NumberOfPasswordPrompts=1 \
    -o PubkeyAuthentication=no \
    -o StrictHostKeyChecking=yes \
    -o HostKeyAlias=raspberrypi.local \
    "$user@$host" "$@"
