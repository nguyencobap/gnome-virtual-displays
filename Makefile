.PHONY: check package ci

check:
	glib-compile-schemas --strict extension/schemas
	python3 tests/check-dependencies.py
	python3 tests/check-layout-config.py
	gjs -m tests/check-settings.js
	gjs -m tests/check-process.js
	python3 tests/check-publish.py

ci: package
	python3 tests/check-ui.py
	TEST_REQUIREMENTS_ONLY=1 TEST_MISSING_PYTHON=1 python3 tests/check-ui.py
	python3 tests/check-ui.py check-dynamic.py

package: check
	mkdir -p dist
	python3 -c "from pathlib import Path; import shutil; path = Path('extension/helpers/__pycache__'); shutil.rmtree(path) if path.exists() else None"
	gnome-extensions pack --force --extra-source=process.js --extra-source=helpers --extra-source="$(CURDIR)/LICENSE" --out-dir="$(CURDIR)/dist" extension
	mv dist/teamviewer-2k@nguyencobap.github.io.shell-extension.zip dist/virtual-displays.shell-extension.zip
	python3 tests/check-package.py
