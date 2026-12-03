FROM python:3.12-bookworm
WORKDIR /tmp/reference
COPY media-intelligence/pyproject.toml ./
COPY media-intelligence/src ./src
RUN pip install --no-cache-dir '.[test]'
ENV PYTHONDONTWRITEBYTECODE=1
WORKDIR /study/media-intelligence-evaluation
