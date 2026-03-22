import customtkinter as ctk
import sys
import os
import subprocess
import shutil
import atexit
import time

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from gui.auth_screen import AuthScreen
from gui.main_window import MainWindow
from gui.styles import COLORS, WINDOW_SIZE
from utils.session_manager import load_session, has_saved_session


def _is_display_available(display: str) -> bool:
    """Return True if the given X display is reachable."""
    # Prefer xdpyinfo for a cheap test, falls back to trying to open a Tk root.
    if shutil.which("xdpyinfo"):
        try:
            subprocess.run(["xdpyinfo", "-display", display], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        except subprocess.CalledProcessError:
            return False
    # Fallback: attempt to open a tk root to test the display.
    try:
        import tkinter as tk
        root = tk.Tk()
        root.destroy()
        return True
    except Exception:
        return False


def _start_xvfb(display: str, resolution: str = "1920x1080x24") -> int | None:
    """Start Xvfb on the given display and return its PID, or None if it couldn't start."""
    if not shutil.which("Xvfb"):
        return None
    # Avoid starting multiple Xvfb instances on the same display by checking if it's already running.
    if _is_display_available(display):
        return None

    proc = subprocess.Popen(["Xvfb", display, "-screen", "0", resolution], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return proc.pid


def _start_window_manager(display: str) -> int | None:
    """Start a lightweight window manager (openbox) to enable Alt+Tab and proper window management."""
    if not shutil.which("openbox"):
        # Try fluxbox as alternative
        if not shutil.which("fluxbox"):
            return None
        wm_cmd = "fluxbox"
    else:
        wm_cmd = "openbox"

    # Set DISPLAY environment for the WM process
    env = os.environ.copy()
    env["DISPLAY"] = display

    # Start WM in background and give it time to initialize
    proc = subprocess.Popen(
        [wm_cmd],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        env=env
    )

    # Give WM time to start
    time.sleep(1)

    # Verify it's running
    try:
        result = subprocess.run(["pgrep", "-f", wm_cmd], capture_output=True, text=True)
        if result.returncode == 0:
            print(f"✅ Window manager ({wm_cmd}) started successfully")
            return proc.pid
        else:
            print(f"❌ Window manager ({wm_cmd}) failed to start")
            return None
    except Exception:
        return None


def _start_x11vnc(display: str, vnc_port: int = 5901) -> int | None:
    """Start x11vnc on the given display and port, return PID or None."""
    if not shutil.which("x11vnc"):
        return None
    # Check if already running on this port.
    try:
        subprocess.run(["netstat", "-tlnp"], capture_output=True, text=True)
        # Simple check: if port is in use, assume it's ours.
        if f":{vnc_port} " in subprocess.run(["netstat", "-tlnp"], capture_output=True, text=True).stdout:
            return None
    except Exception:
        pass
    proc = subprocess.Popen([
        "x11vnc", "-display", display, "-nopw", "-forever", "-shared",
        "-noxdamage", "-noxfixes", "-nowf", "-nowcr", "-ncache", "10", "-ncache_cr",
        "-remote_resize", "-rfbport", str(vnc_port)
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return proc.pid


def _start_websockify(vnc_port: int = 5901, novnc_port: int = 6080) -> int | None:
    """Start websockify to proxy noVNC on novnc_port to vnc_port, return PID or None."""
    if not shutil.which("websockify"):
        return None
    # Check if already running on novnc_port.
    try:
        if f":{novnc_port} " in subprocess.run(["netstat", "-tlnp"], capture_output=True, text=True).stdout:
            return None
    except Exception:
        pass
    proc = subprocess.Popen([
        "websockify", "--web=/usr/share/novnc", str(novnc_port), f"localhost:{vnc_port}"
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return proc.pid


def ensure_display():
    """Ensure a usable DISPLAY is set, starting Xvfb on :99 if needed."""
    global _xvfb_pid, _wm_pid
    display = os.environ.get("DISPLAY", "")
    if not display:
        display = ":99"
        os.environ["DISPLAY"] = display

    if _is_display_available(display):
        return

    _xvfb_pid = _start_xvfb(display)
    if _xvfb_pid is None:
        print(
            "ERROR: No X display available and Xvfb is not installed.\n"
            "Install Xvfb (e.g. on Ubuntu: sudo apt-get install xvfb) or run in an environment with a DISPLAY."
        )
        sys.exit(1)

    # Ensure we kill Xvfb on exit.
    atexit.register(lambda: _kill_pid(_xvfb_pid))

    # Wait for Xvfb to be ready.
    for _ in range(20):
        if _is_display_available(display):
            break
        time.sleep(0.25)

    if not _is_display_available(display):
        print(f"ERROR: Xvfb started (PID={_xvfb_pid}) but DISPLAY {display} did not become available.")
        sys.exit(1)

    # Start window manager for proper window management (Alt+Tab, etc.)
    time.sleep(0.5)  # Give Xvfb a moment to settle
    _wm_pid = _start_window_manager(display)
    if _wm_pid:
        atexit.register(lambda: _kill_pid(_wm_pid))
        print("✅ Window manager started - use Alt+Tab to switch windows")
    else:
        print("⚠️  Window manager not available - click windows directly to switch")


def ensure_vnc(display: str, vnc_port: int = 5901, novnc_port: int = 6080):
    """Ensure x11vnc and websockify are running for remote access."""
    global _x11vnc_pid, _websockify_pid

    if _x11vnc_pid is None:
        _x11vnc_pid = _start_x11vnc(display, vnc_port)
        if _x11vnc_pid:
            atexit.register(lambda: _kill_pid(_x11vnc_pid))

    if _websockify_pid is None:
        _websockify_pid = _start_websockify(vnc_port, novnc_port)
        if _websockify_pid:
            atexit.register(lambda: _kill_pid(_websockify_pid))


# Global PIDs for cleanup.
_xvfb_pid = None
_wm_pid = None
_x11vnc_pid = None
_websockify_pid = None


def _kill_pid(pid: int):
    try:
        os.kill(pid, 15)
    except Exception:
        pass



class MSPasswordChangerApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("MS Account Password Changer")
        self.geometry(f"{WINDOW_SIZE['width']}x{WINDOW_SIZE['height']}")
        self.configure(fg_color=COLORS["bg_dark"])

        self.center_window()

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.current_screen = None
        self.user_id = None

        if has_saved_session():
            saved_user_id = load_session()
            if saved_user_id:
                print(f"Found saved session for user: {saved_user_id}")
                self.user_id = saved_user_id
                self.show_main_window()
            else:
                self.show_auth_screen()
        else:
            self.show_auth_screen()

    def center_window(self):
        self.update_idletasks()
        screen_width = self.winfo_screenwidth()
        screen_height = self.winfo_screenheight()

        x = (screen_width // 2) - (WINDOW_SIZE['width'] // 2)
        y = (screen_height // 2) - (WINDOW_SIZE['height'] // 2)

        self.geometry(f"{WINDOW_SIZE['width']}x{WINDOW_SIZE['height']}+{x}+{y}")

    def show_auth_screen(self):
        if self.current_screen:
            self.current_screen.pack_forget()

        self.current_screen = AuthScreen(self, self.on_auth_success)
        self.current_screen.pack(fill="both", expand=True)

    def on_auth_success(self, user_id):
        self.user_id = user_id
        if self.current_screen:
            self.current_screen.pack_forget()

        self.current_screen = MainWindow(self, user_id)
        self.current_screen.pack(fill="both", expand=True)

    def show_main_window(self):
        if self.current_screen:
            self.current_screen.pack_forget()

        self.current_screen = MainWindow(self, self.user_id)
        self.current_screen.pack(fill="both", expand=True)

def main():
    print("=" * 60)
    print("MS Account Password Changer")
    print("=" * 60)
    print("\nStarting application...")

    display = os.environ.get("DISPLAY", ":99")
    if not display.startswith(":"):
        display = ":99"
        os.environ["DISPLAY"] = display

    ensure_display()
    ensure_vnc(display)resize=remote")
    print("💡 Tips:")
    print("   • Click windows directly to switch between Chrome and GUI")
    print("   • Use noVNC settings (gear icon) → 'Remote Resizing' for auto-fit")
    print("   • Maximize browser window for best viewing

    print(f"\nGUI available at: https://<your-codespace-url>:6080/vnc.html?autoconnect=1&host=localhost&port=5901")

    app = MSPasswordChangerApp()
    app.mainloop()

if __name__ == "__main__":
    main()
