<p align="center">
  <img src="assets/sealed.png" alt="Sealed logo" width="180">
</p>

<h1 align="center">Sealed</h1>


<p align="center">The strictest distraction blocker for Linux.</p>

![Sealed Qt interface](images/gui-session.png)


## Installation

Sealed is supported on every Linux machine that is using `Python`, `at`, `systemd` and `sudo` (if you don't know what systemd or sudo is, then almost surely you have them on your distro). To install either clone this repo or download the latest release. 

Here are the installation steps by cloning the repo:

```bash
git clone https://github.com/edofe99/Sealed
cd Sealed
./install.sh
```

### Uninstall

To wipe out everything that was created during Sealed installation, simply run:
```bash
sudo sealed --uninstall
```

Or from the GUI interface, go to Settings and press "Uninstall Sealed…". Of course you can't uninstall Sealed during a block.

## Using the GUI

Open Sealed from your application launcher or run `sealed-qt`. It requests administrator privileges through Polkit.

- **Focus session:** choose a duration (with 25, 60, 90, and 120 minute shortcuts) or a future end date. Review the protection summary before starting. An active session shows a live countdown and end time.
- **Applications:** search your configured apps, choose installed applications, or enter an executable path. Enable the apps you want blocked. Selected running apps may be closed when blocking begins.
- **Files & folders:** add paths to protect from changes. They remain readable. Select a row and use **Edit selected…**, or double-click it, to change its path before a session.
- **Account locks:** optionally lock password login after a delay until the session ends, or configure separate time windows. These cannot overlap or touch. Windows must end at least one minute before the focus session ends.
- **Settings:** choose Firefox LeechBlock protection and whether new account locks log out of the desktop or lock the screen. Logout currently uses KDE’s logout command; screen locking uses `loginctl`.

During an active session, you can add restrictions, but you cannot remove existing restrictions, shorten the session, or uninstall Sealed. Closing the window leaves the scheduled block running. Times use your machine’s local timezone and the existing engine’s minute precision.

The GUI uses a consistent light theme, including when launched with administrator privileges. System operations run in the background to keep the interface responsive. It uses the same blocking engine and JSON configuration files as the CLI.

## GUI development checks

Use a Python environment containing PySide6 (the installer creates one). Run the isolated interface and state tests without administrator privileges:

```bash
QT_QPA_PLATFORM=offscreen /usr/local/bin/sealed_src/.venv/bin/python -m unittest discover -s qa -v
```

The checks use temporary files and an in-memory test backend; they never start a real block or change system permissions. To run the actual GUI from the source tree, use a PySide6-enabled Python with administrator privileges and the invoking user available through `SUDO_USER`. Applying source changes to the installed launcher requires running the installer again outside an active block.

## Questions

### Something went wrong and I completely locked myself out of root/sudo

By default Sealed is running an exception for [TimeShift](https://github.com/linuxmint/timeshift), so even if you don't have `sudo` access you should be able to run it and restore the system to a point where Sealed block was not active. 

In the case you don't use TimeShift (please consider doing backups of your system!) you will need to boot a live ISO of your distro, chroot into your system (please don't go on if you don't know what you're doing) and run these commands:
- `passwd -u root`: this will allow to login again as root
- Then `ls /etc/sudoers.d` and delete every file inside this folder that contains the word `sealed` using `rm`.
- Check if you have permissions to restore by doing `ls /usr/local/bin/sealed_src/permissions_backup`, if this folder exists and it has some files inside, then run: `/usr/local/bin/sealed_src/src/core/restore_file_folder.py`; otherwise ignore this step.

Now everything should be restored.

### How the root block works

- The script runs: `passwd -l root`
  - This makes so that you can't login to the root account using a password.
  - Then the script schedules to run this command `passwd -u root` using the `at` daemon as root, this will re-enable logging in to root using a password (it will be the same as before of course).
- Then the script also creates a `sudoers.d` file that prevents the user to run `sudo` commands. 

### How the website locker works

If you are using Firefox then this will make the [Leechblock](https://addons.mozilla.org/en-US/firefox/addon/leechblock-ng/) extension un-removable (and installs it if not already there), then trough this extension you can start a website block and you would not be able to remove the extension or stop the block until it finishes.