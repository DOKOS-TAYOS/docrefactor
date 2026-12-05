ARG BASE_IMAGE
FROM ${BASE_IMAGE}
COPY wheels/ /wheels/
COPY requirements.txt /requirements.txt
RUN --network=none python -m pip install --no-index --find-links=/wheels --require-hashes --only-binary=:all: -r /requirements.txt && python -m pip check
COPY docrefactor/ /app/docrefactor/
COPY experiment.py /app/experiment.py
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
USER 65534:65534
ENTRYPOINT ["python", "-B", "/app/experiment.py"]
