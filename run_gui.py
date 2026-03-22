#!/usr/bin/env python3
"""
run_gui.py - Launcher for MS Account Password Changer GUI
Automatically starts headless display services if needed, then runs the main app.
"""

import os
import sys
import subprocess
import time
import signal

def is_xvfb_running():
    """Check if Xvfb is running on :99"""
    try:
        result = subprocess.run(['pgrep', '-f', 'Xvfb.*:99'], capture_output=True, text=True)
        return result.returncode == 0
    except:
        return False

def is_x11vnc_running():
    """Check if x11vnc is running"""
    try:
        result = subprocess.run(['pgrep', '-f', 'x11vnc'], capture_output=True, text=True)
        return result.returncode == 0
    except:
        return False

def is_websockify_running():
    """Check if websockify is running on port 6080"""
    try:
        result = subprocess.run(['pgrep', '-f', 'websockify.*6080'], capture_output=True, text=True)
        return result.returncode == 0
    except:
        return False

def start_xvfb():
    """Start Xvfb on :99"""
    print("Starting Xvfb on display :99...")
    try:
        subprocess.Popen(['Xvfb', ':99', '-screen', '0', '1920x1080x24'],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        # Wait for it to be ready
        for i in range(10):
            time.sleep(0.5)
            if is_xvfb_running():
                print("Xvfb started successfully.")
                return True
        print("Xvfb failed to start.")
        return False
    except Exception as e:
        print(f"Error starting Xvfb: {e}")
        return False

def start_x11vnc():
    """Start x11vnc"""
    print("Starting x11vnc...")
    try:
        subprocess.Popen(['x11vnc', '-display', ':99', '-nopw', '-forever', '-shared',
                         '-noxdamage', '-noxfixes', '-nowf', '-nowcr',
                         '-ncache', '10', '-ncache_cr', '-rfbport', '5901'],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1)
        if is_x11vnc_running():
            print("x11vnc started successfully.")
            return True
        print("x11vnc failed to start.")
        return False
    except Exception as e:
        print(f"Error starting x11vnc: {e}")
        return False

def start_websockify():
    """Start websockify/noVNC"""
    print("Starting websockify/noVNC...")
    try:
        subprocess.Popen(['websockify', '--web=/usr/share/novnc', '6080', 'localhost:5901'],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1)
        if is_websockify_running():
            print("websockify started successfully.")
            return True
        print("websockify failed to start.")
        return False
    except Exception as e:
        print(f"Error starting websockify: {e}")
        return False

def main():
    print("=" * 60)
    print("MS Account Password Changer - GUI Launcher")
    print("=" * 60)

    # Check and start services
    services_started = False

    if not is_xvfb_running():
        if not start_xvfb():
            print("Failed to start Xvfb. Exiting.")
            sys.exit(1)
        services_started = True

    if not is_x11vnc_running():
        if not start_x11vnc():
            print("Failed to start x11vnc. Exiting.")
            sys.exit(1)
        services_started = True

    if not is_websockify_running():
        if not start_websockify():
            print("Failed to start websockify. Exiting.")
            sys.exit(1)
        services_started = True

    if services_started:
        print("\nHeadless display services started.")
        print("VNC server on port 5901, noVNC on port 6080")
        print("Access GUI at: https://<codespace-url>:6080/vnc.html?autoconnect=1&host=localhost&port=5901")
        print()

    # Set DISPLAY and run main app
    os.environ['DISPLAY'] = ':99'

    # Import and run the main app
    try:
        from main import main as app_main
        app_main()
    except KeyboardInterrupt:
        print("\nGUI closed.")
    except Exception as e:
        print(f"Error running GUI: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()