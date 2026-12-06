ARG BASE_IMAGE
FROM ${BASE_IMAGE}
COPY runtime.tar.gz /tmp/runtime.tar.gz
RUN --network=none mkdir /opt/llama && python -c "import tarfile; t=tarfile.open('/tmp/runtime.tar.gz'); t.extractall('/opt/llama',filter='data'); t.close()" && rm /tmp/runtime.tar.gz
COPY model.gguf /opt/model.gguf
COPY runtime.LICENSE model.LICENSE /opt/licenses/
COPY docrefactor/ /usr/local/lib/python3.12/site-packages/docrefactor/
RUN --network=none python -I -B -c 'import docrefactor.text_worker; import docrefactor.corpus_benchmark; print("isolated_worker_import_verified")'
COPY experiment.py /app/experiment.py
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp
WORKDIR /app
USER 65534:65534
ENTRYPOINT ["python", "-B", "/app/experiment.py"]
