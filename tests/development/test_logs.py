"""Run the actual log feed over a disposable local socket, without an IDE."""
import json
import os
from pathlib import Path
import select
import socket
import subprocess
import sys
import tempfile
import unittest
import uuid
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / ".config/stablebar"))
import builds as bar


class Logs(unittest.TestCase):
    def test_legacy_clear_reopen(self):
        target = str(uuid.uuid4())
        with tempfile.TemporaryDirectory() as tmp, patch.object(bar.tempfile, "gettempdir", return_value=tmp), \
                patch.object(bar, "bridge") as bridge:
            bridge.side_effect = [dict(trusted=True), dict(id=target, cursor=5),
                                  dict(id=target, cursor=7, text="old🏔ok"), dict(id=target, cursor=7, text="ok")]
            self.assertTrue(bar.clear_logs(target))
            self.assertEqual(bar.log_packet(target, 0, 0)["text"], "ok")
            self.assertEqual(bridge.call_args.kwargs["cursor"], 5)

    def test_subscription_idle_clear_reconnect_and_close(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # A short relative path also works under Darwin's sockaddr_un limit.
            script = 'import builds as b;from pathlib import Path;b.BRIDGE=Path("idea/control.sock");b.follow_logs(None, False)'
            p = subprocess.Popen([sys.executable, "-B", "-c", script], cwd=root,
                                 env=dict(os.environ, HOME=tmp, PYTHONPATH=str(Path(bar.__file__).parent)),
                                 stdout=subprocess.PIPE, bufsize=0)
            self.addCleanup(p.stdout.close)
            self.addCleanup(p.wait, 3)
            self.addCleanup(p.terminate)

            def read():
                self.assertTrue(select.select([p.stdout], [], [], 3)[0])
                return json.loads(p.stdout.readline())

            self.assertIn("Waiting", read()["state"])
            target = str(uuid.uuid4())
            path = root / "idea/control.sock"
            with socket.socket(socket.AF_UNIX) as server:
                server.settimeout(3)
                server.bind(str(path))
                server.listen()

                def accept(action, cursor):
                    client, _ = server.accept()
                    self.addCleanup(client.close)
                    client.settimeout(3)
                    request = json.loads(client.recv(4096))
                    self.assertEqual((request["action"], request["cursor"]), (action, cursor))
                    if cursor or action == "stream-logs":
                        self.assertEqual(request["target"], target)
                    return client

                def send(client, cursor, text, cleared=0):
                    packet = dict(title="Demo", id=target, cursor=cursor, cleared=cleared, state="Running",
                                  dropped=False, stream=True, text=text)
                    client.sendall((json.dumps(packet)+"\n").encode())

                with accept("logs", 0) as client:
                    send(client, 3, "a🏔")
                self.assertEqual(read()["text"], "a🏔")
                with accept("stream-logs", 3) as stream:
                    send(stream, 3, "")
                    self.assertFalse(select.select([server, p.stdout], [], [], .75)[0], "idle polling")
                    send(stream, 6, "ok", cleared=4)
                    packet = read()
                    self.assertTrue(packet["reset"])
                    self.assertEqual(packet["text"], "ok")
                with accept("logs", 6) as client:
                    send(client, 7, "!", cleared=4)
                self.assertEqual(read()["text"], "!")
                with accept("stream-logs", 7) as stream:
                    p.terminate()
                    self.assertEqual(stream.recv(1), b"")


if __name__ == "__main__":
    unittest.main()
