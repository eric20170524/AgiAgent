import sys
import os

class PTYWrapper:
    def __init__(self, command, env=None, dimensions=(24, 80)):
        self.command = command
        self.env = env or os.environ.copy()
        self.dimensions = dimensions
        self.pty = None
        self._is_windows = sys.platform == "win32"

    def spawn(self):
        if self._is_windows:
            # Placeholder for Windows (pywinpty)
            try:
                from winpty import PtyProcess as WinPtyProcess
                self.pty = WinPtyProcess.spawn(self.command, env=self.env, dimensions=self.dimensions)
            except ImportError:
                raise RuntimeError("pywinpty is required on Windows. Install with: pip install pywinpty")
        else:
            import ptyprocess
            # Use raw PtyProcess instead of PtyProcessUnicode for strict byte control
            self.pty = ptyprocess.PtyProcess.spawn(self.command, env=self.env, dimensions=self.dimensions)

    def read(self, size=4096):
        if self.pty is None:
            return b""
        try:
            data = self.pty.read(size)
            if self._is_windows:
                # pywinpty might return str, we need bytes for binary passthrough
                if isinstance(data, str):
                    return data.encode('utf-8')
                return data
            return data
        except EOFError:
            return b""

    def write(self, data):
        if self.pty is None:
            return
        if self._is_windows:
            if isinstance(data, bytes):
                try:
                    self.pty.write(data.decode('utf-8'))
                except UnicodeDecodeError:
                    self.pty.write(data.decode('utf-8', errors='replace'))
            else:
                self.pty.write(data)
        else:
            # Encode string to bytes if needed
            if isinstance(data, str):
                self.pty.write(data.encode('utf-8'))
            else:
                self.pty.write(data)

    def resize(self, rows, cols):
        if self.pty is None:
            return
        # Ensure rows and cols are positive integers to prevent WinptyError
        try:
            r = max(1, int(rows))
            c = max(1, int(cols))
            self.pty.setwinsize(r, c)
        except Exception:
            pass

    def isalive(self):
        if self.pty is None:
            return False
        return self.pty.isalive()

    def terminate(self):
        if self.pty is None:
            return
        self.pty.terminate(force=True)
