"""Parsing a model's reply into a role's output schema.

Tolerant of how models wrap JSON (code fences, a sentence first), strict
about what the JSON contains.
"""

import re
from dataclasses import dataclass

from pydantic import BaseModel, ValidationError

_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL)


@dataclass(frozen=True)
class ParseError:
    """Why a reply didn't parse; sent back to the model on a retry.

    Attributes:
        message: What was wrong.
    """

    message: str


def parse_reply[M: BaseModel](text: str, schema: type[M]) -> M | ParseError:
    """Parses a reply into `schema`.

    Args:
        text: The model's reply.
        schema: The role's output model.

    Returns:
        The parsed output, or a ParseError saying what was wrong.
    """
    candidate = _extract_json(text)
    if candidate is None:
        return ParseError("the reply contains no JSON object")
    try:
        return schema.model_validate_json(candidate)
    except ValidationError as error:
        problems = "; ".join(
            f"{'.'.join(str(p) for p in e['loc']) or 'reply'}: {e['msg']}"
            for e in error.errors()
        )
        return ParseError(f"the JSON does not match the schema: {problems}")


def _extract_json(text: str) -> str | None:
    fenced = _FENCE.search(text)
    body = fenced.group(1) if fenced else text
    start, end = body.find("{"), body.rfind("}")
    if start == -1 or end < start:
        return None
    return body[start : end + 1]
