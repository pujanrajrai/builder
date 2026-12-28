"""SMTP backend that can dial a different address than the TLS name it verifies.

Why: itnepalsolutions.com is proxied by Cloudflare, which does not carry SMTP,
so the hostname cPanel gives us is unreachable on 465/587. EMAIL_CONNECT_HOST
names an unproxied record that points at the real mail server, while the TLS
certificate is still fully verified against EMAIL_HOST. Without
EMAIL_CONNECT_HOST this behaves exactly like Django's SMTP backend.
"""
import smtplib
import socket

from django.conf import settings
from django.core.mail.backends.smtp import EmailBackend as DjangoSMTPBackend


def _with_dial_address(base, connect_host):
    class Connection(base):
        def _get_socket(self, host, port, timeout):
            # host = EMAIL_HOST (TLS name); we only change where the TCP goes.
            sock = socket.create_connection((connect_host, port), timeout, self.source_address)
            if isinstance(self, smtplib.SMTP_SSL):
                return self.context.wrap_socket(sock, server_hostname=host)
            return sock  # STARTTLS later verifies against self._host == EMAIL_HOST

    return Connection


class EmailBackend(DjangoSMTPBackend):
    @property
    def connection_class(self):
        base = super().connection_class
        connect_host = getattr(settings, "EMAIL_CONNECT_HOST", "")
        return _with_dial_address(base, connect_host) if connect_host else base
