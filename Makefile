.PHONY: install dev check release-info

install:
	python3 -m pip install --user --no-build-isolation .

dev:
	python3 -m nexo_ssh

check:
	python3 -m nexo_ssh list

release-info:
	@echo "Repository: https://github.com/mohsen-farahani/nexo"
	@echo "Installer: curl -fsSL https://raw.githubusercontent.com/mohsen-farahani/nexo/main/install/install.sh | bash"
