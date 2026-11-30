# Installing by hand

Most drivers install through [Flare Drive](https://github.com/CallMeLewis/flare-drive-app). Use this guide if you prefer
to install over SSH or run `setup.sh` directly on the head unit.

## Installing over SSH

You need an ENET cable, a PC with an SSH client, the head unit's root password and the app's release archive from
[Releases](https://github.com/CallMeLewis/EntryNav-Apps/releases). EntryNav-Apps does not include the password. Do this
parked, with the ignition on.

Using BoostDeck as an example:

1. Copy the archive to the head unit's `/tmp` and unpack it there: `tar -xf boostdeck-VERSION-armhf.tar -C /tmp`.
2. Run `sh /tmp/boostdeck-VERSION/setup.sh check`. It checks the car and writes nothing.
3. Run `sh /tmp/boostdeck-VERSION/setup.sh install`. It installs the app and a firewall rule that lets it reach the
   diagnostic gateway, then finds the gateway and saves its address for every app.
4. Restart iDrive by holding the volume knob for about 30 seconds. The app appears under *My Vehicle*.

| App | Archive | Installed in |
|---|---|---|
| BoostDeck | `boostdeck-VERSION-armhf.tar` | `/opt/hmi/data/ro/Plugins/BoostDeck` |
| ShiftDeck | `shiftdeck-VERSION-armhf.tar` | `/opt/hmi/data/ro/Plugins/ShiftDeck` |
| Bootmod3 Suite | `bm3-maps-VERSION-armhf.tar` | `/opt/hmi/data/ro/Plugins/Bm3Maps` |
| MHD+ Suite | `mhd-maps-VERSION-armhf.tar` | `/opt/hmi/data/ro/Plugins/MhdMaps` |
| Engine Fault Codes | `engine-codes-VERSION-armhf.tar` | `/opt/hmi/data/ro/Plugins/EngineCodes` |

## Managing an installed app

Once installed, each app keeps its own `setup.sh` in its folder, for example
`/opt/hmi/data/ro/Plugins/BoostDeck/setup.sh`.

| Command | What it does |
|---|---|
| `status` | Reports whether the app is installed, whether its files are intact and which gateway is in use |
| `gateway [IP]` | Finds the diagnostic gateway again, or checks and saves the address given, shared by every app |
| `tidy` | Deletes an earlier version iDrive was still holding open, after a restart |
| `uninstall [--purge]` | Removes the app. `--purge` also deletes its settings, and the saved gateway address once no other app remains |

## Firmware checks

The apps install on any head unit firmware, at your own risk. `setup.sh check` warns when iDrive's app framework does
not match the hashes in `install/frameworks.md5`, and still stops if a library or function the app needs is missing on
the car. It also stops if anything in the way was not installed by EntryNav-Apps, or if the system partition is already
writable. `status` reports when iDrive's app framework has changed since the install, such as after a software update.

## How installs sit on the head unit

Each app is an iDrive plugin paired with a separate worker binary that handles diagnostics, so iDrive's own process
never waits on the car. Workers talk to the engine computer through the diagnostic gateway on TCP 6801. They discover
the gateway on the link-local network or on the network handed out by ENET tethering, and search again if its address
changes.

- Installed apps live in `/opt/hmi/data/ro/Plugins` on the system partition, each with its own firewall rule in
  `/etc/firewall` because the head unit drops outgoing connections by default.
- Settings and the saved gateway address live in `/var/local/data/EntryNavApps` on the data partition.
- Updates stage the new version beside the old one, move the old folder aside, then rename the new folder into place.
  A power cut between those two renames leaves both copies set aside; installing again recovers it.
- For Bootmod3 Suite, the worker tries each CustomROM marker address that bootmod3's own app checks. To set an address
  by hand, write eight hex digits to `/var/local/data/EntryNavApps/bm3-marker-address`.
