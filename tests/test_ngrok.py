import os
import types
import unittest
from unittest.mock import MagicMock, patch

from scripts.start_ngrok import open_tunnel


class NgrokTests(unittest.TestCase):
    def test_requires_token_and_strong_password(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(ValueError):
                open_tunnel("viewer", "a-strong-password")
        with patch.dict(os.environ, {"NGROK_AUTHTOKEN": "test-token"}):
            with self.assertRaises(ValueError):
                open_tunnel("viewer", "short")

    def test_tunnel_requires_auth_and_local_server(self):
        module = types.SimpleNamespace(forward=MagicMock(return_value="listener"))
        with patch.dict(os.environ, {"NGROK_AUTHTOKEN": "test-token"}), \
             patch.dict("sys.modules", {"ngrok": module}), \
             patch("scripts.start_ngrok.socket.create_connection") as connect:
            connect.return_value.__enter__.return_value = object()
            self.assertEqual(open_tunnel("viewer", "a-strong-password"), "listener")
        module.forward.assert_called_once_with("127.0.0.1:5000", authtoken_from_env=True,
                                               basic_auth=["viewer:a-strong-password"])


if __name__ == "__main__":
    unittest.main()
