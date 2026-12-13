FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 REM_DATA_DIR=/data
WORKDIR /app
RUN groupadd --system --gid 10001 rem && useradd --system --uid 10001 --gid rem --home /data rem \
    && install -d -o rem -g rem -m 700 /data
COPY pyproject.toml README.md LICENSE THIRD_PARTY.md ./
COPY agent/ agent/
RUN python -m pip install --no-cache-dir --disable-pip-version-check .
USER 10001:10001
WORKDIR /data
EXPOSE 8000
CMD ["python", "-m", "agent"]
