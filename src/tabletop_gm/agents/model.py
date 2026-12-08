"""The one interface every model call goes through (a "port").

The real adapter (an OpenAI-compatible API such as Zhipu GLM) and the test
fakes implement it, so no test needs an API key. Timeouts and the retry on
a transport error belong in the adapter, in one place (ADR 0010).

Design: a reply is a form. The role's Pydantic model is sent as a
function-calling schema, so the reply arrives as structured arguments;
no model ever runs tools or changes state (ADR 0035).
"""

import json
import os
import urllib.error
import urllib.request
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

from pydantic import BaseModel, ValidationError

CHARS_PER_TOKEN = 4
"""The rough count used where a provider reports no tokens (ADR 0035)."""


@dataclass(frozen=True)
class Message:
    """One chat message.

    Attributes:
        role: "system", "user" or "assistant".
        content: The message text.
    """

    role: str
    content: str

    def as_dict(self) -> dict[str, str]:
        """Returns the message as the chat API takes it."""
        return {"role": self.role, "content": self.content}


@dataclass(frozen=True)
class Reply:
    """A model's free-text reply.

    Attributes:
        text: The reply text.
        model: Name of the model that answered.
        prompt_chars: Size of the prompt that was sent.
    """

    text: str
    model: str
    prompt_chars: int


@dataclass(frozen=True)
class Sampling:
    """How one role's calls are made, from `roles.yaml`.

    Attributes:
        model: The provider's model name.
        temperature: Sampling temperature.
        max_tokens: The longest reply.
    """

    model: str
    temperature: float
    max_tokens: int


@dataclass(frozen=True)
class FormReply[M: BaseModel]:
    """A reply to a form: the raw arguments and, if they fit, the form.

    Attributes:
        raw: The function-call arguments as the model wrote them.
        form: The parsed form; None if the arguments did not fit.
        error: Why they did not fit, for the retry; None if they did.
        model: Name of the model that answered.
        tokens_in: Prompt tokens.
        tokens_out: Reply tokens.
    """

    raw: str
    form: M | None
    error: str | None
    model: str
    tokens_in: int
    tokens_out: int


class ModelUnavailable(RuntimeError):
    """The provider could not be reached or answered with an error.

    The message never includes the key or the request's headers.
    """


class ModelClient(Protocol):
    """Anything that can answer a list of messages for an agent role."""

    def reply(self, messages: Sequence[Message], *, role: str) -> Reply:
        """Sends messages to the model and returns its free-text reply.

        Args:
            messages: The conversation so far.
            role: The agent role making the call.

        Returns:
            The model's reply.
        """
        ...


class FormClient(Protocol):
    """Anything that can answer a form (ADR 0035)."""

    def reply_form[M: BaseModel](
        self,
        messages: Sequence[Message],
        form: type[M],
        sampling: Sampling,
    ) -> FormReply[M]:
        """Asks for a reply as the form's function-call arguments.

        Args:
            messages: The conversation so far.
            form: The role's output model.
            sampling: Model, temperature and length.

        Returns:
            The raw arguments and the parsed form, or why they did not fit.

        Raises:
            ModelUnavailable: If the provider failed, after one retry.
        """
        ...


def parse_form[M: BaseModel](raw: str, form: type[M]) -> M | str:
    """Parses function-call arguments into a form.

    Args:
        raw: The arguments, a JSON object.
        form: The form's model.

    Returns:
        The form, or a sentence saying what was wrong, for the retry.
    """
    try:
        return form.model_validate_json(raw)
    except ValidationError as error:
        problems = "; ".join(
            f"{'.'.join(str(p) for p in e['loc']) or 'reply'}: {e['msg']}"
            for e in error.errors()
        )
        return f"the arguments do not fit the form: {problems}"


def _tokens(text: str) -> int:
    return max(1, len(text) // CHARS_PER_TOKEN)


def _form_reply[M: BaseModel](
    raw: str, form: type[M], model: str, tokens_in: int, tokens_out: int
) -> FormReply[M]:
    parsed = parse_form(raw, form)
    return FormReply(
        raw=raw,
        form=None if isinstance(parsed, str) else parsed,
        error=parsed if isinstance(parsed, str) else None,
        model=model,
        tokens_in=tokens_in,
        tokens_out=tokens_out,
    )


@dataclass
class FakeModel:
    """Returns scripted replies in order and records what each call sent.

    For forms, each scripted reply is the function-call arguments.

    Attributes:
        script: Replies still to give, in order.
        sent: Each call's role (or form name) and messages.
    """

    script: list[str]
    sent: list[tuple[str, list[Message]]] = field(
        default_factory=list[tuple[str, list[Message]]]
    )

    def _next(self, messages: Sequence[Message], name: str) -> str:
        if not self.script:
            raise AssertionError(f"FakeModel ran out of replies ({name})")
        self.sent.append((name, list(messages)))
        return self.script.pop(0)

    def reply(self, messages: Sequence[Message], *, role: str) -> Reply:
        """Returns the next scripted reply.

        Args:
            messages: The conversation so far; recorded in `sent`.
            role: The agent role making the call.

        Returns:
            The next scripted reply.

        Raises:
            AssertionError: If the script has run out.
        """
        chars = sum(len(m.content) for m in messages)
        text = self._next(messages, role)
        return Reply(text=text, model="fake", prompt_chars=chars)

    def reply_form[M: BaseModel](
        self,
        messages: Sequence[Message],
        form: type[M],
        sampling: Sampling,
    ) -> FormReply[M]:
        """Returns the next scripted arguments, parsed into the form.

        Args:
            messages: The conversation so far; recorded in `sent`.
            form: The form's model.
            sampling: Ignored.

        Returns:
            The scripted arguments and the parse; tokens estimated.

        Raises:
            AssertionError: If the script has run out.
        """
        raw = self._next(messages, form.__name__)
        prompt = "".join(m.content for m in messages)
        return _form_reply(raw, form, "fake", _tokens(prompt), _tokens(raw))


SECONDS_TIMEOUT = 60.0
"""How long one request may take before it counts as a transport error."""
TRANSPORT_ATTEMPTS = 2
"""One request, then one retry on a transport error."""
SERVER_ERROR = 500
"""HTTP statuses from here up are the server's fault, so worth a retry."""


class OpenAICompatible:
    """A client for an OpenAI-compatible chat API, such as Zhipu GLM.

    The key is read from the environment when the client is made and is
    sent only in the `Authorization` header; it is never logged, printed
    or put in an error message.

    Attributes:
        base_url: The API's base URL, without `/chat/completions`.
        timeout: Seconds before a request counts as a transport error.
    """

    def __init__(
        self,
        base_url: str,
        key_env: str,
        timeout: float = SECONDS_TIMEOUT,
    ) -> None:
        """Creates the client.

        Args:
            base_url: The API's base URL.
            key_env: The environment variable holding the key.
            timeout: Seconds before a request counts as a transport error.

        Raises:
            ModelUnavailable: If the variable is not set.
        """
        key = os.environ.get(key_env)
        if not key:
            raise ModelUnavailable(f"{key_env} is not set")
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._key = key

    def __repr__(self) -> str:
        """Names the endpoint, never the key."""
        return f"OpenAICompatible({self.base_url!r})"

    def reply_form[M: BaseModel](
        self,
        messages: Sequence[Message],
        form: type[M],
        sampling: Sampling,
    ) -> FormReply[M]:
        """Asks for the form as a function call.

        Args:
            messages: The conversation so far.
            form: The form's model.
            sampling: Model, temperature and length.

        Returns:
            The arguments, the parse and the reported token counts.

        Raises:
            ModelUnavailable: If both attempts failed in transport, or the
                reply is not a chat completion.
        """
        body = _request_body(messages, form, sampling)
        answer = self._post(body)
        try:
            message = answer["choices"][0]["message"]
            usage = answer.get("usage", {})
            calls: list[Any] = message.get("tool_calls") or []
            raw = str(calls[0]["function"]["arguments"]) if calls else _NO_CALL
        except (KeyError, IndexError, TypeError) as error:
            raise ModelUnavailable(
                f"the reply is not a chat completion ({error!r})"
            ) from None
        return _form_reply(
            raw,
            form,
            str(answer.get("model", sampling.model)),
            int(usage.get("prompt_tokens", 0)),
            int(usage.get("completion_tokens", 0)),
        )

    def _post(self, body: dict[str, Any]) -> dict[str, Any]:
        data = json.dumps(body).encode("utf-8")
        failure = ""
        for _ in range(TRANSPORT_ATTEMPTS):
            request = urllib.request.Request(
                f"{self.base_url}/chat/completions",
                data=data,
                headers={
                    "Authorization": f"Bearer {self._key}",
                    "Content-Type": "application/json",
                },
                method="POST",
            )
            try:
                with urllib.request.urlopen(
                    request, timeout=self.timeout
                ) as response:
                    return json.loads(response.read().decode("utf-8"))
            except urllib.error.HTTPError as error:
                failure = f"HTTP {error.code}"
                if error.code < SERVER_ERROR:
                    break
            except (TimeoutError, urllib.error.URLError, OSError) as error:
                failure = type(error).__name__
        raise ModelUnavailable(f"{self.base_url} failed: {failure}")


_NO_CALL = "{}"
"""Stands for the arguments when the model called no function, so the
form's own validation says what is missing."""


def _request_body(
    messages: Sequence[Message], form: type[BaseModel], sampling: Sampling
) -> dict[str, Any]:
    name = form.__name__
    return {
        "model": sampling.model,
        "messages": [m.as_dict() for m in messages],
        "temperature": sampling.temperature,
        "max_tokens": sampling.max_tokens,
        "tools": [
            {
                "type": "function",
                "function": {
                    "name": name,
                    "description": (form.__doc__ or name).strip(),
                    "parameters": form.model_json_schema(),
                },
            }
        ],
        "tool_choice": "auto",
    }
