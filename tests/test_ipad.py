import ipaddress
import json
import tempfile
import unittest
from http.client import HTTPConnection
from pathlib import Path

from websockets.sync.client import connect

from ipad_player import TabletPlayer, access_key


class TabletTests(unittest.TestCase):
    def test_connection(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            nic = ipaddress.ip_interface("127.0.0.1/8")
            with TabletPlayer(nic, 0, root) as player:
                self.assertEqual(player.token, "/" + access_key(root) + "/")
                for path, status in [
                    ("/", 404), (player.token + "access.key", 404),
                    (player.token + "tablet.js", 200), (player.token + "mobile.css", 200),
                    (player.token + "events", 403), (player.token, 200),
                ]:
                    with_server = HTTPConnection(player.origin[7:], timeout=5)
                    try:
                        with_server.request("GET", path)
                        response = with_server.getresponse()
                        body = response.read()
                        self.assertEqual(response.status, status)
                        if path == player.token:
                            self.assertIn(b"tablet.js", body)
                            self.assertNotIn(b"engine.js", body)
                    finally:
                        with_server.close()
                url = player.url.replace("http:", "ws:") + "events"
                with connect(url, origin=player.origin, proxy=None, max_size=None) as ws:
                    initial = json.loads(ws.recv(timeout=10))
                    self.assertIn("landing", initial)
                    for op in ("open", "replay", "save", "recent"):
                        ws.send(json.dumps({"op": op}))
                        self.assertIn("error", json.loads(ws.recv(timeout=5)))
                    ws.send(json.dumps({"op": "restart", "mode": "manual", "t": 0}))
                    self.assertTrue(json.loads(ws.recv(timeout=5))["reset"])
                    ws.send(json.dumps({"op": "tick", "t": 0.1, "held": ["A1"]}))
                    self.assertIn("t", json.loads(ws.recv(timeout=5)))
                    self.assertIn("A1", player.session.env.down)

    def test_public_address_rejected(self):
        with self.assertRaises(ValueError):
            TabletPlayer(ipaddress.ip_interface("0.0.0.0/0"))
