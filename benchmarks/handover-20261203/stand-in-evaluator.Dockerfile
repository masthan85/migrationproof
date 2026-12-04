FROM scratch
COPY rootfs/ /
ENV PYTHONDONTWRITEBYTECODE=1 PATH=/usr/bin LD_LIBRARY_PATH=/usr/local/lib:/lib/x86_64-linux-gnu:/usr/lib/x86_64-linux-gnu
USER 65534:65534
