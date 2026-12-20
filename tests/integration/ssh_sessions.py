"""Exercise the role's installed policy inside the network-isolated Linux test image."""

import json
import socket
import subprocess
import time
from contextlib import contextmanager
from ipaddress import ip_address
from pathlib import Path

import paramiko

USER = "gvmscan"
ADDRESS = socket.gethostbyname("localhost")
PORT = 2222


def install(public, source):
    settings = {"scan_account_pubkey": public, "scan_account_source": source}
    subprocess.run(  # noqa: S603 - fixed test playbook in the isolated image
        [
            "/opt/controller/bin/ansible-playbook",
            "-i",
            "localhost,",
            "-c",
            "local",
            "role.yml",
            "-e",
            json.dumps(settings),
        ],
        check=True,
        timeout=90,
    )


@contextmanager
def server():
    command = ["/usr/sbin/sshd", "-D", "-e", "-p", str(PORT), "-o", f"ListenAddress={ADDRESS}"]
    with subprocess.Popen(command) as process:  # noqa: S603 - loopback only
        try:
            for _ in range(100):
                if process.poll() is not None:
                    raise RuntimeError("sshd stopped during startup")
                try:
                    with socket.create_connection((ADDRESS, PORT), timeout=1):
                        break
                except ConnectionRefusedError:
                    time.sleep(0.05)
            else:
                raise TimeoutError("sshd never started")
            yield
        finally:
            process.terminate()


@contextmanager
def session():
    with (
        socket.create_connection((ADDRESS, PORT), timeout=5) as sock,
        paramiko.Transport(sock) as client,
    ):
        client.auth_timeout = 10
        client.start_client(timeout=10)
        host_key = client.get_remote_server_key().get_base64()
        trusted = [p.read_text().split()[1] for p in Path("/etc/ssh").glob("ssh_host_*_key.pub")]
        assert host_key in trusted
        yield client


def denied(method, *args, **kwargs):
    with session() as client:
        try:
            method(client, USER, *args, **kwargs)
        except paramiko.AuthenticationException as error:
            assert not client.is_authenticated()
            if method != paramiko.Transport.auth_publickey:
                # A bad password alone would also fail on a password-enabled server.
                assert isinstance(error, paramiko.BadAuthenticationType)
                assert error.allowed_types == ["publickey"]
            return
        raise AssertionError(f"Unexpected authentication result for {method.__name__}")


def verify(client):
    with client.open_session(timeout=10) as channel:
        channel.settimeout(10)
        channel.exec_command("id -un && test ! -w /etc/ssh/authorized_keys/gvmscan")
        assert channel.makefile().read().strip() == USER.encode()
        assert channel.recv_exit_status() == 0

    # A connection through an SSH local forward requests this channel. A local
    # listener alone would succeed even when sshd refuses the channel.
    try:
        client.open_channel("direct-tcpip", (ADDRESS, PORT), (ADDRESS, 12345), timeout=10)
    except paramiko.ChannelException as error:
        assert error.code == paramiko.OPEN_FAILED_ADMINISTRATIVELY_PROHIBITED
    else:
        raise AssertionError("Local forwarding unexpectedly permitted")


def main():
    # Docker Desktop can leave inactive tunnel devices in an isolated namespace.
    external = any(
        Path("/sys/class/net", name, "operstate").read_text().strip() != "down"
        for _, name in socket.if_nameindex()
        if name != "lo"
    )
    if not Path("/.dockerenv").exists() or external or not ip_address(ADDRESS).is_loopback:
        raise RuntimeError("Run only inside the disposable Docker image with --network none")
    # Paramiko keeps the disposable signer in memory. Only the public part leaves this process.
    signer = paramiko.RSAKey.generate(3072)
    public = f"{signer.get_name()} {signer.get_base64()}"
    install(public, "198.51.100.5")
    with server():
        denied(paramiko.Transport.auth_publickey, signer)
        install(public, ADDRESS)
        with session() as client:
            client.auth_publickey(USER, signer)
            assert client.is_authenticated()
            verify(client)
        denied(paramiko.Transport.auth_none)
        denied(paramiko.Transport.auth_password, "fictive", fallback=False)
    print("SSH login, source restriction, key permissions and forwarding verified")


if __name__ == "__main__":
    main()
