FROM python:3.12-slim-bookworm
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    QT_QPA_PLATFORM=xcb QT_X11_NO_MITSHM=1 QT_OPENGL=software \
    LIBGL_ALWAYS_SOFTWARE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
    NOVNC_DIR=/usr/share/novnc
WORKDIR /app
RUN sed -i 's|http://deb.debian.org|https://deb.debian.org|g' /etc/apt/sources.list.d/debian.sources \
    && apt-get -o Acquire::Retries=3 -o APT::Update::Error-Mode=any update \
    && apt-get install -y --no-install-recommends \
       ca-certificates tini xvfb xauth x11-utils x11vnc openbox novnc \
       libegl1 libgl1 libglib2.0-0 libdbus-1-3 libxkbcommon0 libxkbcommon-x11-0 \
       libfontconfig1 libfreetype6 fonts-dejavu-core libxcb-cursor0 \
       libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-render-util0 \
       libxcb-xinerama0 libxcb-xkb1 libxcb-shape0 libxcb-randr0 libxcb-sync1 \
       libxcb-xfixes0 libxcb-render0 libxcb-shm0 libx11-xcb1 libxrender1 \
       libxi6 libsm6 libice6 libxext6 \
    && rm -rf /var/lib/apt/lists/* \
    && install -d -o root -g root -m 1777 /tmp/.X11-unix \
    && useradd --create-home --uid 10001 --shell /usr/sbin/nologin calculator
COPY requirements-render.txt ./
RUN python -m pip install --no-cache-dir -r requirements-render.txt
COPY calculator.py ./
COPY remote/ ./remote/
USER calculator
EXPOSE 10000
HEALTHCHECK --interval=30s --timeout=4s --start-period=240s --retries=3 CMD ["python", "remote/healthcheck.py"]
ENTRYPOINT ["/usr/bin/tini", "--"]
CMD ["python", "remote/start.py"]
