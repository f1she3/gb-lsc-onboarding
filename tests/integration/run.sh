#!/bin/sh
set -eu
role() {
    ansible-playbook -i localhost, -c local role.yml "$@"
}
refuse() {
    expected=$1
    shift
    if role "$@" > /run/rejected.log 2>&1 || ! grep -F "$expected" /run/rejected.log; then
        cat /run/rejected.log
        exit 1
    fi
}
other() {
    /usr/sbin/sshd -T -C user=root,host=scanner,addr=198.51.100.5
}
refuse 'Set scan_account_source' -e scan_account_source=
refuse 'Remove scan_account_phase' -e scan_account_phase=created
refuse 'dedicated lowercase' -e scan_account_user=root
useradd -m -U -s /bin/sh existing
refuse 'Unmanaged account' -e scan_account_user=existing
test "$(getent passwd existing | cut -d: -f7)" = /bin/sh
cp /etc/ssh/sshd_config /run/original
sed -i '/Include.*sshd_config.d/d' /etc/ssh/sshd_config
refuse 'Expected one Include'
cp /run/original /etc/ssh/sshd_config
# Earlier Match rules for just the second source must be detected in preflight.
printf 'Match User gvmscan Address 198.51.100.6\n    AllowTcpForwarding yes\n' > /etc/ssh/sshd_config.d/00-conflict.conf
refuse 'allowtcpforwarding for 198.51.100.6'
rm /etc/ssh/sshd_config.d/00-conflict.conf
if grep -q '^VERSION_ID="13"' /etc/os-release; then
    sed -i '1i UsePAM no' /etc/ssh/sshd_config
fi
other > /run/before
role --check
refuse 'SSHD validation or reload failed' -e scan_account_sshd_service=missing-test-service -e scan_account_user=rollback
test ! -e /etc/ssh/sshd_config.d/rollback.conf
test ! -e /etc/ssh/authorized_keys/rollback
if getent passwd gvmscan; then exit 1; fi
role
other > /run/after
test "$(cat /run/before)" = "$(cat /run/after)"
test "$(stat -c '%U:%a' /etc/ssh/authorized_keys/gvmscan)" = root:644
grep -F 'from="198.51.100.5,198.51.100.6" ssh-rsa ' /etc/ssh/authorized_keys/gvmscan
test "$(getent passwd gvmscan | cut -d: -f7)" = /bin/bash
test "$(getent shadow gvmscan | cut -d: -f2)" = '*'
test "$(stat -c '%U:%a' /etc/ssh/authorized_keys/.gvmscan.owner)" = root:600
role > /run/rerun.log || { cat /run/rerun.log; exit 1; }
grep 'changed=0 ' /run/rerun.log
python ssh_sessions.py
cp /etc/ssh/authorized_keys/.gvmscan.owner /run/identity
echo changed > /etc/ssh/authorized_keys/.gvmscan.owner
refuse 'identity changed'
cp /run/identity /etc/ssh/authorized_keys/.gvmscan.owner
printf 'gvmscan ALL=(ALL) /usr/bin/true\n' > /etc/sudoers.d/scan-check
refuse 'sudo privileges'
rm /etc/sudoers.d/scan-check
usermod -aG daemon gvmscan
refuse 'supplementary groups'
