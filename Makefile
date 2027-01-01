.PHONY: install uninstall config gui status logs restart stop test clean help

help:
	@echo "Walrus Assassin 90 LCD Driver"
	@echo ""
	@echo "Targets:"
	@echo "  make install    - Install driver, GUI, udev rule, and systemd service"
	@echo "  make uninstall  - Remove driver, GUI, and all configuration"
	@echo "  make gui        - Launch graphical manager (PyQt6)"
	@echo "  make config     - Interactive CLI configuration (temperature source, refresh, etc.)"
	@echo "  make status     - Show service status"
	@echo "  make logs       - Follow service logs (Ctrl-C to exit)"
	@echo "  make restart    - Restart the service"
	@echo "  make stop       - Stop the service"
	@echo "  make test       - Run driver in foreground with debug output"
	@echo "  make clean      - Remove venv, dist, and cache files"

install:
	@bash install.sh

uninstall:
	@bash uninstall.sh

gui:
	@command -v walrus-gui >/dev/null 2>&1 && walrus-gui || \
	 python3 src/walrus_gui.py

config:
	@command -v walrus-config >/dev/null 2>&1 && walrus-config || \
	 python3 src/config_walrus.py

status:
	@systemctl --user status cooler-lcd.service

logs:
	@journalctl --user -u cooler-lcd.service -f

restart:
	@systemctl --user restart cooler-lcd.service

stop:
	@systemctl --user stop cooler-lcd.service

test:
	@python3 src/walrus_lcd.py --print

clean:
	@rm -rf venv dist __pycache__ .pytest_cache
	@echo "Cleaned."
