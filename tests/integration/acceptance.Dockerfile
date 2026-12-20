# Extend the disposable Debian role image built in the same CI job.
ARG ROLE_IMAGE=role-test
FROM ${ROLE_IMAGE}
ARG UV_VERSION
RUN pip install --no-cache-dir "uv==${UV_VERSION}" pexpect==4.9.0
# Only the disposable container's operator can use sudo. No login password or SSH daemon.
RUN useradd -m -s /bin/bash ops && \
    echo 'ops ALL=(root) NOPASSWD: ALL' > /etc/sudoers.d/ops && \
    chmod 0440 /etc/sudoers.d/ops && visudo -cf /etc/sudoers
WORKDIR /home/ops
USER ops
COPY --chown=ops pyproject.toml uv.lock ./
RUN uv sync --locked
ENV UV_OFFLINE=1
COPY --chown=ops onboard ansible.cfg ./
COPY --chown=ops examples/gvm-tools.conf.example examples/
COPY --chown=ops scripts/onboard*.py scripts/
COPY --chown=ops playbooks/ playbooks/
COPY --chown=ops roles/ roles/
COPY --chown=ops tests/fake_gvmd.py tests/integration/acceptance.py ./
CMD ["python", "acceptance.py"]
