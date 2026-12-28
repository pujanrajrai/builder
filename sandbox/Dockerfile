# Runs owner-written algorithms. No network (compose: network_mode none), read-only,
# every capability dropped except switching to the unprivileged run users.
ARG PYTHON_VERSION=3.12
FROM python:${PYTHON_VERSION}-slim
# no pip / ensurepip inside: nothing can be installed, even by mistake
RUN rm -rf /usr/local/lib/python3*/site-packages/pip* /usr/local/lib/python3*/ensurepip /usr/local/bin/pip* \
 && mkdir -p /sandbox/empty /run/sandbox && chmod 555 /sandbox/empty
COPY --chmod=444 sandbox/runner.py sandbox/child.py sandbox/policy.py /sandbox/
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /sandbox
CMD ["python", "-I", "/sandbox/runner.py"]
