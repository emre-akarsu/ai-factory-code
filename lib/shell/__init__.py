"""Product shell: the parts every sellable product needs before its own features.

Accounts and sign-in, organisations with roles and invites, safe uploads, an
audit trail, request limits and a small web server that enforces them.
Standard library only. Switched on per product in product.json under "shell".
"""


class Refused(Exception):
    """A request the shell or the product will not carry out. Safe to show to the user."""

    def __init__(self, status, code, message):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message
