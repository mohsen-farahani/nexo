from setuptools import setup


setup(
    name="nexo-ssh",
    version="0.1.0",
    description="Terminal SSH server manager by group and alias",
    packages=["nexo_ssh"],
    entry_points={
        "console_scripts": [
            "nexo=nexo_ssh.cli:main",
        ]
    },
)
