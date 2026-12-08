"""Calling a role: retries, failures, the call log and hook 4."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import ClassVar, Literal

import pytest
from pydantic import BaseModel, ConfigDict

from tabletop_gm.agents.call import (
    CALL_LOG,
    INVALID_REPLY,
    MODEL_UNAVAILABLE,
    AgentFailed,
    Caller,
    CallLog,
    call_role,
)
from tabletop_gm.agents.model import (
    FakeModel,
    Message,
    ModelUnavailable,
    OpenAICompatible,
    Sampling,
)
from tabletop_gm.agents.roles import Roles
from tabletop_gm.observe.clock import FixedClock
from tabletop_gm.observe.observer import Fanout
from tests.secrets_check import FAKE_KEYS, files_with_keys, plant_keys
from tests.unit.observe.test_fanout import HELLO, Kept

CLOCK = FixedClock(time="2026-12-08T09:00:00.000Z", session=HELLO.session)


class Choice(BaseModel):
    """Pick a command against someone here."""

    model_config = ConfigDict(extra="forbid")

    command: Literal["talk", "attack"]
    target: str


ROLES = Roles.model_validate(
    {
        "providers": {
            "zhipu": {
                "type": "openai_compatible",
                "base_url": "http://unused",
                "key_env": "ZHIPU_API_KEY",
            }
        },
        "roles": {
            "interpreter": {
                "provider": "zhipu",
                "model": "glm-test",
                "temperature": 0,
                "max_tokens": 100,
                "version": "v1",
            }
        },
    }
)
MESSAGES = [
    Message(role="system", content="Choose."),
    Message(role="user", content="Odo is here."),
]
GOOD = '{"command": "talk", "target": "odo"}'
BAD = '{"command": "dance", "target": "odo"}'


def caller(client, log=None, observer=None) -> Caller:
    return Caller(
        roles=ROLES,
        clients={"zhipu": client},
        log=log or CallLog(),
        clock=CLOCK,
        **({"observer": observer} if observer else {}),
    )


def test_a_good_reply_is_returned_and_logged():
    log = CallLog()

    choice = call_role(
        caller(FakeModel([GOOD]), log), "interpreter", Choice, MESSAGES, "m1"
    )

    assert choice == Choice(command="talk", target="odo")
    [line] = log.lines
    assert (line.call_id, line.message_id, line.role) == (
        "m1/agent1",
        "m1",
        "interpreter",
    )
    assert (line.valid, line.attempts, line.replies) == (True, 1, [GOOD])
    assert line.prompt_version == "v1" and line.prompt is None


def test_a_malformed_reply_is_retried_once_with_the_error():
    fake = FakeModel([BAD, GOOD])

    choice = call_role(caller(fake), "interpreter", Choice, MESSAGES)

    assert choice.command == "talk"
    retry = fake.sent[1][1]
    assert retry[-2] == Message(role="assistant", content=BAD)
    assert "command" in retry[-1].content


def test_a_second_malformed_reply_raises_agent_failed():
    log = CallLog()

    with pytest.raises(AgentFailed) as failed:
        call_role(
            caller(FakeModel([BAD, BAD]), log),
            "interpreter",
            Choice,
            MESSAGES,
            "m2",
        )

    assert failed.value.reason == INVALID_REPLY
    assert failed.value.call_id == "m2/agent1"
    [line] = log.lines
    assert (line.valid, line.attempts, line.failure) == (
        False,
        2,
        INVALID_REPLY,
    )


def test_a_reply_the_briefing_rejects_is_retried():
    def known_target(choice: Choice) -> str | None:
        return (
            None
            if choice.target == "odo"
            else f"no one is called {choice.target}"
        )

    fake = FakeModel(['{"command": "talk", "target": "bob"}', GOOD])

    choice = call_role(
        caller(fake), "interpreter", Choice, MESSAGES, check=known_target
    )

    assert choice.target == "odo"
    assert "no one is called bob" in fake.sent[1][1][-1].content


class Down:
    def reply_form(self, messages, form, sampling):
        raise ModelUnavailable("http://x failed: HTTP 503")


def test_an_unavailable_model_raises_agent_failed_with_its_reason():
    log = CallLog()

    with pytest.raises(AgentFailed) as failed:
        call_role(caller(Down(), log), "interpreter", Choice, MESSAGES)

    assert failed.value.reason == MODEL_UNAVAILABLE
    assert log.lines[0].failure == MODEL_UNAVAILABLE


def test_calls_are_numbered_per_message():
    c = caller(FakeModel([GOOD, GOOD, GOOD]))

    for message in ("m1", "m1", "m2"):
        call_role(c, "interpreter", Choice, MESSAGES, message)

    assert c.calls == {"m1": 2, "m2": 1}


def test_hook_4_is_one_llm_run_with_inputs_and_outputs_kept_out_of_frames():
    kept = Kept()
    fanout = Fanout([kept], CLOCK)
    fanout.emit(HELLO)

    call_role(
        caller(FakeModel([BAD, GOOD]), observer=fanout),
        "interpreter",
        Choice,
        MESSAGES,
        "m1",
    )

    [run] = [e.payload for e in kept.envelopes if e.type == "run"]
    assert (run["run_type"], run["name"]) == ("llm", "interpreter")
    assert (
        run["data"]["attempts"] == 2 and run["data"]["call_id"] == "m1/agent1"
    )
    assert run["data"]["valid"] is True
    [(_, io)] = kept.closed
    assert io.outputs == {"command": "talk", "target": "odo"}
    assert io.inputs[1]["content"] == "Odo is here."
    assert "Odo is here." not in json.dumps(kept.frames())


# --- The real client against a local stub server -------------------------


class Stub(BaseHTTPRequestHandler):
    """Answers chat completions with scripted statuses and arguments."""

    script: ClassVar[list[tuple[int, str]]] = []
    seen: ClassVar[list[dict]] = []

    def do_POST(self):
        length = int(self.headers["Content-Length"])
        body = json.loads(self.rfile.read(length))
        Stub.seen.append({"auth": self.headers["Authorization"], "body": body})
        status, arguments = Stub.script.pop(0)
        answer = {
            "model": body["model"],
            "choices": [
                {
                    "message": {
                        "tool_calls": [
                            {
                                "function": {
                                    "name": "Choice",
                                    "arguments": arguments,
                                }
                            }
                        ]
                    }
                }
            ],
            "usage": {"prompt_tokens": 12, "completion_tokens": 5},
        }
        data = json.dumps(answer).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


@pytest.fixture
def stub(monkeypatch):
    plant_keys(monkeypatch)
    Stub.script, Stub.seen = [], []
    server = HTTPServer(("127.0.0.1", 0), Stub)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


SAMPLING = Sampling(model="glm-test", temperature=0.0, max_tokens=100)


def test_the_real_client_sends_the_form_as_a_function_and_parses_it(stub):
    Stub.script = [(200, GOOD)]
    client = OpenAICompatible(stub, "ZHIPU_API_KEY")

    reply = client.reply_form(MESSAGES, Choice, SAMPLING)

    assert reply.form == Choice(command="talk", target="odo")
    assert (reply.tokens_in, reply.tokens_out, reply.model) == (
        12,
        5,
        "glm-test",
    )
    [sent] = Stub.seen
    assert sent["auth"] == f"Bearer {FAKE_KEYS['ZHIPU_API_KEY']}"
    tool = sent["body"]["tools"][0]["function"]
    assert (
        tool["name"] == "Choice"
        and "target" in tool["parameters"]["properties"]
    )
    assert sent["body"]["temperature"] == 0.0


def test_the_real_client_retries_once_on_a_server_error(stub):
    Stub.script = [(503, GOOD), (200, GOOD)]

    reply = OpenAICompatible(stub, "ZHIPU_API_KEY").reply_form(
        MESSAGES, Choice, SAMPLING
    )

    assert reply.form is not None and len(Stub.seen) == 2


def test_the_real_client_gives_up_on_a_client_error_without_the_key(stub):
    Stub.script = [(401, GOOD)]

    with pytest.raises(ModelUnavailable) as failed:
        OpenAICompatible(stub, "ZHIPU_API_KEY").reply_form(
            MESSAGES, Choice, SAMPLING
        )

    assert "HTTP 401" in str(failed.value) and len(Stub.seen) == 1
    assert FAKE_KEYS["ZHIPU_API_KEY"] not in str(failed.value)
    assert FAKE_KEYS["ZHIPU_API_KEY"] not in repr(
        OpenAICompatible(stub, "ZHIPU_API_KEY")
    )


def test_a_missing_key_names_the_variable_only(monkeypatch):
    monkeypatch.delenv("ZHIPU_API_KEY", raising=False)

    with pytest.raises(ModelUnavailable, match="ZHIPU_API_KEY is not set"):
        OpenAICompatible("http://unused", "ZHIPU_API_KEY")


@pytest.mark.parametrize("log_prompts", [False, True])
def test_the_call_log_never_contains_a_key(stub, tmp_path, log_prompts):
    Stub.script = [(200, BAD), (200, GOOD)]
    log = CallLog(tmp_path / CALL_LOG, log_prompts=log_prompts)
    client = OpenAICompatible(stub, "ZHIPU_API_KEY")

    call_role(caller(client, log), "interpreter", Choice, MESSAGES, "m1")

    assert (log.lines[0].prompt is not None) == log_prompts
    assert files_with_keys(tmp_path) == []
