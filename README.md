# GameStick Database Manager 1.0

Free and open-source GameStick ROM and game database manager for Linux.

## Official website

https://wiktorczaja.github.io/GameStickDatabaseManager/

## Download

### Linux Standard 1.0 (Pre-release)

- [Download DEB installer (amd64)](https://github.com/WiktorCzaja/GameStickDatabaseManager/releases/download/v1.0-linux-standard/gamestick-database-manager_1.0_amd64.deb)
- [SHA-256 checksum](https://github.com/WiktorCzaja/GameStickDatabaseManager/releases/download/v1.0-linux-standard/gamestick-database-manager_1.0_amd64.deb.sha256)
- [Release notes, licenses and third-party sources](https://github.com/WiktorCzaja/GameStickDatabaseManager/releases/tag/v1.0-linux-standard)

### Previous release

- [Linux 1.0 (Legacy)](https://github.com/WiktorCzaja/GameStickDatabaseManager/releases/tag/v1.0)

## Features

- Import, edit and delete games
- Manage 27 gaming platforms
- Search and filter game collections
- Analyze microSD cards
- Export changes directly to compatible microSD cards
- Backup management
- PolicyKit authorization
- Polish and English interface

## Compatibility

Tested on LMDE 7 (Debian 13) and Game Stick 4K Pro V8.0 with HiSilicon Hi3798Mv100.

## System requirements

- 64-bit Linux (amd64)
- GLIBC 2.35 or newer
- Compatible Debian-based distribution with APT
- Writable microSD card reader

The installer includes Python 3.13.5 and Qt/PySide6 6.12.1.

Compatibility with other Linux distributions has not been verified.

## Screenshot

![GameStick Database Manager](docs/assets/screenshot.webp)

## Installation

```bash
sudo apt install ./gamestick-database-manager_1.0_amd64.deb
```

Run the application as a regular user.

## Source code

- [Linux Standard 1.0 source code](https://github.com/WiktorCzaja/GameStickDatabaseManager/tree/v1.0-linux-standard)
- [Third-party source archive](https://github.com/WiktorCzaja/GameStickDatabaseManager/releases/download/v1.0-linux-standard/GameStick-1.0-Third-Party-Sources.tar)

## Important

Always create a full microSD card backup before exporting changes.

The application does not include games, ROMs, BIOS files or microSD card images.

## Author

Wiktor Czaja (wiki)

Contact: wiktorc80@gmail.com

## License

GNU GPL v3 or later.

Qt, PySide6 and Shiboken6 are distributed under GNU LGPL v3 where applicable.

Third-party license notices are included in the installer.
