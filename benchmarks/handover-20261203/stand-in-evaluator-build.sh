#!/usr/bin/env bash
# How the local stand-in evaluator image was assembled (Docker Hub was unreachable from the
# verification workspace). It mirrors the pinned evaluator: Python 3.12, DuckDB 2.0.1, user 65534.
set -e
mkdir -p rootfs/usr/bin rootfs/usr/lib/python3/dist-packages rootfs/tmp rootfs/etc
cp -a /usr/bin/python3.12 rootfs/usr/bin/ && ln -s python3.12 rootfs/usr/bin/python && ln -s python3.12 rootfs/usr/bin/python3
cp -a /usr/lib/python3.12 rootfs/usr/lib/
python3.12 -m pip install --no-compile --target rootfs/usr/lib/python3/dist-packages duckdb==2.0.1
# Copy every shared library that Python, its extension modules and DuckDB load.
for elf in rootfs/usr/bin/python3.12 $(find rootfs/usr/lib -name '*.so*' -type f); do
  ldd "$elf" | awk '/=> \//{print $3} /^\s*\/lib/{print $1}'
done | sort -u | while read -r lib; do cp -L --parents "$lib" rootfs/; done
cp -L --parents /lib64/ld-linux-x86-64.so.2 rootfs/
printf 'nobody:x:65534:65534:nobody:/nonexistent:/usr/sbin/nologin\n' > rootfs/etc/passwd
chmod 1777 rootfs/tmp
docker build -t migrationproof-eval:local-stand-in -f stand-in-evaluator.Dockerfile .
