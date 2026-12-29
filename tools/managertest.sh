#!/bin/sh
# The Card Manager's tests in Docker, from the repo root: sh tools/managertest.sh [part of a test's full name]   (none: all of them)
# They run on a copy with a git history of its own, as some read the committed sources. Four need Windows and fail here.
filter=${1:+--filter FullyQualifiedName~$1}
exec docker run --rm -v "$(pwd):/repo:ro" -v aether-nuget:/root/.nuget mcr.microsoft.com/dotnet/sdk:10.0 sh -c '
apt-get update >/dev/null && apt-get install -y libfontconfig1 git python3 >/dev/null
mkdir -p /work /root/.config /root/.local/share
tar -C /repo --exclude=./build --exclude=./.git --exclude=./.claude --exclude=bin --exclude=obj -cf - . | tar -C /work -xf -
cd /work && git init -q && git add -A 2>/dev/null
git -c user.name=test -c user.email=test@localhost commit -qm test
cd manager && dotnet test VibeMenuCardManager.Tests --nologo '"$filter"
