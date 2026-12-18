import os

# Linux-only behaviour (bash installer, Xvfb): not applicable on the Windows CI runner.
collect_ignore = ["test_installer.py", "test_virtual_display.py"] if os.name == "nt" else []
