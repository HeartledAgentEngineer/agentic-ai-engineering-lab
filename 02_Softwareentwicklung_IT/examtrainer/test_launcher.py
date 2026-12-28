import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import launcher


FAKE_SERVER = '''
import json, os, sys
from http.server import HTTPServer, BaseHTTPRequestHandler
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps({'app': 'ExamTrainer', 'pid': os.getpid()}).encode())
    def log_message(self, *args):
        pass
server = HTTPServer(('127.0.0.1', int(sys.argv[1])), Handler)
import threading
threading.Thread(target=server.serve_forever, daemon=True).start()
for line in sys.stdin:
    if line.strip() == 'stop':
        break
server.shutdown()
server.server_close()
'''


class LauncherTests(unittest.TestCase):
    def test_stop_signals_eof_before_wait(self):
        from unittest.mock import Mock
        process = Mock()
        process.poll.return_value = None
        def wait(timeout):
            process.stdin.write.assert_called_once_with("stop\n")
            process.stdin.close.assert_called()
        process.wait.side_effect = wait
        launcher.stop_server(process)
        process.wait.assert_called_once()
        process.terminate.assert_not_called()

    def test_owned_lifecycle(self):
        import socket
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        with tempfile.TemporaryDirectory() as directory:
            script = Path(directory) / 'fake_server.py'
            script.write_text(FAKE_SERVER, encoding='utf-8')
            process = launcher.start_server([sys.executable, str(script), str(port)], directory)
            try:
                with patch.object(launcher, 'URL', f'http://127.0.0.1:{port}/'):
                    launcher.wait_ready(process)
                    self.assertEqual(launcher.heartbeat()['pid'], process.pid)
                launcher.stop_server(process)
                self.assertEqual(process.returncode, 0)
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()

    def test_foreign_pid_is_rejected(self):
        process = type('Process', (), {'pid': 123, 'poll': lambda self: None})()
        with patch.object(launcher, 'heartbeat', return_value={'app': 'ExamTrainer', 'pid': 456}):
            with self.assertRaises(RuntimeError):
                launcher.wait_ready(process, timeout=0.3)

    def test_wrong_app_is_rejected(self):
        process = type('Process', (), {'pid': 123, 'poll': lambda self: None})()
        with patch.object(launcher, 'heartbeat', return_value={'app': 'Other', 'pid': 123}):
            with self.assertRaises(RuntimeError):
                launcher.wait_ready(process, timeout=0.3)

    def test_early_exit(self):
        process = type('Process', (), {'poll': lambda self: 1})()
        with self.assertRaises(RuntimeError):
            launcher.wait_ready(process)


if __name__ == '__main__':
    unittest.main()
