"""Stand-ins for the Anthropic client, recording what would have been sent."""
from types import SimpleNamespace


class FakeAnthropic:
    """Use as: monkeypatch.setattr(anthropic, "Anthropic", FakeAnthropic.returning(parsed))."""
    calls = []

    def __init__(self, parsed, stop_reason="end_turn"):
        self._parsed, self._stop = parsed, stop_reason
        self.messages = SimpleNamespace(parse=self._parse)

    @classmethod
    def returning(cls, parsed, stop_reason="end_turn"):
        cls.calls = []
        return lambda **kw: cls(parsed, stop_reason)

    def _parse(self, **kwargs):
        FakeAnthropic.calls.append(kwargs)
        return SimpleNamespace(stop_reason=self._stop, parsed_output=None if self._stop == "refusal" else self._parsed)
