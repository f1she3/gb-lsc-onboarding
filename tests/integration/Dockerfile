ARG DISTRO=debian:12-slim
FROM ${DISTRO}
# Distribution packages provision the isolated SSH service. No ports are exposed.
RUN if command -v apt-get >/dev/null; then \
        apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        python3-venv openssh-server sudo; \
    else \
        dnf install -y python3.12 python3.12-pip openssh-server sudo && \
        /usr/libexec/openssh/sshd-keygen rsa; \
    fi && mkdir -p /run/sshd /etc/ssh/sshd_config.d
RUN if command -v python3.12 >/dev/null; then python3.12 -m venv /opt/controller; \
    else python3 -m venv /opt/controller; fi && \
    /opt/controller/bin/pip install --no-cache-dir ansible-core==2.19.15
RUN /opt/controller/bin/pip install --no-cache-dir paramiko==4.0.0
ENV PATH="/opt/controller/bin:${PATH}"
WORKDIR /work
COPY ansible.cfg ./
COPY roles/ roles/
COPY tests/integration/role.yml tests/integration/run.sh tests/integration/ssh_sessions.py ./
CMD ["sh", "run.sh"]
