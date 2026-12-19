from io import StringIO
import json
from unittest import TestCase
from modules.core.foundation.common.logging import emit


class LogTests(TestCase):
    def test_redaction(self):
        stream = StringIO()
        emit("info", "hello", stream=stream, fields={"password":"secret", "nested":[{"token":"secret"}]})
        self.assertNotIn("secret", stream.getvalue())
        self.assertEqual(json.loads(stream.getvalue())["message"], "hello")

    def test_stream_error(self):
        stream = StringIO()
        stream.close()
        with self.assertRaises(ValueError):
            emit("error", "fail", stream=stream)
