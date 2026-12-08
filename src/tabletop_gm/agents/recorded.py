"""Replaying a session's model calls from its call log (ADR 0036).

`RecordedModel` answers every attempt with the reply the log recorded, in
order, so a session runs again with no provider. A call whose briefing
differs from the recording is reported as a warning, which is how a
prompt change shows up in a regression test.
"""

import logging
from collections.abc import Sequence
from dataclasses import dataclass, field

from pydantic import BaseModel

from tabletop_gm.agents.call import CallLine, briefing_hash
from tabletop_gm.agents.model import FormReply, Message, Sampling, parse_form

_LOG = logging.getLogger(__name__)


class RecordingExhausted(AssertionError):
    """The replay asked for more replies than were recorded."""


@dataclass
class RecordedModel:
    """A form client that replays a call log.

    Attributes:
        lines: The recorded calls, in order.
        warnings: One sentence per call whose briefing changed.
    """

    lines: Sequence[CallLine]
    warnings: list[str] = field(default_factory=list[str])
    _call: int = 0
    _attempt: int = 0

    def reply_form[M: BaseModel](
        self,
        messages: Sequence[Message],
        form: type[M],
        sampling: Sampling,
    ) -> FormReply[M]:
        """Returns the next recorded reply, parsed into the form.

        Args:
            messages: The conversation so far; its briefing is compared
                with the recording's on a call's first attempt.
            form: The form's model.
            sampling: Ignored.

        Returns:
            The recorded arguments and their parse, with the recorded
            model and, on the first attempt, its token counts.

        Raises:
            RecordingExhausted: If every recorded reply has been used.
        """
        line = self._current()
        first = self._attempt == 0
        if first and briefing_hash(messages) != line.briefing_hash:
            warning = f"call {line.call_id} ({line.role}): briefing changed"
            self.warnings.append(warning)
            _LOG.warning(warning)
        raw = line.replies[self._attempt]
        self._attempt += 1
        if self._attempt == len(line.replies):
            self._call, self._attempt = self._call + 1, 0
        parsed = parse_form(raw, form)
        return FormReply(
            raw=raw,
            form=None if isinstance(parsed, str) else parsed,
            error=parsed if isinstance(parsed, str) else None,
            model=line.model,
            tokens_in=line.tokens_in if first else 0,
            tokens_out=line.tokens_out if first else 0,
        )

    def _current(self) -> CallLine:
        # A call that failed in transport recorded no reply; skip it.
        while (
            self._call < len(self.lines) and not self.lines[self._call].replies
        ):
            self._call += 1
        if self._call >= len(self.lines):
            raise RecordingExhausted(
                f"the replay needed more than {len(self.lines)} calls"
            )
        return self.lines[self._call]
