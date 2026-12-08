"""Agent roles and their providers, from `content/agents/roles.yaml`.

Design: models are configuration, set per role behind one client
interface (ADR 0034); the instruction blocks' version is set here too, so
a prompt change is a version change (ADR 0035).
"""

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from tabletop_gm.agents.model import (
    SECONDS_TIMEOUT,
    FormClient,
    OpenAICompatible,
    Sampling,
)
from tabletop_gm.ruleset.yaml_loader import load_yaml

ROLES_FILE = Path("content/agents/roles.yaml")
"""Where the roles are configured, relative to the repository root."""

INTERPRETER = "interpreter"
ADJUDICATOR = "adjudicator"
DIRECTOR = "director"
ROLEPLAY = "roleplay"
NARRATOR = "narrator"
KNOWN_ROLES = (INTERPRETER, ADJUDICATOR, DIRECTOR, ROLEPLAY, NARRATOR)
"""Every role ADR 0034 names; the adjudicator and director are M3b."""


class BadRoles(ValueError):
    """The roles file is invalid; the message names the file."""


class Provider(BaseModel):
    """One provider's endpoint.

    Attributes:
        type: The API's type; only `openai_compatible` so far.
        base_url: The API's base URL.
        key_env: The environment variable holding the key.
        timeout_seconds: How long one request may take.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    # Design: `type`, as for entities (ADR 0030).
    type: Literal["openai_compatible"]
    base_url: str
    key_env: str
    timeout_seconds: float = Field(default=SECONDS_TIMEOUT, gt=0)

    def client(self) -> FormClient:
        """Makes this provider's client, reading its key now.

        Returns:
            The client.
        """
        return OpenAICompatible(
            self.base_url, self.key_env, self.timeout_seconds
        )


class Role(BaseModel):
    """One role's settings.

    Attributes:
        provider: The provider's name in `providers`.
        model: The provider's model name.
        temperature: Sampling temperature.
        max_tokens: The longest reply.
        version: The instruction blocks' version folder (ADR 0035).
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    provider: str
    model: str
    temperature: float = Field(ge=0)
    max_tokens: int = Field(gt=0)
    version: str

    @property
    def sampling(self) -> Sampling:
        """Model, temperature and length for the client."""
        return Sampling(self.model, self.temperature, self.max_tokens)


class Roles(BaseModel):
    """The whole roles file.

    Attributes:
        providers: Providers by name.
        roles: Roles by name; each a role ADR 0034 names.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    providers: dict[str, Provider]
    roles: dict[str, Role]

    def role(self, name: str) -> Role:
        """Returns a role's settings.

        Args:
            name: The role.

        Returns:
            Its settings.

        Raises:
            KeyError: If the file does not configure it.
        """
        if name not in self.roles:
            raise KeyError(f"role {name!r} is not configured")
        return self.roles[name]


def load_roles(path: Path = ROLES_FILE) -> Roles:
    """Loads and checks the roles file.

    Args:
        path: The file.

    Returns:
        The roles.

    Raises:
        BadRoles: If the file does not fit the model, names an unknown
            role, or a role names an unknown provider; the message names
            the file.
    """
    try:
        roles = Roles.model_validate(load_yaml(path))
    except ValidationError as error:
        raise BadRoles(f"{path}: {error}") from None
    for name, role in roles.roles.items():
        if name not in KNOWN_ROLES:
            raise BadRoles(
                f"{path}: unknown role {name!r}; roles are {KNOWN_ROLES}"
            )
        if role.provider not in roles.providers:
            raise BadRoles(
                f"{path}: role {name!r} names unknown provider "
                f"{role.provider!r}"
            )
    return roles
