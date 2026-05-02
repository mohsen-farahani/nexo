# Security Policy

## Supported Versions

The latest version on the default branch is the supported version.

## Reporting a Vulnerability

Please report security issues privately before opening a public issue.

Recommended report content:

- affected version
- operating system
- reproduction steps
- expected impact
- suggested fix if available

## Current Security Posture

- SSH execution uses direct argument lists rather than shell interpolation
- Local config files are created with restricted permissions where supported
- User-provided identifiers are validated before saving
