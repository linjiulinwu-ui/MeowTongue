"""One-outstanding-poll delivery for an alternating conversation over half-duplex audio."""

from collections import deque
import secrets
from time import monotonic

from . import codec
from .codec import Message
from .converse import Receive, Send
from .meow_compact import MeowProfile, compact_pcm

FIELD = "x-awlp-arq"
WIRE_TAG = 0xC9
DIRECTIONS = ("poll", "reply", "finish")
DEFAULT_RETRIES = 2
MAX_RETRIES = 8
_MASK = 0xFFFFFFFF


def wrap(session: int, ident: int, direction: str, message: Message | None = None) -> Message:
    """Put a transport identity on a semantic frame without embedding a second JSON object."""
    if message is None:
        return {"version": 1, "id": ident, "kind": "status", "fields": {"state": "link", FIELD: [session, direction, None]}}
    if FIELD in message["fields"] or direction == "finish":
        raise ValueError("invalid semantic frame for the reliable link")
    return {**message, "id": ident, "fields": {**message["fields"], FIELD: [session, direction, message["id"]]}}


def unwrap(frame: Message) -> tuple[int, str, Message | None]:
    """Recover canonical semantic identity independently of the poll transaction number."""
    fields = frame["fields"]
    tag = fields.get(FIELD)
    if (not isinstance(tag, list) or len(tag) != 3 or not codec.natural(tag[0]) or tag[1] not in DIRECTIONS
            or (tag[2] is not None and not codec.natural(tag[2]))):
        raise ValueError("invalid reliable link metadata")
    session, direction, semantic_id = tag
    if semantic_id is None:
        if frame["kind"] != "status" or fields != {"state": "link", FIELD: tag}:
            raise ValueError("invalid reliable link control")
        return session, direction, None
    if direction == "finish":
        raise ValueError("reliable link finish cannot carry a message")
    return session, direction, {**frame, "id": semantic_id, "fields": {key: value for key, value in fields.items() if key != FIELD}}


def pack_wire(frame: Message, *, sense_ids: bool) -> bytes | None:
    """Pack a reliable frame under the existing acoustic session encoding."""
    from . import logic_session_wire

    try:
        session, direction, semantic = unwrap(frame)
    except ValueError:
        return None
    offset = (frame["id"] - session) & _MASK
    if offset > 255:
        return None
    flags = DIRECTIONS.index(direction)
    tail = b""
    if semantic is not None:
        tail = codec.encode(semantic)
        compact = logic_session_wire.encode(semantic, tail, sense_ids=sense_ids)
        if compact is not None and len(compact) < len(tail):
            flags |= 8
            tail = compact
        else:
            flags |= 4
    return bytes((WIRE_TAG,)) + session.to_bytes(4, "big") + bytes((offset, flags)) + tail


def unpack_wire(body: bytes, *, sense_ids: bool) -> Message:
    from . import logic_session_wire

    if len(body) < 7 or body[0] != WIRE_TAG:
        raise ValueError("truncated reliable link frame")
    session, offset, flags = int.from_bytes(body[1:5], "big"), body[5], body[6]
    form, direction = divmod(flags, 4)
    tail = body[7:]
    if direction >= len(DIRECTIONS) or form > 2 or bool(tail) != bool(form):
        raise ValueError("invalid reliable link wire flags")
    if form == 0:
        semantic = None
    elif form == 1:
        semantic = codec.decode(tail)
    elif tail[0] != WIRE_TAG:
        semantic = logic_session_wire.decode(tail, sense_ids=sense_ids)
    else:
        raise ValueError("nested reliable link frame")
    frame = wrap(session, (session + offset) & _MASK, DIRECTIONS[direction], semantic)
    unwrap(frame)
    return frame


class ReliableLink:
    """The initiating device polls. The other device only transmits a matching response."""

    def __init__(self, send: Send, receive: Receive, *, starts: bool, profile: MeowProfile,
                 timeout: float, retries: int) -> None:
        if type(retries) is not int or not 0 <= retries <= MAX_RETRIES:
            raise ValueError(f"reliable link retries must be between 0 and {MAX_RETRIES}")
        if not 0 < timeout <= 3600:
            raise ValueError("reliable link timeout must be positive and at most 3600 seconds")
        self._send = send
        self._receive = receive
        self.starts = starts
        self.profile = profile
        self.timeout = timeout
        self.retries = retries
        self.session = secrets.randbits(32) if starts else None
        self.next_id = self.session
        self._inbox: deque[Message] = deque()
        self._pending: Message | None = None
        self._cached: tuple[Message, Message] | None = None
        self._wire: list[dict] = []
        self._retransmissions = 0
        self._replayed_replies = 0
        self._finish_seen = False
        self._finish_sent = False

    def _emit(self, frame: Message) -> None:
        self._send(compact_pcm(frame, profile=self.profile, compact_session=True))
        self._wire.append({"direction": "send", "message": frame})

    def _incoming(self, deadline: float) -> tuple[Message, int, str, Message | None] | None:
        while monotonic() < deadline and (capture := self._receive(deadline)) is not None:
            frame = capture.message
            try:
                session, direction, semantic = unwrap(frame)
            except ValueError:
                continue
            return frame, session, direction, semantic
        return None

    def _record(self, frame: Message) -> None:
        self._wire.append({"direction": "receive", "message": frame})

    def _advance(self) -> None:
        assert self.next_id is not None
        self.next_id = (self.next_id + 1) & _MASK

    def _exchange(self, message: Message | None) -> None:
        assert self.session is not None and self.next_id is not None
        poll = wrap(self.session, self.next_id, "poll", message)
        for attempt in range(self.retries + 1):
            if attempt:
                self._retransmissions += 1
            self._emit(poll)
            deadline = monotonic() + self.timeout
            while (incoming := self._incoming(deadline)) is not None:
                frame, session, direction, semantic = incoming
                if session != self.session or direction != "reply" or frame["id"] != poll["id"]:
                    continue
                self._record(frame)
                self._advance()
                if semantic is not None:
                    self._inbox.append(semantic)
                return
        raise ValueError(f"reliable poll {poll['id']} received no reply after {self.retries + 1} attempts")

    def _listener_deadline(self) -> float:
        return monotonic() + self.timeout * (self.retries + 2)

    def _await_poll(self, deadline: float) -> bool:
        while (incoming := self._incoming(deadline)) is not None:
            frame, session, direction, semantic = incoming
            if self.session is None:
                if direction != "poll" or frame["id"] != session or semantic is None or semantic["kind"] != "hello":
                    continue
                self.session = self.next_id = session
            if session != self.session:
                continue
            if direction == "finish" and frame["id"] == self.next_id:
                self._record(frame)
                self._finish_seen = True
                return False
            if direction != "poll":
                continue
            if self._cached is not None and frame["id"] == self._cached[0]["id"]:
                if frame != self._cached[0]:
                    raise ValueError("conflicting duplicate reliable poll")
                self._record(frame)
                self._replayed_replies += 1
                self._emit(self._cached[1])
                deadline = self._listener_deadline()
                continue
            if frame["id"] != self.next_id:
                continue
            self._record(frame)
            self._pending = frame
            if semantic is not None:
                self._inbox.append(semantic)
            return True
        return False

    def _reply(self, message: Message | None) -> None:
        assert self._pending is not None and self.session is not None
        response = wrap(self.session, self._pending["id"], "reply", message)
        self._emit(response)
        self._cached = self._pending, response
        self._pending = None
        self._advance()

    def send(self, message: Message) -> None:
        if self.starts:
            self._exchange(message)
        else:
            if self._pending is None and not self._await_poll(self._listener_deadline()):
                raise ValueError("reliable listener did not receive a poll for its message")
            self._reply(message)

    def receive(self, deadline: float | None) -> Message | None:
        if self.starts:
            while not self._inbox and (deadline is None or monotonic() < deadline):
                self._exchange(None)
        else:
            deadline = self._listener_deadline()
            while not self._inbox:
                if self._pending is not None:
                    self._reply(None)
                if not self._await_poll(deadline):
                    return None
        return self._inbox.popleft() if self._inbox else None

    def finish(self) -> None:
        """Drain the last semantic receipt and send a best-effort end marker."""
        if self.starts:
            assert self.session is not None and self.next_id is not None
            try:
                self._emit(wrap(self.session, self.next_id, "finish"))
            except OSError:
                # The semantic close was already confirmed; the marker only shortens peer drain.
                return
            self._finish_sent = True
        else:
            if self._pending is not None:
                self._reply(None)
            try:
                deadline = self._listener_deadline()
                while not self._finish_seen and self._await_poll(deadline):
                    # The owner has already closed at the semantic layer. Only cached polls need replies.
                    self._pending = None
                    self._inbox.clear()
            except EOFError:
                pass

    def report(self) -> dict:
        return {"mode": "poll-retry", "retries": self.retries, "retransmissions": self._retransmissions,
                "replayed_replies": self._replayed_replies, "finish_seen": self._finish_seen,
                "finish_sent": self._finish_sent, "wire": self._wire}
