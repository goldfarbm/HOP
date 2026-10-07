"""Port behavior: 8765 is the goal port; a taken port is reported with a suggestion."""
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from hop.admin.app import DEFAULT_PORT, build_parser

ROOT = Path(__file__).resolve().parents[1]


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


OPENER = urllib.request.build_opener(NoRedirect)


def held_port():
    """Bind 127.0.0.1:0 to obtain a free port, keeping the listener open."""
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(('127.0.0.1', 0))
    return listener, listener.getsockname()[1]


def admin_command(port, config_dir):
    return [sys.executable, '-m', 'hop.admin.app', '--port', str(port), '--config-dir', str(config_dir)]


def test_goal_port_is_8765():
    assert DEFAULT_PORT == 8765
    assert build_parser().parse_args([]).port == 8765


def test_taken_port_is_reported_with_a_suggestion(tmp_path):
    listener, port = held_port()
    try:
        result = subprocess.run(admin_command(port, tmp_path / 'config'),
                                capture_output=True, text=True, timeout=60, cwd=str(ROOT))
    finally:
        listener.close()
    assert result.returncode != 0
    assert '127.0.0.1:%d is already in use' % port in result.stderr
    assert '--port %d' % (port + 1) in result.stderr


def test_free_port_serves_loopback_setup(tmp_path):
    listener, port = held_port()
    listener.close()  # release the port for the server
    server = subprocess.Popen(admin_command(port, tmp_path / 'config'),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=str(ROOT))
    def get_status_and_location():
        try:
            response = OPENER.open('http://127.0.0.1:%d/' % port, timeout=2)
            return response.status, response.headers.get('Location')
        except urllib.error.HTTPError as error:
            # urllib reports the 302 as an error once redirects are disabled;
            # the error object carries the status and Location header.
            return error.code, error.headers.get('Location')

    try:
        deadline = time.time() + 60
        last_error = None
        while time.time() < deadline:
            try:
                status, location = get_status_and_location()
                assert status == 302
                assert location == '/setup'
                return
            except (AssertionError, OSError) as error:
                last_error = error
                if server.poll() is not None:
                    break
                time.sleep(0.25)
        out, err = server.communicate(timeout=10)
        raise AssertionError('server did not become ready: %r\nstdout: %s\nstderr: %s' % (last_error, out, err))
    finally:
        if server.poll() is None:
            server.terminate()
            server.wait(timeout=15)
