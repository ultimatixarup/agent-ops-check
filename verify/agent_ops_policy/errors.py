"""Errors that the CLI turns into exit code 2."""


class PolicyError(Exception):
    """The policy file is missing, unreadable, or does not match the schema."""
