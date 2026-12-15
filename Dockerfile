FROM python:3.12-slim-bookworm

WORKDIR /app
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    QT_QPA_PLATFORM=offscreen

# Use HTTPS for Debian repositories and stop if package indexes cannot download.
RUN sed -i 's|http://deb.debian.org|https://deb.debian.org|g' /etc/apt/sources.list.d/debian.sources \
    && apt-get -o Acquire::Retries=3 -o APT::Update::Error-Mode=any update \
    && apt-get install -y --no-install-recommends \
    libegl1 libgl1 libglib2.0-0 libdbus-1-3 libxkbcommon0 \
    libfontconfig1 libfreetype6 fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY calculator.py .

# Non-interactive GUI initialization and arithmetic smoke test.
CMD ["python", "-c", "from calculator import QApplication, Calculator, calculate; from decimal import Decimal; app = QApplication([]); window = Calculator(); window.show(); app.processEvents(); assert calculate('2+3*4') == Decimal('14'); assert calculate('0.1+0.2') == Decimal('0.3'); window.close(); print('PASS: PySide6 GUI initialization and calculator arithmetic')"]
